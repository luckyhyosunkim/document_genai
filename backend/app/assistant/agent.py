import asyncio
import json
from pathlib import Path
from urllib.parse import urldefrag

from pydantic_ai import Agent, ModelRetry, RunContext
from pydantic_ai.capabilities import Hooks
from pydantic_ai.models import Model, ModelRequestContext
from pydantic_ai.models.openai import OpenAIResponsesModel, OpenAIResponsesModelSettings
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.usage import UsageLimits
from sqlalchemy.exc import SQLAlchemyError

from app.assistant.outputs import GroundedAnswer
from app.assistant.retrieval_tools import DocumentAgentDeps, retrieval_tools
from app.chat.progress import ReportProgress, RetrievalError, ignore_progress
from app.chat.schemas import (
    CitationData,
    CitationPart,
    MessagePart,
    TextPart,
    UIMessage,
)
from app.config import settings
from app.grounding.tables import citation_table
from app.grounding.validator import GroundingError, render_claim, resolve_citations
from app.retrieval.retriever import open_retriever

INSTRUCTIONS = Path(__file__).with_name("instructions.md").read_text(encoding="utf-8")
TURN_TIMEOUT_SECONDS = 90
REFUSALS = {
    "insufficient_evidence": "I don’t have enough evidence in the available SEC filings to answer that question.",
    "out_of_scope": "I can help research the available SEC filings. I can’t provide stock picks, personalized trading advice, or external-source research.",
}


def build_agent(model: Model) -> Agent[DocumentAgentDeps, GroundedAnswer]:
    hooks = Hooks()

    @hooks.on.before_model_request
    async def report_preparation(
        ctx: RunContext[DocumentAgentDeps], request: ModelRequestContext
    ) -> ModelRequestContext:
        ctx.deps.report("preparing")
        return request

    agent = Agent(
        model,
        deps_type=DocumentAgentDeps,
        output_type=GroundedAnswer,
        instructions=INSTRUCTIONS,
        toolsets=[retrieval_tools],
        retries={"tools": 1, "output": 2},
        capabilities=[hooks],
    )

    @agent.output_validator
    async def validate(
        ctx: RunContext[DocumentAgentDeps], answer: GroundedAnswer
    ) -> GroundedAnswer:
        if answer.claims:
            ctx.deps.report("checking")
        try:
            resolve_citations(answer, ctx.deps.evidence)
        except GroundingError as exc:
            raise ModelRetry(str(exc)) from exc
        return answer

    return agent


def render_answer(answer: GroundedAnswer, deps: DocumentAgentDeps) -> list[MessagePart]:
    if answer.status != "answered":
        return [TextPart(type="text", text=REFUSALS[answer.status])]

    text = []
    citations: dict[tuple[str, int, tuple[int, ...]], CitationPart] = {}
    for claim, sources in zip(
        answer.claims, resolve_citations(answer, deps.evidence), strict=True
    ):
        references = []
        for evidence_quote, (passage, quote) in zip(
            claim.citations, sources, strict=True
        ):
            ref = (passage.line_refs or {}).get(str(evidence_quote.line))
            columns = (evidence_quote.columns or ref.columns) if ref else []
            key = (str(passage.chunk_id), evidence_quote.line, tuple(columns))
            if key not in citations:
                number = len(citations) + 1
                source = passage.source_url
                anchor = (passage.source_table or {}).get("anchor")
                if anchor:
                    source = f"{urldefrag(source).url}#{anchor}"
                citations[key] = CitationPart(
                    id=f"citation-{number}",
                    data=CitationData(
                        number=number,
                        chunk_id=passage.chunk_id,
                        document_id=passage.document_id,
                        accession_number=passage.accession_number,
                        ticker=passage.ticker,
                        form=passage.form,
                        filing_date=passage.filing_date,
                        report_date=passage.report_date,
                        fiscal_year=passage.fiscal_year,
                        source_url=source,
                        section=passage.section,
                        pages=passage.pages,
                        quote=quote,
                        revision_id=passage.revision_id,
                        table_id=passage.table_id,
                        row_id=ref.row if ref else None,
                        columns=columns,
                        table=None
                        if ref
                        else citation_table(passage.content, evidence_quote.line),
                    ),
                )
            references.append(f"[{citations[key].data.number}]")
        text.append(
            f"{render_claim(claim, deps.evidence)}\n{' '.join(dict.fromkeys(references))}"
        )
    return [TextPart(type="text", text="\n".join(text)), *citations.values()]


async def run_answer(
    agent: Agent[DocumentAgentDeps, GroundedAnswer],
    deps: DocumentAgentDeps,
    question: str,
    history: list[UIMessage],
    *,
    coverage: dict[str, list[int]] | None = None,
) -> list[MessagePart]:
    prompt = json.dumps(
        {
            "conversation_context": [
                {"role": message.role, "text": message.content} for message in history
            ],
            "question": question,
            "available_filing_years_by_ticker": coverage,
        },
        ensure_ascii=False,
    )
    async with asyncio.timeout(TURN_TIMEOUT_SECONDS):
        result = await agent.run(
            prompt,
            deps=deps,
            usage_limits=UsageLimits(request_limit=8, tool_calls_limit=10),
        )
    return render_answer(result.output, deps)


async def answer_question(
    question: str, history: list[UIMessage], report: ReportProgress = ignore_progress
) -> list[MessagePart]:
    async with open_retriever() as retriever:
        model = OpenAIResponsesModel(
            settings.openai_chat_model,
            provider=OpenAIProvider(openai_client=retriever.client),
            settings=OpenAIResponsesModelSettings(openai_store=False),
        )
        try:
            coverage = await retriever.available_filings()
        except SQLAlchemyError as exc:
            raise RetrievalError("Filing inventory unavailable") from exc
        return await run_answer(
            build_agent(model),
            DocumentAgentDeps(retriever, report=report),
            question,
            history,
            coverage=coverage,
        )
