import asyncio
from datetime import date
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest
from pydantic import ValidationError
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.messages import (
    ModelResponse,
    RetryPromptPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import FunctionModel

from app.assistant.agent import REFUSALS, build_agent, render_answer, run_answer
from app.assistant.outputs import GroundedAnswer
from app.assistant.retrieval_tools import DocumentAgentDeps
from app.chat.schemas import TextPart, UIMessage
from app.grounding.tables import table_for_quote
from app.retrieval.retriever import DocumentRetriever, Passage, SearchHit

PASSAGE = Passage(
    chunk_id=UUID(int=1),
    document_id=UUID(int=10),
    chunk_index=59,
    content="iPhone net sales\nwere $209,586 million.",
    accession_number="0000320193-25-000079",
    ticker="AAPL",
    form="10-K",
    fiscal_year=2025,
    filing_date=date(2025, 10, 31),
    report_date=date(2025, 9, 27),
    source_url="https://www.sec.gov/filing",
    section="Revenue",
    pages=[],
)


def claim(chunk_id=PASSAGE.chunk_id, line=2, **extra):
    return {
        "status": "answered",
        "claims": [
            {
                "text": "iPhone net sales were $209,586 million.",
                "citations": [
                    {
                        "chunk_id": str(chunk_id),
                        "line": line,
                        **extra,
                    }
                ],
            }
        ],
    }


def legacy_calculation():
    answer = claim()
    answer["claims"][0].update(
        calculation="difference", text="Sales changed by {result}."
    )
    return answer


def test_legacy_passage_uses_quoted_line_when_model_supplies_a_column():
    deps = DocumentAgentDeps(AsyncMock(spec=DocumentRetriever))
    deps.record([PASSAGE])
    answer = GroundedAnswer.model_validate(claim(columns=[0]))

    _, citation = render_answer(answer, deps)

    assert citation.data.quote == PASSAGE.content.splitlines()[1]
    assert citation.data.columns == []


def test_legacy_google_cloud_citation_reads_years_below_spanning_header():
    markdown_dir = Path(__file__).resolve().parents[3] / "data" / "markdown"
    filing = next((markdown_dir / "2024").glob("googl_10-k_*.md"))
    markdown = filing.read_text()
    line = next(
        line
        for line in markdown.splitlines()
        if line.startswith("| Google Cloud ") and "43,229" in line
    )
    quote = " | ".join(cell.strip() for cell in line.split("|")).strip()

    table = table_for_quote(markdown, quote)

    assert table is not None
    assert table.headers == [
        "Category",
        "FY2023 (USD millions)",
        "FY2024 (USD millions)",
    ]
    assert len(table.rows) == 10
    assert table.cited_row is not None
    assert table.rows[table.cited_row] == ["Google Cloud", "33,088", "43,229"]


@pytest.mark.parametrize(
    "invalid",
    [
        claim(UUID(int=2)),
        claim(line=3),
        claim(quote="Fabricated quote"),
        legacy_calculation(),
    ],
)
def test_agent_retries_bad_evidence_and_renders_server_metadata(invalid):
    retriever = AsyncMock(spec=DocumentRetriever)
    neighbor = PASSAGE.model_copy(update={"chunk_id": UUID(int=3), "chunk_index": 58})
    retriever.search.return_value = [
        SearchHit(
            passage=neighbor,
            neighbors=[PASSAGE],
            score=0.03,
            semantic_rank=1,
            lexical_rank=1,
        )
    ]
    outputs = iter([invalid, claim()])

    def model(messages, info):
        last = messages[-1].parts[0]
        if isinstance(last, RetryPromptPart) and invalid["claims"][0].get(
            "calculation"
        ):
            assert "Set calculation to null" in str(last.content)
        if not isinstance(last, (ToolReturnPart, RetryPromptPart)):
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        "search_filings",
                        {
                            "query": "iPhone sales",
                            "keywords": ["iPhone", "net sales", "product revenue"],
                            "ticker": "AAPL",
                        },
                    )
                ]
            )
        return ModelResponse(
            parts=[ToolCallPart(info.output_tools[0].name, next(outputs))]
        )

    stages = []
    answer, citation = asyncio.run(
        run_answer(
            build_agent(FunctionModel(model)),
            DocumentAgentDeps(retriever, report=stages.append),
            "What were sales?",
            [],
        )
    )
    assert answer.text.endswith("[1]")
    assert stages[:4] == ["preparing", "searching", "reviewing", "preparing"]
    assert stages[-1] == "checking"
    assert citation.data.chunk_id == PASSAGE.chunk_id
    assert citation.data.quote == PASSAGE.content.splitlines()[1]
    assert citation.data.source_url == PASSAGE.source_url
    assert citation.data.pages == []
    retriever.search.assert_awaited_once()


def test_agent_fails_closed_after_bounded_corrections_and_blocks_unsurfaced_reads():
    retriever = AsyncMock(spec=DocumentRetriever)
    calls = []

    def model(messages, info):
        calls.append(messages[-1])
        if len(calls) == 1:
            return ModelResponse(
                parts=[ToolCallPart("read_chunk", {"chunk_id": str(PASSAGE.chunk_id)})]
            )
        rejected = messages[-1].parts[0]
        assert isinstance(rejected, ToolReturnPart) and rejected.outcome == "retried"
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, claim())])

    with pytest.raises(UnexpectedModelBehavior):
        asyncio.run(
            run_answer(
                build_agent(FunctionModel(model)),
                DocumentAgentDeps(retriever),
                "Question",
                [],
            )
        )
    assert len(calls) == 4
    retriever.read_chunk.assert_not_awaited()


@pytest.mark.parametrize("status", ["insufficient_evidence", "out_of_scope"])
def test_fixed_responses_have_no_model_authored_claims(status):
    def model(messages, info):
        return ModelResponse(
            parts=[
                ToolCallPart(
                    info.output_tools[0].name, {"status": status, "claims": []}
                )
            ]
        )

    parts = asyncio.run(
        run_answer(
            build_agent(FunctionModel(model)),
            DocumentAgentDeps(AsyncMock()),
            "Question",
            [],
        )
    )
    assert parts == [TextPart(type="text", text=REFUSALS[status])]


def test_citations_are_required_for_each_claim():
    with pytest.raises(ValidationError):
        GroundedAnswer.model_validate(
            {"status": "answered", "claims": [{"text": "Uncited", "citations": []}]}
        )


def test_line_citations_copy_the_original_and_reject_unknown_lines():
    from app.assistant.outputs import EvidenceQuote
    from app.grounding.validator import source_quote

    one = EvidenceQuote(chunk_id=PASSAGE.chunk_id, line=1)
    both = EvidenceQuote(chunk_id=PASSAGE.chunk_id, line=2)
    missing = EvidenceQuote(chunk_id=PASSAGE.chunk_id, line=3)
    assert source_quote(one, PASSAGE.content) == "iPhone net sales"
    assert source_quote(both, PASSAGE.content) == PASSAGE.content.splitlines()[1]
    assert source_quote(missing, PASSAGE.content) is None


def test_answer_timeout_cancels_the_model_run(monkeypatch):
    monkeypatch.setattr("app.assistant.agent.TURN_TIMEOUT_SECONDS", 0.01)
    cancelled = []

    async def model(messages, info):
        try:
            await asyncio.sleep(10)
        finally:
            cancelled.append(True)

    with pytest.raises(TimeoutError):
        asyncio.run(
            run_answer(
                build_agent(FunctionModel(model)),
                DocumentAgentDeps(AsyncMock()),
                "Question",
                [],
            )
        )
    assert cancelled == [True]


def test_stream_cancels_generation_on_disconnect_and_does_not_commit(monkeypatch):
    from app.chat import stream

    async def check():
        stopped = asyncio.Event()

        async def prepare(*args):
            try:
                await asyncio.sleep(10)
            finally:
                stopped.set()

        request = MagicMock(is_disconnected=AsyncMock(return_value=True))
        save = AsyncMock()
        monkeypatch.setattr(stream, "prepare_reply", prepare)
        monkeypatch.setattr(stream, "save_turn", save)
        monkeypatch.setattr(stream, "KEEPALIVE_SECONDS", 0.01)
        user = UIMessage(
            id="request", role="user", parts=[TextPart(type="text", text="Question")]
        )
        frames = [
            frame
            async for frame in stream.stream_reply(
                request, UUID(int=1), UUID(int=2), "token", user, None
            )
        ]
        assert frames == [": preparing reply\n\n"]
        assert stopped.is_set()
        save.assert_not_awaited()

    asyncio.run(check())
