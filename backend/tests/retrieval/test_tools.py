from asyncio import run
from datetime import date
from unittest.mock import AsyncMock
from uuid import UUID

from pydantic_ai import Agent
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel

from app.assistant.retrieval_tools import DocumentAgentDeps, retrieval_tools
from app.retrieval.retriever import DocumentRetriever, Passage, SearchHit, SearchRequest


def test_pydantic_ai_tools_return_typed_retrieval_evidence():
    passage = Passage(
        chunk_id=UUID(int=1),
        document_id=UUID(int=2),
        chunk_index=0,
        content="iPhone net sales\n\nFY25\nApple reported $209,586 million.",
        accession_number="0000320193-25-000079",
        ticker="AAPL",
        form="10-K",
        filing_date=date(2025, 10, 31),
        report_date=date(2025, 9, 27),
        fiscal_year=2025,
        source_url="https://example.test/apple",
        section="Management's Discussion and Analysis",
        pages=[],
    )
    retriever = AsyncMock(spec=DocumentRetriever)
    retriever.search.return_value = [
        SearchHit(
            passage=passage, neighbors=[], score=2 / 61, semantic_rank=1, lexical_rank=1
        )
    ]
    retriever.read_chunk.return_value = passage
    retriever.read_surrounding_chunks.return_value = []

    def model(messages, info):
        assert {tool.name for tool in info.function_tools} == {
            "search_filings",
            "read_chunk",
            "read_surrounding_chunks",
        }
        results = [
            part for part in messages[-1].parts if isinstance(part, ToolReturnPart)
        ]
        if not results:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        "search_filings",
                        {
                            "query": "Phone sales",
                            "ticker": "aapl",
                            "fiscal_year": 2025,
                            "keywords": ["iPhone", "net sales", "product revenue"],
                            "limit": 5,
                        },
                    )
                ]
            )
        if results[0].tool_name == "search_filings":
            assert results[0].content[0].passage.chunk_id == passage.chunk_id
            args = {"chunk_id": str(passage.chunk_id)}
            return ModelResponse(
                parts=[
                    ToolCallPart("read_chunk", args),
                    ToolCallPart("read_surrounding_chunks", args),
                ]
            )
        returned = {part.tool_name: part.content for part in results}
        assert returned["read_chunk"].chunk_id == passage.chunk_id
        assert returned["read_chunk"].lines == [
            "1: iPhone net sales",
            "4: Apple reported $209,586 million.",
        ]
        assert "content" not in returned["read_chunk"].model_dump()
        assert returned["read_surrounding_chunks"] == []
        return ModelResponse(parts=[TextPart("Done")])

    agent = Agent(
        FunctionModel(model), deps_type=DocumentAgentDeps, toolsets=[retrieval_tools]
    )
    result = run(agent.run("Find Apple evidence", deps=DocumentAgentDeps(retriever)))
    assert result.output == "Done"
    retriever.search.assert_awaited_once_with(
        SearchRequest(
            query="Phone sales",
            ticker="AAPL",
            fiscal_year=2025,
            lexical_query='"iPhone" OR "net sales" OR "product revenue"',
            limit=5,
        )
    )
    retriever.read_chunk.assert_awaited_once_with(passage.chunk_id)
    retriever.read_surrounding_chunks.assert_awaited_once_with(passage.chunk_id)
