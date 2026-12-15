"""Measure the current Markdown importer and the existing citation lookup."""

import json
from collections import defaultdict
from hashlib import sha256

import tiktoken
from docling.datamodel.base_models import InputFormat
from docling.document_converter import DocumentConverter

from app.grounding.tables import citation_table, table_for_quote
from benchmarks.sec.retrieve import CORPUS, ROOT, cells
from ingest.chunking import filing_passages, parse_markdown
from ingest.markdown import read_corpus


def has_values(line: str, row: dict) -> bool:
    # Presence is weaker than alignment. A split sign or percent still has to survive.
    parts = [v for v in cells(line) if v and v != "$"]
    if not parts or parts[0] != row["label"]:
        return False
    values = []
    for part in parts[1:]:
        if part in ("%", ")") and values:
            values[-1] += part
        else:
            values.append(part)
    remaining = iter(values)
    return all(v.replace("—", "-") in remaining for v in row["values"] if v is not None)


def citation_result(
    markdown: str, content: str, number: int, table: dict, row: dict
) -> str:
    quote = content.splitlines()[number - 1].strip()
    if not 8 <= len(quote) <= 2000:
        return "quote length"
    result = citation_table(content, number)
    if result is None:
        result = table_for_quote(markdown, quote) or table_for_quote(content, quote)
    if result is None:
        return "no table"
    if result.cited_row is None:
        return "no highlight"
    label, *values = result.rows[result.cited_row]
    if label != row["label"]:
        return "wrong label"
    if values != [v or "" for v in row["values"]]:
        return "wrong values/width"
    headers = [
        f"{column} ({unit})"
        for column, unit in zip(table["columns"], row["units"], strict=True)
    ]
    if result.headers[1:] != headers:
        return "headers/units"
    if "group" in row or "footnote" in row or "column_footnote" in table:
        return "missing context"
    return "exact"


def measure_rows(markdown: str, contents: list[str], tables: list[dict]) -> list[dict]:
    lines = markdown.splitlines()
    positions = defaultdict(list)
    for index, content in enumerate(contents):
        for number, line in enumerate(content.splitlines(), 1):
            if line.startswith("|"):
                positions[cells(line)].append((index, number))

    results = []
    for table in tables:
        for row in table["rows"]:
            line = lines[row["line"] - 1]
            if table["type"] == "layout":
                present = row["label"] in line
                status = "layout as table" if line.startswith("|") else "prose"
            else:
                present = has_values(line, row)
                matches = positions[cells(line)]
                if len(matches) > 1 and "anchor" in row:
                    anchored = [
                        match
                        for match in matches
                        if row["anchor"] in contents[match[0]]
                    ]
                    if len(anchored) == 1:
                        matches = anchored
                if not matches:
                    status = "row missing"
                elif len(matches) > 1:
                    status = "ambiguous row"
                else:
                    index, number = matches[0]
                    status = citation_result(
                        markdown, contents[index], number, table, row
                    )
            results.append(
                {
                    "id": row["id"],
                    "type": table["type"],
                    "present": present,
                    "status": status,
                }
            )
    return results


def measure() -> list[dict]:
    fixtures = json.loads((ROOT / "fixtures.json").read_text())
    snapshot = json.loads((ROOT / "rankings.json").read_text())
    questions = (ROOT / "questions.json").read_bytes()
    if sha256(questions).hexdigest() != snapshot["questions_sha256"]:
        raise ValueError("Questions changed. Recapture rankings.")
    for item in fixtures["tables"] + fixtures["narrative"]:
        data = (ROOT / "excerpts" / item["excerpt"]).read_bytes()
        if sha256(data).hexdigest() != item["sha256"]:
            raise ValueError(f"Changed excerpt: {item['excerpt']}")
    if snapshot["model"] != "text-embedding-3-small":
        raise ValueError("The Phase 1 cost estimate requires text-embedding-3-small")
    encoding = tiktoken.encoding_for_model(snapshot["model"])
    converter = DocumentConverter(allowed_formats=[InputFormat.MD])
    results = []
    for filing in read_corpus(CORPUS):
        meta = filing.metadata
        accession = meta.accession_number
        tables = [t for t in fixtures["tables"] if t["accession"] == accession]
        md = filing.markdown
        doc = parse_markdown(converter, md, meta.local_path)
        chunks = filing_passages(doc, md, encoding)
        contents = [p.content for p in chunks]
        results.append(
            {
                "filing": f"{meta.ticker} {meta.report_date.year}",
                "holdout": accession in fixtures["holdout_accessions"],
                "tables": len(doc.tables),
                "chunks": len(chunks),
                "tokens": sum(p.token_count for p in chunks),
                "rows": measure_rows(md, contents, tables),
                "stored": snapshot["stored"][accession],
            }
        )
    if set(snapshot["results"]) != {q["target"] for q in json.loads(questions)}:
        raise ValueError("Missing retrieval results")
    if sum(len(r["rows"]) for r in results) != sum(
        len(t["rows"]) for t in fixtures["tables"]
    ):
        raise ValueError("Missing fixture rows")
    return results
