from pathlib import Path
from typing import Annotated

from pydantic import Field, PositiveInt, StringConstraints, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

NonBlank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[1] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    supabase_url: NonBlank
    supabase_anon_key: NonBlank = Field(repr=False)
    supabase_service_role_key: NonBlank = Field(repr=False)
    database_url: NonBlank = Field(repr=False)
    openai_api_key: NonBlank = Field(repr=False)
    openai_chat_model: NonBlank = "gpt-5.4-mini"
    openai_embedding_model: NonBlank
    openai_embedding_dimensions: PositiveInt
    allowed_origins: Annotated[list[NonBlank], NoDecode, Field(min_length=1)]

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def parse_allowed_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            return value.split(",")
        return value


settings = Settings()
