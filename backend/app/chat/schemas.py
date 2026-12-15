from datetime import date, datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from pydantic.alias_generators import to_camel

MessageId = Annotated[str, StringConstraints(min_length=1, max_length=128)]


class ThreadCreate(BaseModel):
    title: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None
    ) = None


class ThreadUpdate(BaseModel):
    title: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
    ]


class ThreadSummary(BaseModel):
    id: UUID
    title: str | None
    created_at: datetime = Field(serialization_alias="createdAt")
    updated_at: datetime = Field(serialization_alias="updatedAt")


class TextPart(BaseModel):
    type: Literal["text"]
    text: str


class CitationTable(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel, validate_by_name=True, serialize_by_alias=True
    )

    headers: list[str] = Field(min_length=2)
    rows: list[list[str]] = Field(min_length=1)
    cited_row: int | None = Field(default=None, serialization_alias="citedRow")
    title: str | None = None
    groups: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    units: list[list[str]] = Field(default_factory=list)
    statuses: list[list[str]] = Field(default_factory=list)


class CitationData(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel, validate_by_name=True, serialize_by_alias=True
    )

    number: int = Field(ge=1)
    chunk_id: UUID
    document_id: UUID
    accession_number: str
    ticker: str
    form: str
    filing_date: date
    report_date: date | None
    fiscal_year: int
    source_url: str
    section: str | None
    pages: list[int]
    quote: str
    table: CitationTable | None = None
    revision_id: UUID | None = None
    table_id: UUID | None = None
    row_id: int | None = None
    columns: list[int] = Field(default_factory=list)


class CitationPart(BaseModel):
    type: Literal["data-citation"] = "data-citation"
    id: str
    data: CitationData


MessagePart = Annotated[TextPart | CitationPart, Field(discriminator="type")]


class UIMessage(BaseModel):
    id: MessageId
    role: Literal["user", "assistant"]
    parts: list[MessagePart] = Field(min_length=1)

    @property
    def content(self) -> str:
        return "".join(part.text for part in self.parts if isinstance(part, TextPart))

    @model_validator(mode="after")
    def validate_text(self) -> Self:
        if not self.id.strip() or "\x00" in self.id or "\x00" in self.content:
            raise ValueError("Message ID and text must be valid for storage")
        if self.role == "user" and any(
            isinstance(part, CitationPart) for part in self.parts
        ):
            raise ValueError("User messages can only contain text")
        return self


class MessageHistory(BaseModel):
    messages: list[UIMessage]


class CitationContext(BaseModel):
    table: CitationTable | None


class StreamRequest(BaseModel):
    thread_id: UUID = Field(alias="threadId")
    messages: list[UIMessage] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def validate_latest_message(self) -> Self:
        if any(
            len(message.parts) > 100 or len(message.content) > 8000
            for message in self.messages
        ):
            raise ValueError(
                "Messages are limited to 100 parts and 8000 text characters each"
            )
        latest = self.messages[-1]
        if latest.role != "user" or not latest.content.strip():
            raise ValueError("The final message must contain user text")
        return self
