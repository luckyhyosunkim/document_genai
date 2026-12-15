import re
from collections.abc import Mapping
from decimal import ROUND_HALF_UP, Decimal, localcontext
from uuid import UUID

from app.assistant.outputs import CitedClaim, EvidenceQuote, GroundedAnswer
from app.retrieval.retriever import Passage


class GroundingError(ValueError):
    pass


def source_quote(citation: EvidenceQuote, content: str) -> str | None:
    lines = content.splitlines()
    if citation.line > len(lines):
        return None
    quote = lines[citation.line - 1].strip()
    return quote if 8 <= len(quote) <= 2000 else None


def render_claim(claim: CitedClaim, evidence: Mapping[UUID, Passage]) -> str:
    if not claim.calculation:
        return claim.text
    if claim.text.count("{result}") != 1:
        raise GroundingError(
            "Include one {result} placeholder for the calculated value."
        )
    inputs = []
    for citation in claim.citations:
        passage = evidence[citation.chunk_id]
        ref = (passage.line_refs or {}).get(str(citation.line))
        if not ref or not passage.source_table or not citation.columns:
            raise GroundingError("Select two verified table cells for the comparison.")
        row = next(r for r in passage.source_table["rows"] if r["id"] == ref.row)
        for index in citation.columns:
            cell = row["cells"][index]
            if cell["status"] not in {"direct", "corroborated"} or not cell["unit"]:
                raise GroundingError("Calculations require linked financial facts.")
            fact = (passage.linked_facts or {}).get(cell["facts"][0])
            if (
                fact is None
                or fact["status"] != "parsed"
                or Decimal(fact["amount"]) != Decimal(cell["amount"])
            ):
                raise GroundingError("The cell has no matching verified amount.")
            inputs.append((fact, cell["unit"]))
    if len(inputs) != 2:
        raise GroundingError("Select exactly two verified financial facts.")
    (first, first_unit), (second, second_unit) = inputs
    if any(first[k] != second[k] for k in ("entity", "concept", "dimensions", "unit")):
        raise GroundingError("Compare the same company, metric, dimensions and units.")
    if first["period_end"] >= second["period_end"] or bool(
        first["period_start"]
    ) != bool(second["period_start"]):
        raise GroundingError("Select comparable periods, earlier first.")
    with localcontext() as ctx:
        ctx.prec = 70
        old, new = Decimal(first["amount"]), Decimal(second["amount"])
        value = new - old
        if claim.calculation == "growth_percent":
            if old <= 0:
                raise GroundingError(
                    "Percentage growth requires a positive starting amount."
                )
            value = (value * 100 / old).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            result = f"{value:,.2f}%"
        else:
            unit = first["unit"]
            if unit == "pure" and first_unit == second_unit == "%":
                result = f"{value * 100:,.2f} percentage points"
            else:
                result = f"{value:,f} {unit}"
    return claim.text.replace("{result}", result)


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
            ref = (passage.line_refs or {}).get(str(citation.line))
            if passage.table_id and ref is None:
                raise GroundingError("Cite a numbered table data row.")
            if ref and not set(citation.columns) <= set(ref.columns):
                raise GroundingError("Cited columns must belong to the retrieved row.")
            if quote is None:
                raise GroundingError(
                    f"Claim {index} must cite a valid source line that contains the evidence."
                )
            citations.append((passage, quote))
        render_claim(claim, evidence)
        resolved.append(citations)
    return resolved
