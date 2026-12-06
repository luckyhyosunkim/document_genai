from dataclasses import dataclass
from datetime import date
from pathlib import Path

from pydantic import BaseModel, PositiveInt, field_validator

from app.config import NonBlank


class FilingMetadata(BaseModel):
    accession_number: NonBlank
    ticker: NonBlank
    cik: NonBlank
    form: NonBlank
    filing_date: date
    report_date: date | None
    primary_document: NonBlank
    source_url: NonBlank
    local_path: NonBlank

    @field_validator("report_date", mode="before")
    @classmethod
    def parse_report_date(cls, value: object) -> object:
        return None if value == "" else value


class Manifest(BaseModel):
    downloaded_count: PositiveInt
    filings: list[FilingMetadata]


@dataclass(frozen=True)
class Filing:
    metadata: FilingMetadata
    markdown: str


def read_corpus(root: Path) -> list[Filing]:
    root = root.resolve()
    manifest = Manifest.model_validate_json((root / "manifest.json").read_bytes())
    if len(manifest.filings) != manifest.downloaded_count:
        raise ValueError("The manifest filing count does not match its entries")

    filenames = set()
    accessions = set()
    filings = []
    for metadata in manifest.filings:
        path = (root / metadata.local_path).resolve()
        if not path.is_relative_to(root) or path.suffix != ".md":
            raise ValueError(f"Invalid Markdown path: {metadata.local_path}")
        if path in filenames or metadata.accession_number in accessions:
            raise ValueError(f"Duplicate filing in manifest: {metadata.local_path}")
        markdown = path.read_bytes().decode("utf-8")
        if not markdown.strip() or "\0" in markdown:
            raise ValueError(f"Empty or invalid Markdown: {metadata.local_path}")
        filenames.add(path)
        accessions.add(metadata.accession_number)
        filings.append(Filing(metadata, markdown))

    unlisted = {path.resolve() for path in root.rglob("*.md") if path.is_file()}
    if unlisted - filenames:
        names = ", ".join(str(path) for path in sorted(unlisted - filenames))
        raise ValueError(f"Markdown files missing from manifest: {names}")
    return filings
