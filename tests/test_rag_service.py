"""带引用回答服务单测（B-F05）：Prompt、角标归一化、无依据拒答。"""
import asyncio

import pytest

from app.core.config import settings
from app.services import rag_service
from app.services.retrieval_service import RetrievedChunk


def _hit(chunk_id: int, filename: str, content: str, score: float) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id,
        doc_id="doc-1",
        kb_id="demo-kb",
        chunk_index=0,
        filename=filename,
        content=content,
        score=score,
    )


def test_build_user_prompt_numbers_evidence() -> None:
    hits = [_hit(11, "a.md", "年假 10 天", 0.62), _hit(12, "b.md", "病假需证明", 0.55)]
    prompt = rag_service.build_user_prompt("年假几天？", hits)
    assert "问题：年假几天？" in prompt
    assert "[1] 来源：a.md" in prompt
    assert "[2] 来源：b.md" in prompt
    assert "年假 10 天" in prompt


def test_normalize_citation_markers_drops_out_of_range() -> None:
    assert rag_service.normalize_citation_markers("年假 10 天 [1][2][9]", 2) == "年假 10 天 [1][2]"
    assert rag_service.normalize_citation_markers("不确定 [3]", 0) == "不确定 "


def test_answer_question_includes_citations() -> None:
    hits = [_hit(11, "a.md", "年假 10 天", 0.62), _hit(12, "b.md", "病假需证明", 0.58)]

    async def fake_search(query, *, top_k, kb_id):  # noqa: ANN001
        assert query == "年假几天"
        return hits

    async def fake_generate(system_prompt, user_prompt):  # noqa: ANN001
        assert "[1]" in user_prompt and "[2]" in user_prompt
        assert "禁止使用任何外部知识" in system_prompt
        return "年假为每年 10 天 [1]，病假需提供证明 [2]。"

    result = asyncio.run(
        rag_service.answer_question(
            "年假几天", search_fn=fake_search, generate_fn=fake_generate
        )
    )
    assert result.refused is False
    assert "[1]" in result.answer and "[2]" in result.answer
    assert [c.index for c in result.citations] == [1, 2]
    assert result.citations[0].filename == "a.md"
    assert result.citation_repaired is False


def test_answer_question_refuses_without_llm_when_no_hits() -> None:
    called = False

    async def fake_search(*args, **kwargs):  # noqa: ANN002, ANN003
        return []

    async def fake_generate(*args, **kwargs):  # noqa: ANN002, ANN003
        nonlocal called
        called = True
        return "编造的答案 [1]"

    result = asyncio.run(
        rag_service.answer_question(
            "火箭发动机怎么造", search_fn=fake_search, generate_fn=fake_generate
        )
    )
    assert result.refused is True
    assert result.answer == settings.RAG_REFUSAL_TEXT
    assert result.citations == []
    assert called is False


def test_answer_question_refuses_when_score_below_threshold() -> None:
    async def fake_search(*args, **kwargs):  # noqa: ANN002, ANN003
        return [_hit(11, "a.md", "无关内容", 0.31)]

    async def fake_generate(*args, **kwargs):  # noqa: ANN002, ANN003
        raise AssertionError("低分命中不应调用大模型")

    result = asyncio.run(
        rag_service.answer_question(
            "完全无关的问题", search_fn=fake_search, generate_fn=fake_generate
        )
    )
    assert result.refused is True
    assert result.hit_count == 1
    assert result.top_score == pytest.approx(0.31)


def test_answer_question_repairs_missing_marker_and_handles_model_refusal() -> None:
    hits = [_hit(11, "a.md", "年假 10 天", 0.62)]

    async def fake_search(*args, **kwargs):  # noqa: ANN002, ANN003
        return hits

    async def fake_generate_missing(*args, **kwargs):  # noqa: ANN002, ANN003
        return "年假为每年 10 天。"

    result = asyncio.run(
        rag_service.answer_question(
            "年假几天", search_fn=fake_search, generate_fn=fake_generate_missing
        )
    )
    assert result.answer.endswith("[1]")
    assert result.citation_repaired is True

    async def fake_generate_refusal(*args, **kwargs):  # noqa: ANN002, ANN003
        return settings.RAG_REFUSAL_TEXT

    refused = asyncio.run(
        rag_service.answer_question(
            "年假几天", search_fn=fake_search, generate_fn=fake_generate_refusal
        )
    )
    assert refused.refused is True
    assert refused.citations == []
