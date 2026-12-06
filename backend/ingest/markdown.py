import re
from bisect import bisect_left
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from pydantic import BaseModel, PositiveInt, field_validator
from tiktoken import Encoding

from app.config import NonBlank

SECTION_HEADING = re.compile(
    r"^[ \t]*(#{1,6}[ \t]+[^\n]+|part[ \t]+[ivx]+|item[ \t]+\d{1,2}[a-z]?\.[^\n]{0,180})[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)
CHUNK_TOKENS = 700
OVERLAP_TOKENS = 80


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


@dataclass(frozen=True)
class Passage:
    content: str
    token_count: int
    start: int
    end: int
    section: str | None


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


def filing_passages(markdown: str, encoding: Encoding) -> Iterator[Passage]:
    start = 0
    section = None
    for heading in SECTION_HEADING.finditer(markdown):
        yield from section_passages(
            markdown[start : heading.start()], encoding, start, section
        )
        start = heading.start()
        section = heading[1].lstrip("#").strip()
    yield from section_passages(markdown[start:], encoding, start, section)


def section_passages(
    markdown: str, encoding: Encoding, offset: int, section: str | None
) -> Iterator[Passage]:
    tokens = encoding.encode_ordinary(markdown)
    _, offsets = encoding.decode_with_offsets(tokens)
    offsets.append(len(markdown))
    first = 0
    while first < len(tokens):
        stop = min(first + CHUNK_TOKENS, len(tokens))
        if stop < len(tokens):
            # Prefer a line break near the end of the window to keep table rows intact.
            min_stop = first + CHUNK_TOKENS * 3 // 4
            line_break = markdown.rfind("\n", offsets[min_stop], offsets[stop])
            if line_break >= 0:
                stop = bisect_left(offsets, line_break + 1, lo=first, hi=stop)

        start, end = offsets[first], offsets[stop]
        content = markdown[start:end]
        if content.strip():
            yield Passage(
                content,
                len(encoding.encode_ordinary(content)),
                offset + start,
                offset + end,
                section,
            )
        if stop == len(tokens):
            break
        first = stop - OVERLAP_TOKENS
