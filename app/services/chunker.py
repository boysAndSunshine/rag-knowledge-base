"""文本切片服务（B-F02）：语义边界 + token 长度约束 + overlap 保上下文。

设计要点（对应规划书 W9 检验点）：
- 每片目标 400~800 token（CJK 字符按 1 token、其他字符按 4 字符 1 token 近似）
- 优先在段落 / 句子边界切分，不硬切句子；超长句子才按 token 预算硬切
- 相邻 chunk 保留 50~100 token 的尾部 overlap，避免语义被切断
- 纯函数、无随机数：同一输入重复调用切片数完全稳定
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

from app.core.config import settings

_CJK_RE = re.compile(
    r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\u3040-\u30ff\uac00-\ud7af]"
)
_SENTENCE_TERMINATORS = set("。！？!?；;")
_TRAILING_CLOSERS = set("”’\"'）)】」』》>")
_NO_SPACE_AFTER = set("。！？!?；;：:，,、.\n”’\"'）)】」』》>")


@dataclass
class TextChunk:
    """一个切片：序号、正文、估算 token 数。"""

    index: int
    content: str
    token_count: int


def estimate_tokens(text: str) -> int:
    """近似 token 估算：CJK 字符 1 token，其他字符 4 字符 1 token。"""
    if not text:
        return 0
    cjk = sum(1 for ch in text if _CJK_RE.match(ch))
    other = len(text) - cjk
    return cjk + math.ceil(other / 4)


def split_semantic_units(text: str) -> list[str]:
    """按换行与中英文句末标点切成最小语义单元（句子级），保留标点。"""
    units: list[str] = []
    buf: list[str] = []

    def flush() -> None:
        statement = "".join(buf).strip()
        if statement:
            units.append(statement)
        buf.clear()

    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\n":
            flush()
            i += 1
            continue
        buf.append(ch)
        if ch in _SENTENCE_TERMINATORS:
            j = i + 1
            while j < n and text[j] in _TRAILING_CLOSERS:
                buf.append(text[j])
                j += 1
            flush()
            i = j
            continue
        if ch == ".":
            nxt = text[i + 1] if i + 1 < n else ""
            prev = text[i - 1] if i > 0 else ""
            is_boundary = (
                nxt == "" or nxt.isspace() or nxt in _TRAILING_CLOSERS
            ) and not (prev.isdigit() and nxt.isdigit())
            if is_boundary:
                j = i + 1
                while j < n and text[j] in _TRAILING_CLOSERS:
                    buf.append(text[j])
                    j += 1
                flush()
                i = j
                continue
        i += 1
    flush()
    return units


def _join_units(units: list[str]) -> str:
    """把语义单元拼回正文：中文之间不补空格，英文之间补一个空格。"""
    out = ""
    for unit in units:
        if not unit:
            continue
        if not out:
            out = unit
        elif out[-1] in _NO_SPACE_AFTER or _CJK_RE.match(out[-1]):
            out += unit
        else:
            out += " " + unit
    return out


def _split_by_token_budget(text: str, max_tokens: int) -> list[str]:
    """超长单元按 token 预算硬切（逐字符累计权重）。"""
    pieces: list[str] = []
    buf: list[str] = []
    weight = 0.0
    for ch in text:
        w = 1.0 if _CJK_RE.match(ch) else 0.25
        if buf and weight + w > max_tokens:
            pieces.append("".join(buf))
            buf = []
            weight = 0.0
        buf.append(ch)
        weight += w
    if buf:
        pieces.append("".join(buf))
    return pieces


def _tail_by_tokens(text: str, budget: int) -> str:
    """取文本尾部不超过 budget token 的片段。"""
    if budget <= 0:
        return ""
    buf: list[str] = []
    weight = 0.0
    for ch in reversed(text):
        w = 1.0 if _CJK_RE.match(ch) else 0.25
        if weight + w > budget:
            break
        buf.append(ch)
        weight += w
    return "".join(reversed(buf))


def _overlap_tail(text: str, overlap_tokens: int) -> str:
    """取上一片末尾用于 overlap 的整句片段（尽量落在句子边界，50~100 token）。"""
    if overlap_tokens <= 0:
        return ""
    units = split_semantic_units(text)
    picked: list[str] = []
    total = 0
    for unit in reversed(units):
        t = estimate_tokens(unit)
        if total + t > overlap_tokens:
            break
        picked.append(unit)
        total += t
    if picked:
        return _join_units(list(reversed(picked)))
    return _tail_by_tokens(text, overlap_tokens)


@dataclass
class _Draft:
    """切片草稿：语义单元列表 + 开头携带的 overlap 文本。"""

    units: list[str]
    overlap: str

    def render(self) -> str:
        parts = ([self.overlap] if self.overlap else []) + self.units
        return _join_units(parts).strip()


def chunk_text(
    text: str,
    *,
    min_tokens: int | None = None,
    max_tokens: int | None = None,
    overlap_tokens: int | None = None,
) -> list[TextChunk]:
    """B-F02 主入口：把清洗后的正文切成带 overlap 的语义切片。"""
    min_tokens = settings.CHUNK_MIN_TOKENS if min_tokens is None else min_tokens
    max_tokens = settings.CHUNK_MAX_TOKENS if max_tokens is None else max_tokens
    overlap_tokens = (
        settings.CHUNK_OVERLAP_TOKENS if overlap_tokens is None else overlap_tokens
    )

    if min_tokens <= 0 or max_tokens < min_tokens:
        raise ValueError("切片参数非法：需 0 < min_tokens <= max_tokens")
    if overlap_tokens < 0 or overlap_tokens >= min_tokens:
        raise ValueError("overlap_tokens 需满足 0 <= overlap < min_tokens")

    text = text.strip()
    if not text:
        return []

    units = split_semantic_units(text)
    budget = max_tokens - overlap_tokens
    expanded: list[str] = []
    for unit in units:
        if estimate_tokens(unit) > budget:
            expanded.extend(_split_by_token_budget(unit, budget))
        else:
            expanded.append(unit)

    drafts: list[_Draft] = []
    cur_units: list[str] = []
    cur_overlap = ""
    for unit in expanded:
        candidate = _join_units(
            ([cur_overlap] if cur_overlap else []) + cur_units + [unit]
        )
        if cur_units and estimate_tokens(candidate) > max_tokens:
            prev_text = _join_units(
                ([cur_overlap] if cur_overlap else []) + cur_units
            )
            drafts.append(_Draft(units=list(cur_units), overlap=cur_overlap))
            overlap = _overlap_tail(prev_text, overlap_tokens)
            if estimate_tokens(overlap) + estimate_tokens(unit) > max_tokens:
                overlap = _tail_by_tokens(overlap, max_tokens - estimate_tokens(unit))
            cur_overlap = overlap
            cur_units = [unit]
        else:
            cur_units.append(unit)
    if cur_units:
        drafts.append(_Draft(units=cur_units, overlap=cur_overlap))

    # 尾片不足 min_tokens 时先尝试与上一片合并，合并超上限则从上一片尾部回挪语义单元
    while len(drafts) >= 2:
        last = drafts[-1]
        if estimate_tokens(last.render()) >= min_tokens:
            break
        prev = drafts[-2]
        last_without_overlap = _join_units(last.units)
        if (
            estimate_tokens(prev.render()) + estimate_tokens(last_without_overlap)
            <= max_tokens
        ):
            prev.units.extend(last.units)
            drafts.pop()
            continue
        last.overlap = ""
        moved = False
        while len(prev.units) > 1 and estimate_tokens(last.render()) < min_tokens:
            candidate_unit = prev.units[-1]
            remaining = _join_units(
                ([prev.overlap] if prev.overlap else []) + prev.units[:-1]
            )
            if estimate_tokens(remaining) < min_tokens:
                break
            if (
                estimate_tokens(last.render()) + estimate_tokens(candidate_unit)
                > max_tokens
            ):
                break
            prev.units.pop()
            last.units.insert(0, candidate_unit)
            moved = True
        if not moved or estimate_tokens(last.render()) < min_tokens:
            break

    texts = [draft.render() for draft in drafts if draft.render()]

    # 兜底：单元粒度无法再挪（如句子等长导致两侧都卡在 min 边缘）时，按字符级从上一片尾部
    # 挪一小段给尾片，确保多切片场景下每片都落在 [min_tokens, max_tokens]（允许在此处断句）。
    if len(texts) >= 2 and estimate_tokens(texts[-1]) < min_tokens:
        prev_text = texts[-2]
        last_text = texts[-1]
        deficit = min_tokens - estimate_tokens(last_text)
        budget = deficit
        while budget <= deficit + 32:
            tail = _tail_by_tokens(prev_text, budget)
            remaining_prev = prev_text[: len(prev_text) - len(tail)].strip()
            new_last = (tail + last_text).strip()
            if estimate_tokens(new_last) >= min_tokens:
                if (
                    tail
                    and estimate_tokens(new_last) <= max_tokens
                    and estimate_tokens(remaining_prev) >= min_tokens
                ):
                    texts[-2] = remaining_prev
                    texts[-1] = new_last
                break
            budget += 2

    result: list[TextChunk] = []
    for content in texts:
        content = content.strip()
        if not content:
            continue
        result.append(
            TextChunk(
                index=len(result),
                content=content,
                token_count=estimate_tokens(content),
            )
        )
    return result
