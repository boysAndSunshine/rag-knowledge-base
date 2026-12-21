"""B-F02 语义切片测试：token 区间 400~800、overlap、语义边界、确定性。"""
import pytest

from app.services.chunker import (
    TextChunk,
    chunk_text,
    estimate_tokens,
    split_semantic_units,
)

_SENTENCE = (
    "第{i}条：企业知识库需要把非结构化文档整理成可检索的语义片段，"
    "并在回答时给出可溯源的引用依据。"
)


def _long_text(n: int = 120) -> str:
    return "".join(_SENTENCE.format(i=i) for i in range(1, n + 1))


def test_estimate_tokens_cjk_and_ascii() -> None:
    assert estimate_tokens("") == 0
    assert estimate_tokens("知识库") == 3
    assert estimate_tokens("abcd") == 1


def test_split_semantic_units_by_sentence_and_newline() -> None:
    units = split_semantic_units("第一句。第二句！\n第三行；最后一句")
    assert units == ["第一句。", "第二句！", "第三行；", "最后一句"]


def test_chunks_within_400_to_800_tokens() -> None:
    chunks = chunk_text(_long_text())
    assert len(chunks) >= 2
    assert [c.index for c in chunks] == list(range(len(chunks)))
    for chunk in chunks:
        assert 400 <= chunk.token_count <= 800
        assert chunk.token_count == estimate_tokens(chunk.content)


def test_adjacent_chunks_keep_overlap() -> None:
    chunks = chunk_text(_long_text())
    assert len(chunks) >= 2
    for index in range(1, len(chunks)):
        # 下一片开头应包含上一片末尾的完整句子（overlap 50~100 token）
        tail_sentence = chunks[index - 1].content.rsplit("。", 2)[-2] + "。"
        assert tail_sentence in chunks[index].content[:250]


def test_chunking_is_deterministic_for_repeated_parse() -> None:
    text = _long_text(90)
    first = chunk_text(text)
    second = chunk_text(text)
    assert len(first) == len(second)
    assert [(c.index, c.token_count, c.content) for c in first] == [
        (c.index, c.token_count, c.content) for c in second
    ]


def test_short_text_returns_single_chunk() -> None:
    chunks = chunk_text("只有一句话。")
    assert len(chunks) == 1
    assert chunks[0].index == 0
    assert chunks[0].content == "只有一句话。"


def test_empty_text_returns_no_chunks() -> None:
    assert chunk_text("   \n\n  ") == []


def test_oversized_sentence_is_split_by_budget() -> None:
    chunks = chunk_text("很长的句子" * 400)
    assert len(chunks) >= 2
    for chunk in chunks:
        assert 400 <= chunk.token_count <= 800


def test_custom_parameters_validation() -> None:
    with pytest.raises(ValueError):
        chunk_text("文本", min_tokens=0)
    with pytest.raises(ValueError):
        chunk_text("文本", min_tokens=400, max_tokens=300)
    with pytest.raises(ValueError):
        chunk_text("文本", min_tokens=400, overlap_tokens=500)


def test_parse_and_chunk_stable_across_repeats() -> None:
    """W9 检验点：同一文件重复解析，切片数完全稳定。"""
    from app.services.document_service import parse_and_chunk

    content = _long_text(70).encode("utf-8")
    _, chunks_a, tokens_a = parse_and_chunk("manual.md", content)
    _, chunks_b, tokens_b = parse_and_chunk("manual.md", content)
    assert len(chunks_a) == len(chunks_b)
    assert tokens_a == tokens_b
    assert all(400 <= c.token_count <= 800 for c in chunks_a if len(chunks_a) > 1)
    assert all(isinstance(c, TextChunk) for c in chunks_a)
