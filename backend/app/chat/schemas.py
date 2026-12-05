from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, model_validator

MessageId = Annotated[str, StringConstraints(min_length=1, max_length=128)]


class ThreadCreate(BaseModel):
    title: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None
    ) = None


class ThreadSummary(BaseModel):
    id: UUID
    title: str | None
    created_at: datetime = Field(serialization_alias="createdAt")
    updated_at: datetime = Field(serialization_alias="updatedAt")


class TextPart(BaseModel):
    type: Literal["text"]
    text: str


class UIMessage(BaseModel):
    id: MessageId
    role: Literal["user", "assistant"]
    parts: list[TextPart] = Field(min_length=1)

    @property
    def content(self) -> str:
        return "".join(part.text for part in self.parts)

    @model_validator(mode="after")
    def validate_text(self) -> Self:
        if not self.id.strip() or "\x00" in self.id or "\x00" in self.content:
            raise ValueError("Message ID and text must be valid for storage")
        return self


class MessageHistory(BaseModel):
    messages: list[UIMessage]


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
