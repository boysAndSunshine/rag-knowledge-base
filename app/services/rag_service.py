"""带引用回答生成服务（B-F05）：检索证据 → Prompt → 引用角标归一化 → 无依据兜底拒答。"""
from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from app.core.config import settings
from app.services.llm_client import generate_text
from app.services.retrieval_service import RetrievedChunk, semantic_search

CitationMarkerPattern = re.compile(r"\[(\d+)\]")

SYSTEM_PROMPT = """你是企业知识库问答助手。必须严格遵守以下规则：
1. 只能依据「参考资料」中的信息回答，禁止使用任何外部知识或自行推断补全。
2. 每个事实性句子末尾必须用 [1]、[2] 等角标标注来源编号，编号对应参考资料序号。
3. 如果参考资料不足以回答用户问题，只输出一句话：「根据现有知识库资料，无法回答该问题。」，不得编造、不得猜测、不得输出任何角标。
4. 回答简洁、分点清晰，不输出「参考资料」以外的编号。"""

GenerateFn = Callable[[str, str], Awaitable[str]]
SearchFn = Callable[..., Awaitable[list[RetrievedChunk]]]


@dataclass
class Citation:
    """回答中一个角标对应的来源证据。"""

    index: int
    doc_id: str | None
    kb_id: str | None
    chunk_id: int | None
    chunk_index: int | None
    filename: str | None
    content: str
    score: float


@dataclass
class RAGAnswer:
    """一次带引用问答的完整结果。"""

    query: str
    answer: str
    citations: list[Citation] = field(default_factory=list)
    refused: bool = False
    hit_count: int = 0
    top_score: float = 0.0
    citation_repaired: bool = False
    model: str = ""


def build_user_prompt(query: str, hits: list[RetrievedChunk]) -> str:
    """把命中切片按 [1][2] 编号拼成参考资料。"""
    lines = [f"问题：{query}", "", "参考资料："]
    for index, hit in enumerate(hits, start=1):
        lines.append(f"[{index}] 来源：{hit.filename or '未知文档'}")
        lines.append(f"内容：{hit.content}")
        lines.append("")
    return "\n".join(lines).strip()


def build_citations(hits: list[RetrievedChunk]) -> list[Citation]:
    """构造与 Prompt 编号一一对应的引用清单（正文截断用于前端展示）。"""
    return [
        Citation(
            index=index,
            doc_id=hit.doc_id,
            kb_id=hit.kb_id,
            chunk_id=hit.chunk_id,
            chunk_index=hit.chunk_index,
            filename=hit.filename,
            content=hit.content[:240],
            score=hit.score,
        )
        for index, hit in enumerate(hits, start=1)
    ]


def normalize_citation_markers(answer: str, max_index: int) -> str:
    """剔除超出参考资料范围的角标，避免引用不存在证据。"""
    if max_index <= 0:
        return CitationMarkerPattern.sub("", answer)
    return CitationMarkerPattern.sub(
        lambda m: m.group(0) if 1 <= int(m.group(1)) <= max_index else "", answer
    )


def is_refusal(answer: str) -> bool:
    """识别模型按 Prompt 触发的拒答。"""
    return settings.RAG_REFUSAL_TEXT in answer or (
        "无法回答" in answer and not CitationMarkerPattern.search(answer)
    )


async def answer_question(
    query: str,
    *,
    top_k: int | None = None,
    kb_id: str | None = None,
    min_score: float | None = None,
    search_fn: SearchFn | None = None,
    generate_fn: GenerateFn | None = None,
) -> RAGAnswer:
    """检索 → 相关性门禁 → 生成带 [1][2] 的回答；无依据直接拒答，不调用大模型。"""
    query = query.strip()
    if not query:
        raise ValueError("query 不能为空")

    threshold = settings.RAG_MIN_SCORE if min_score is None else min_score
    hits = await (search_fn or semantic_search)(query, top_k=top_k, kb_id=kb_id)
    relevant = [hit for hit in hits if hit.score >= threshold]
    top_score = max((hit.score for hit in hits), default=0.0)

    if not relevant:
        return RAGAnswer(
            query=query,
            answer=settings.RAG_REFUSAL_TEXT,
            refused=True,
            hit_count=len(hits),
            top_score=top_score,
            model=settings.LLM_MODEL,
        )

    citations = build_citations(relevant)
    user_prompt = build_user_prompt(query, relevant)

    async def default_generate(system_prompt: str, user_text: str) -> str:
        return await generate_text(system_prompt=system_prompt, user_prompt=user_text)

    raw_answer = await (generate_fn or default_generate)(SYSTEM_PROMPT, user_prompt)
    answer = normalize_citation_markers(raw_answer, len(citations)).strip()

    refused = is_refusal(answer)
    repaired = False
    if refused:
        answer = settings.RAG_REFUSAL_TEXT
        citations = []
    elif not CitationMarkerPattern.search(answer):
        # 模型漏标角标时补挂首条证据，保证输出可溯源
        answer = f"{answer} [1]"
        repaired = True

    return RAGAnswer(
        query=query,
        answer=answer,
        citations=citations,
        refused=refused,
        hit_count=len(hits),
        top_score=top_score,
        citation_repaired=repaired,
        model=settings.LLM_MODEL,
    )
