from dataclasses import dataclass, field
from uuid import UUID

from openai import OpenAIError
from pydantic import Field, computed_field
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.toolsets import FunctionToolset
from sqlalchemy.exc import SQLAlchemyError

from app.chat.progress import ReportProgress, RetrievalError, ignore_progress
from app.grounding.validator import citable_quote
from app.retrieval.keywords import SearchKeywords, keyword_query
from app.retrieval.queries import FactFilter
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


class ToolPassage(Passage):
    content: str = Field(exclude=True)

    @computed_field
    @property
    def lines(self) -> list[str]:
        return [
            f"{number}: {' '.join(quote.split())}"
            for number, line in enumerate(self.content.splitlines(), 1)
            if (quote := citable_quote(line)) is not None
        ]


class ToolSearchHit(SearchHit):
    passage: ToolPassage
    neighbors: list[ToolPassage]


@dataclass
class DocumentAgentDeps:
    retriever: DocumentRetriever
    evidence: dict[UUID, Passage] = field(default_factory=dict)
    report: ReportProgress = ignore_progress

    def record(self, passages: list[Passage]) -> None:
        self.evidence.update((passage.chunk_id, passage) for passage in passages)

    def require_seen(self, chunk_id: UUID) -> None:
        if chunk_id not in self.evidence:
            raise ModelRetry(
                "Use a chunk ID returned by a retrieval tool in this turn."
            )


retrieval_tools = FunctionToolset[DocumentAgentDeps]()


@retrieval_tools.tool
async def search_filings(
    ctx: RunContext[DocumentAgentDeps],
    query: QueryText,
    keywords: SearchKeywords,
    ticker: Ticker | None = None,
    fiscal_year: FiscalYear | None = None,
    limit: ResultLimit = 5,
    fact: FactFilter | None = None,
) -> list[ToolSearchHit]:
    """Search SEC filings for evidence and return ranked passages with nearby context.

    Args:
        query: The question or concept to search for by meaning.
        keywords: Three to five distinct terms or short phrases likely to appear in the filings.
        ticker: Optional company ticker, such as AAPL or GOOGL.
        fiscal_year: Optional fiscal year for the filing.
        limit: Maximum number of ranked matches to return.
        fact: Exact XBRL concept, unit, period and optional dimensions for a tagged fact lookup.
    """
    request = SearchRequest(
        query=query,
        ticker=ticker,
        fiscal_year=fiscal_year,
        lexical_query=keyword_query(keywords),
        limit=limit,
        fact=fact,
    )
    ctx.deps.report("searching")
    try:
        hits = await ctx.deps.retriever.search(request)
    except (OpenAIError, SQLAlchemyError, ValueError) as exc:
        raise RetrievalError("Filing search failed") from exc
    if hits:
        ctx.deps.report("reviewing")
    for hit in hits:
        ctx.deps.record([hit.passage, *hit.neighbors])
    return [ToolSearchHit.model_validate(hit.model_dump()) for hit in hits]


@retrieval_tools.tool
async def read_chunk(
    ctx: RunContext[DocumentAgentDeps], chunk_id: UUID
) -> ToolPassage | None:
    """Read a source passage by the chunk UUID returned by search.

    Args:
        chunk_id: The chunk UUID from an earlier tool result.
    """
    ctx.deps.require_seen(chunk_id)
    ctx.deps.report("reviewing")
    try:
        passage = await ctx.deps.retriever.read_chunk(chunk_id)
    except (SQLAlchemyError, ValueError) as exc:
        raise RetrievalError("Passage lookup failed") from exc
    if passage is not None:
        ctx.deps.record([passage])
        return ToolPassage.model_validate(passage.model_dump())
    return None


@retrieval_tools.tool
async def read_surrounding_chunks(
    ctx: RunContext[DocumentAgentDeps], chunk_id: UUID
) -> list[ToolPassage]:
    """Read up to one passage on either side of the given chunk in the same filing.

    Args:
        chunk_id: The chunk UUID anchoring the surrounding context.
    """
    ctx.deps.require_seen(chunk_id)
    ctx.deps.report("reviewing")
    try:
        neighbors = await ctx.deps.retriever.read_surrounding_chunks(chunk_id)
    except (SQLAlchemyError, ValueError) as exc:
        raise RetrievalError("Neighbor lookup failed") from exc
    ctx.deps.record(neighbors)
    return [ToolPassage.model_validate(passage.model_dump()) for passage in neighbors]
