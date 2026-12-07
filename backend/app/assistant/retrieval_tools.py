from dataclasses import dataclass
from uuid import UUID

from pydantic_ai import RunContext
from pydantic_ai.toolsets import FunctionToolset

from app.retrieval.retriever import (
    DocumentRetriever,
    FiscalYear,
    Passage,
    QueryText,
    ResultLimit,
    SearchHit,
    SearchRequest,
    Ticker,
)


@dataclass
class DocumentAgentDeps:
    retriever: DocumentRetriever


retrieval_tools = FunctionToolset[DocumentAgentDeps]()


@retrieval_tools.tool
async def search_filings(
    ctx: RunContext[DocumentAgentDeps],
    query: QueryText,
    ticker: Ticker | None = None,
    fiscal_year: FiscalYear | None = None,
    lexical_query: QueryText | None = None,
    limit: ResultLimit = 10,
) -> list[SearchHit]:
    """Search SEC filings for evidence and return ranked passages with nearby context.

    Args:
        query: The question or concept to search for by meaning.
        ticker: Optional company ticker, such as AAPL or GOOGL.
        fiscal_year: Optional fiscal year for the filing.
        lexical_query: Optional focused keywords or quoted phrases for full-text search.
        limit: Maximum number of ranked matches to return.
    """
    request = SearchRequest(
        query=query,
        ticker=ticker,
        fiscal_year=fiscal_year,
        lexical_query=lexical_query,
        limit=limit,
    )
    return await ctx.deps.retriever.search(request)


@retrieval_tools.tool
async def read_chunk(
    ctx: RunContext[DocumentAgentDeps], chunk_id: UUID
) -> Passage | None:
    """Read a source passage by the chunk UUID returned by search.

    Args:
        chunk_id: The chunk UUID from an earlier tool result.
    """
    return await ctx.deps.retriever.read_chunk(chunk_id)


@retrieval_tools.tool
async def read_surrounding_chunks(
    ctx: RunContext[DocumentAgentDeps], chunk_id: UUID
) -> list[Passage]:
    """Read up to one passage on either side of the given chunk in the same filing.

    Args:
        chunk_id: The chunk UUID anchoring the surrounding context.
    """
    return await ctx.deps.retriever.read_surrounding_chunks(chunk_id)
