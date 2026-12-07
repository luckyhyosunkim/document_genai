import asyncio
from argparse import ArgumentParser

from pydantic import ValidationError

from app.retrieval.retriever import SearchRequest, open_retriever


async def run(request: SearchRequest) -> None:
    async with open_retriever() as retriever:
        hits = await retriever.search(request)
    if not hits:
        print("No matching passages.")
        return

    for rank, hit in enumerate(hits, 1):
        passage = hit.passage
        print(
            f"{rank}. {passage.ticker} FY{passage.fiscal_year} {passage.form} · chunk {passage.chunk_index} · {passage.chunk_id}"
        )
        print(
            f"   Semantic rank {hit.semantic_rank or '—'} · lexical rank {hit.lexical_rank or '—'} · RRF {hit.score:.6f}"
        )
        section = passage.section or "Section unavailable"
        pages = ", ".join(map(str, passage.pages)) or "unavailable"
        print(f"   {section} · pages {pages} · accession {passage.accession_number}")
        print(f"   {' '.join(passage.content.split())[:360]}")
        print(f"   {passage.source_url}")


def main() -> None:
    parser = ArgumentParser(
        description="Inspect hybrid retrieval results from the SEC filings corpus."
    )
    parser.add_argument("query", help="Question to search for by meaning.")
    parser.add_argument(
        "--lexical-query",
        help="Override automatic keyword extraction for full-text search.",
    )
    parser.add_argument("--ticker", help="Filter by company ticker.")
    parser.add_argument("--fiscal-year", type=int, help="Filter by fiscal year.")
    parser.add_argument(
        "--limit", type=int, default=10, help="Maximum results, from 1 to 10."
    )
    args = parser.parse_args()
    try:
        request = SearchRequest(**vars(args))
    except ValidationError as exc:
        parser.error(str(exc))
    asyncio.run(run(request))


if __name__ == "__main__":
    main()
