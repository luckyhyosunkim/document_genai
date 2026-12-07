from asyncio import run

import pytest

from app.retrieval.retriever import SearchRequest, open_retriever

APPLE_REVENUE_TABLE = ("net sales by category", "209,586", "109,158")
CORPUS_CASES = [
    (
        "Apple revenue mix keyword",
        SearchRequest(
            query="Apple net sales by category iPhone Services Mac iPad",
            lexical_query="iPhone Services Mac iPad",
            ticker="AAPL",
            fiscal_year=2025,
        ),
        APPLE_REVENUE_TABLE,
    ),
    (
        "Apple revenue mix paraphrase",
        SearchRequest(
            query="How much of Apple's sales came from its different product lines and subscriptions in fiscal 2025?",
            ticker="AAPL",
            fiscal_year=2025,
        ),
        APPLE_REVENUE_TABLE,
    ),
    (
        "Alphabet cloud 2024",
        SearchRequest(
            query="Alphabet's Google Cloud segment annual revenue in 2024",
            lexical_query='"Google Cloud" "total revenues"',
            ticker="GOOGL",
            fiscal_year=2024,
        ),
        ("google cloud", "43,229"),
    ),
    (
        "Alphabet cloud 2025",
        SearchRequest(
            query="Alphabet's Google Cloud segment annual revenue in 2025",
            lexical_query='"Google Cloud" "total revenues"',
            ticker="GOOGL",
            fiscal_year=2025,
        ),
        ("google cloud", "58,705"),
    ),
    (
        "NVIDIA supply constraints",
        SearchRequest(
            query="How does NVIDIA describe data center supply constraints, manufacturing capacity, and extended lead times?",
            lexical_query='"supply constraints" OR "extended lead times"',
            ticker="NVDA",
            fiscal_year=2025,
        ),
        ("supply constraints", "lead times"),
    ),
    (
        "Amazon outside the corpus",
        SearchRequest(query="AWS operating income and margin", ticker="AMZN"),
        (),
    ),
    (
        "Apple across the unfiltered corpus",
        SearchRequest(
            query="Apple fiscal 2025 net sales by category: iPhone, Services, Mac, iPad and Wearables",
            lexical_query='"net sales" iPhone Services',
        ),
        APPLE_REVENUE_TABLE,
    ),
]


@pytest.mark.integration
def test_hybrid_search_on_ingested_sec_corpus():
    async def check():
        failures = []
        async with open_retriever() as retriever:
            for name, request, expected in CORPUS_CASES:
                hits = await retriever.search(request)
                print(f"\n{name}")
                evidence = []
                for fused_rank, hit in enumerate(hits, 1):
                    passage = hit.passage
                    assert request.ticker in (None, passage.ticker)
                    assert request.fiscal_year in (None, passage.fiscal_year)
                    assert all(
                        neighbor.document_id == passage.document_id
                        and abs(neighbor.chunk_index - passage.chunk_index) == 1
                        for neighbor in hit.neighbors
                    )
                    # Financial tables can span consecutive stored chunks.
                    context = "\n".join(
                        chunk.content for chunk in (passage, *hit.neighbors)
                    ).casefold()
                    if expected and all(
                        term.casefold() in context for term in expected
                    ):
                        evidence.append(fused_rank)
                    print(
                        f"RRF {fused_rank:>2} · semantic {hit.semantic_rank} · lexical {hit.lexical_rank} · {passage.accession_number} index {passage.chunk_index}"
                    )
                if expected and not evidence:
                    failures.append(f"{name}: expected evidence missing from top 10")
                if not expected and hits:
                    failures.append(f"{name}: expected zero hits")
                print(f"Evidence ranks: {evidence or 'none'}")
                if evidence:
                    first = hits[evidence[0] - 1]
                    assert (
                        await retriever.read_chunk(first.passage.chunk_id)
                        == first.passage
                    )
                    assert (
                        await retriever.read_surrounding_chunks(first.passage.chunk_id)
                        == first.neighbors
                    )
        assert not failures, "\n".join(failures)

    run(check())
