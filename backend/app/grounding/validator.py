import re
from collections.abc import Mapping
from uuid import UUID

from app.assistant.outputs import EvidenceQuote, GroundedAnswer
from app.retrieval.retriever import Passage


class GroundingError(ValueError):
    pass


def source_quote(citation: EvidenceQuote, content: str) -> str | None:
    lines = content.splitlines()
    if citation.line > len(lines):
        return None
    quote = lines[citation.line - 1].strip()
    return quote if 8 <= len(quote) <= 2000 else None


def resolve_citations(
    answer: GroundedAnswer, evidence: Mapping[UUID, Passage]
) -> list[list[tuple[Passage, str]]]:
    resolved = []
    for index, claim in enumerate(answer.claims, start=1):
        if "\x00" in claim.text or re.search(r"\[\d+\]", claim.text):
            raise GroundingError(
                f"Claim {index} must use plain text without citation markers."
            )
        citations = []
        for citation in claim.citations:
            passage = evidence.get(citation.chunk_id)
            if passage is None:
                raise GroundingError(
                    f"Claim {index} cites a chunk unavailable in this turn."
                )
            quote = source_quote(citation, passage.content)
            if quote is None:
                raise GroundingError(
                    f"Claim {index} must cite a valid source line that contains the evidence."
                )
            citations.append((passage, quote))
        resolved.append(citations)
    return resolved
