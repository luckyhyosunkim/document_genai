import json
from asyncio import run
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql

from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.keywords import KeywordSelection
from app.retrieval.queries import filing_filters, lexical_query, semantic_query
from app.retrieval.retriever import DocumentRetriever, SearchRequest


def test_rrf_uses_ranks_and_deterministic_ties():
    first, second, shared = (UUID(int=value) for value in (1, 2, 3))
    combined = reciprocal_rank_fusion([second, shared, shared], [first, shared])
    assert [hit.chunk_id for hit in combined] == [shared, first, second]
    assert combined[0].score == 2 / 62
    assert (combined[0].semantic_rank, combined[0].lexical_rank) == (2, 2)
    assert combined[1].semantic_rank is None
    assert reciprocal_rank_fusion([], [first])[0].score == 1 / 61
    assert reciprocal_rank_fusion([], []) == []


def test_queries_share_parameterized_filters_and_use_expected_operators():
    text = '"iPhone" Apple\'s'
    filters = filing_filters("AAPL", 2025)
    dense = semantic_query([0.5], filters).compile(dialect=postgresql.dialect())
    lex = lexical_query(text, filters).compile(dialect=postgresql.dialect())
    assert "AS MATERIALIZED" in str(dense)
    assert "<=>" in str(dense)
    assert dense.params["query_embedding"] == [0.5]
    assert "websearch_to_tsquery" in str(lex)
    assert "@@" in str(lex) and "ts_rank_cd" in str(lex)
    assert text not in str(lex) and lex.params["lexical_query"] == text
    for compiled in (dense, lex):
        assert "source_documents.ticker" in str(compiled)
        assert (
            "coalesce(source_documents.report_date, source_documents.filing_date)"
            in str(compiled)
        )
        assert {"AAPL", 2025, 50} <= {
            value for value in compiled.params.values() if not isinstance(value, list)
        }
    unfiltered = str(semantic_query([0.5], []))
    assert "ORDER BY distance\n LIMIT" in unfiltered
    assert "MATERIALIZED" not in unfiltered


def test_request_rejects_blank_text_and_unbounded_results():
    with pytest.raises(ValidationError):
        SearchRequest(query="  ")
    with pytest.raises(ValidationError):
        SearchRequest(query="Revenue", limit=11)
    assert (
        SearchRequest(query=" Revenue ", ticker="aapl").model_dump()["ticker"] == "AAPL"
    )


def sample_row(chunk: int, document: int, index: int) -> dict:
    return {
        "chunk_id": UUID(int=chunk),
        "document_id": UUID(int=document),
        "chunk_index": index,
        "content": "iPhone revenue",
        "accession_number": "0000320193-25-000079",
        "ticker": "AAPL",
        "form": "10-K",
        "filing_date": date(2025, 10, 31),
        "report_date": date(2025, 9, 27),
        "fiscal_year": 2025,
        "source_url": "https://example.test/filing",
        "section": None,
        "pages": [],
    }


@pytest.mark.parametrize(
    ("override", "expected_keywords"),
    [(None, '"iPhone" OR "net sales" OR "product revenue"'), ('"iPhone"', '"iPhone"')],
)
def test_retriever_loads_ranked_passages_and_neighbors_by_filing(
    override, expected_keywords
):
    engine = MagicMock()
    connection = engine.begin.return_value.__enter__.return_value
    client = MagicMock()
    client.embeddings.create = AsyncMock(
        return_value=SimpleNamespace(
            data=[SimpleNamespace(index=0, embedding=[0.25] * 1536)]
        )
    )
    client.responses.parse = AsyncMock(
        return_value=SimpleNamespace(
            output_parsed=KeywordSelection(
                terms=["iPhone", ' "net  sales" ', "product revenue"]
            )
        )
    )
    connection.scalars.side_effect = [[UUID(int=2), UUID(int=1)], [UUID(int=1)]]

    def execute(statement):
        if str(statement).startswith("SET"):
            return None
        values = statement.compile().params.values()
        if [UUID(int=1), UUID(int=2)] in values:
            return SimpleNamespace(
                mappings=lambda: [sample_row(2, 20, 4), sample_row(1, 10, 0)]
            )
        assert [(UUID(int=10), 1), (UUID(int=20), 3), (UUID(int=20), 5)] in values
        return SimpleNamespace(
            mappings=lambda: [sample_row(3, 10, 1), sample_row(4, 20, 3)]
        )

    connection.execute.side_effect = execute
    retriever = DocumentRetriever(
        engine, client, "text-embedding-3-small", 1536, keyword_model="chat-model"
    )
    hits = run(
        retriever.search(
            SearchRequest(query="Phone sales", lexical_query=override, ticker="AAPL")
        )
    )
    assert [hit.passage.chunk_id.int for hit in hits] == [1, 2]
    assert [[neighbor.chunk_id.int for neighbor in hit.neighbors] for hit in hits] == [
        [3],
        [4],
    ]
    assert hits[0].passage.pages == []
    assert any(
        "READ ONLY" in str(call.args[0]) for call in connection.execute.call_args_list
    )
    client.embeddings.create.assert_awaited_once_with(
        model="text-embedding-3-small", dimensions=1536, input="Phone sales"
    )
    assert (
        connection.scalars.call_args_list[1].args[0].compile().params["lexical_query"]
        == expected_keywords
    )
    if override is None:
        client.responses.parse.assert_awaited_once()
        extraction = client.responses.parse.await_args.kwargs
        assert extraction["model"] == "chat-model"
        assert extraction["text_format"] is KeywordSelection
        assert json.loads(extraction["input"]) == {
            "query": "Phone sales",
            "ticker": "AAPL",
        }
    else:
        client.responses.parse.assert_not_awaited()


@pytest.mark.parametrize(
    "terms",
    [
        ["revenue", "net sales"],
        ["A", "B", "C", "D", "E", "F"],
        ["iPhone", " IPHONE ", "net sales"],
        ["iPhone", "net sales", '"-"'],
    ],
)
def test_keyword_selection_requires_three_to_five_distinct_search_terms(terms):
    with pytest.raises(ValidationError):
        KeywordSelection(terms=terms)


def test_invalid_embedding_fails_before_querying_the_database():
    engine = MagicMock()
    client = MagicMock()
    client.embeddings.create = AsyncMock(
        return_value=SimpleNamespace(data=[SimpleNamespace(index=0, embedding=[0.25])])
    )
    retriever = DocumentRetriever(
        engine, client, "text-embedding-3-small", 1536, keyword_model="chat-model"
    )
    with pytest.raises(ValueError, match="invalid query vector"):
        run(retriever.search(SearchRequest(query="revenue")))
    engine.begin.assert_not_called()
