from asyncio import to_thread
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from datetime import date
from math import isfinite
from typing import Annotated
from uuid import UUID

from openai import AsyncOpenAI
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import (
    Connection,
    Engine,
    Select,
    create_engine,
    make_url,
    select,
    text,
    tuple_,
)

from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.keywords import extract_keyword_query
from app.retrieval.queries import (
    CHUNKS,
    DOCUMENTS,
    FISCAL_YEAR,
    FactFilter,
    fact_filter,
    filing_filters,
    lexical_query,
    passage_query,
    semantic_query,
)

QueryText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
]
Ticker = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_upper=True,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9.\-]{0,11}$",
    ),
]
FiscalYear = Annotated[int, Field(ge=1, le=9999)]
ResultLimit = Annotated[int, Field(ge=1, le=10)]


class SearchRequest(BaseModel):
    query: QueryText
    lexical_query: QueryText | None = None
    ticker: Ticker | None = None
    fiscal_year: FiscalYear | None = None
    limit: ResultLimit = 10
    fact: FactFilter | None = None


class RowReference(BaseModel):
    row: int
    columns: list[int]


class Passage(BaseModel):
    chunk_id: UUID
    document_id: UUID
    revision_id: UUID | None = None
    table_id: UUID | None = None
    line_refs: dict[str, RowReference] | None = None
    source_table: dict | None = Field(default=None, exclude=True)
    linked_facts: dict | None = Field(default=None, exclude=True)
    chunk_index: int
    content: str
    accession_number: str
    ticker: str
    form: str
    filing_date: date
    report_date: date | None
    fiscal_year: int
    source_url: str
    section: str | None
    pages: list[int]


class SearchHit(BaseModel):
    passage: Passage
    neighbors: list[Passage]
    score: float
    semantic_rank: int | None
    lexical_rank: int | None


def neighboring_positions(passage: Passage) -> list[tuple[UUID, int]]:
    return [
        (passage.document_id, index)
        for index in (passage.chunk_index - 1, passage.chunk_index + 1)
        if index >= 0
    ]


def fetch_passages(connection: Connection, statement: Select) -> list[Passage]:
    rows = connection.execute(statement).mappings()
    return [Passage.model_validate(row) for row in rows]


class DocumentRetriever:
    def __init__(
        self,
        engine: Engine,
        client: AsyncOpenAI,
        model: str,
        dimensions: int,
        *,
        keyword_model: str,
    ) -> None:
        if dimensions != CHUNKS.c.embedding.type.dim:
            raise ValueError(
                "OpenAI embedding dimensions must match document_chunks.embedding"
            )
        self.engine = engine
        self.client = client
        self.model = model
        self.dimensions = dimensions
        self.keyword_model = keyword_model

    @contextmanager
    def _reader(self) -> Iterator[Connection]:
        with self.engine.begin() as connection:
            connection.execute(
                text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            )
            connection.execute(text("SET LOCAL search_path TO public, extensions"))
            connection.execute(text("SET LOCAL statement_timeout = '15s'"))
            yield connection

    async def _embed(self, query: str) -> list[float]:
        response = await self.client.embeddings.create(
            model=self.model, dimensions=self.dimensions, input=query
        )
        if len(response.data) != 1 or response.data[0].index != 0:
            raise ValueError(
                "OpenAI returned an unexpected number or index of embeddings"
            )
        embedding = response.data[0].embedding
        if (
            len(embedding) != self.dimensions
            or not all(map(isfinite, embedding))
            or not any(embedding)
        ):
            raise ValueError("OpenAI returned an invalid query vector")
        return embedding

    async def available_filings(self) -> dict[str, list[int]]:
        return await to_thread(self._available_filings)

    def _available_filings(self) -> dict[str, list[int]]:
        statement = (
            select(DOCUMENTS.c.ticker, FISCAL_YEAR)
            .where(
                select(CHUNKS.c.id)
                .where(CHUNKS.c.document_id == DOCUMENTS.c.id, CHUNKS.c.active)
                .exists()
            )
            .distinct()
            .order_by(DOCUMENTS.c.ticker, FISCAL_YEAR)
        )
        years: dict[str, list[int]] = {}
        with self._reader() as connection:
            for ticker, year in connection.execute(statement):
                years.setdefault(ticker, []).append(int(year))
        return years

    async def search(self, request: SearchRequest) -> list[SearchHit]:
        vector = await self._embed(request.query)
        keyword = request.lexical_query
        if keyword is None:
            keyword = await extract_keyword_query(
                self.client,
                self.keyword_model,
                request.model_dump_json(
                    include={"query", "ticker", "fiscal_year"}, exclude_none=True
                ),
            )
        return await to_thread(self._search, request, vector, keyword)

    def _search(
        self, request: SearchRequest, vector: list[float], keyword: str
    ) -> list[SearchHit]:
        filters = filing_filters(request.ticker, request.fiscal_year)
        if request.fact is not None:
            filters.append(fact_filter(request.fact))
        with self._reader() as connection:
            if not filters:
                connection.execute(text("SET LOCAL hnsw.ef_search = 100"))
            semantic = list(connection.scalars(semantic_query(vector, filters)))
            lexical = list(connection.scalars(lexical_query(keyword, filters)))
            ranking = reciprocal_rank_fusion(semantic, lexical)[: request.limit]
            if not ranking:
                return []
            passages = fetch_passages(
                connection,
                passage_query().where(
                    CHUNKS.c.id.in_([rank.chunk_id for rank in ranking])
                ),
            )
            by_id = {passage.chunk_id: passage for passage in passages}
            nearby = self._neighbors(connection, passages)

        return [
            SearchHit(
                passage=by_id[rank.chunk_id],
                neighbors=[
                    nearby[position]
                    for position in neighboring_positions(by_id[rank.chunk_id])
                    if position in nearby
                ],
                score=rank.score,
                semantic_rank=rank.semantic_rank,
                lexical_rank=rank.lexical_rank,
            )
            for rank in ranking
        ]

    async def read_chunk(self, chunk_id: UUID) -> Passage | None:
        passages = await to_thread(self._read, chunk_id, surrounding=False)
        return next(iter(passages), None)

    async def read_surrounding_chunks(self, chunk_id: UUID) -> list[Passage]:
        return await to_thread(self._read, chunk_id, surrounding=True)

    def _read(self, chunk_id: UUID, *, surrounding: bool) -> list[Passage]:
        with self._reader() as connection:
            passages = fetch_passages(
                connection, passage_query().where(CHUNKS.c.id == chunk_id)
            )
            if surrounding:
                return list(self._neighbors(connection, passages).values())
            return passages

    def _neighbors(
        self, connection: Connection, passages: list[Passage]
    ) -> dict[tuple[UUID, int], Passage]:
        positions = sorted(
            {
                position
                for passage in passages
                for position in neighboring_positions(passage)
            }
        )
        if not positions:
            return {}
        statement = passage_query().where(
            tuple_(CHUNKS.c.document_id, CHUNKS.c.chunk_index).in_(positions)
        )
        neighbors = fetch_passages(
            connection, statement.order_by(CHUNKS.c.document_id, CHUNKS.c.chunk_index)
        )
        return {
            (neighbor.document_id, neighbor.chunk_index): neighbor
            for neighbor in neighbors
        }


@asynccontextmanager
async def open_retriever() -> AsyncIterator[DocumentRetriever]:
    from app.config import settings

    url = make_url(settings.database_url).set(drivername="postgresql+psycopg")
    engine = create_engine(
        url,
        hide_parameters=True,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 10},
    )
    try:
        async with AsyncOpenAI(api_key=settings.openai_api_key, timeout=30) as client:
            yield DocumentRetriever(
                engine,
                client,
                settings.openai_embedding_model,
                settings.openai_embedding_dimensions,
                keyword_model=settings.openai_chat_model,
            )
    finally:
        await to_thread(engine.dispose)
