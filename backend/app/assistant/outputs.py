from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


class EvidenceQuote(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_id: UUID
    line: int = Field(ge=1)
    columns: list[Annotated[int, Field(ge=0)]] = Field(default_factory=list)


class CitedClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)
    ]
    citations: list[EvidenceQuote] = Field(min_length=1, max_length=4)
    calculation: Literal["difference", "growth_percent"] | None = Field(
        default=None,
        description=(
            "Leave null when quoting a reported change. Only set this for a new "
            "calculation with verified table columns from passages with line_refs."
        ),
    )


class GroundedAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["answered", "insufficient_evidence", "out_of_scope"]
    claims: list[CitedClaim] = Field(max_length=10)

    @model_validator(mode="after")
    def validate_status(self) -> Self:
        if bool(self.claims) != (self.status == "answered"):
            raise ValueError(
                "Answered responses require cited claims. Other responses require an empty claims list."
            )
        return self
