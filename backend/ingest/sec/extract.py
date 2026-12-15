"""Align the Docling narrative export with the original SEC tables."""

import re
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

from lxml import html

from ingest.chunking import OUTLINE
from ingest.markdown import Filing
from ingest.sec.facts import extract_facts
from ingest.sec.tables import YEAR, normalize, physical_grid

BLOCK = re.compile(r"(?m)(?:^\|[^\n]*\| *\n)+")
WORD = re.compile(r"[\w,.-]+")
VERSION = "sec-html-v1"


def corroborate(tables: list[dict], facts: dict) -> None:
    # Only comparable annual revenue tables with the same row and segment qualify.
    candidates = defaultdict(dict)
    pending = []
    for table in tables:
        if not re.search(r"\brevenues?\b", table["title"], re.IGNORECASE):
            continue
        for row in table["rows"]:
            if row["group"] and "revenue" not in row["group"].lower():
                continue
            segment = re.sub("[^a-z0-9]", "", row["label"].lower())
            if not segment:
                continue
            for header, cell in zip(table["headers"], row["cells"], strict=True):
                years = YEAR.findall(header)
                if len(years) != 1 or "year ended december 31" not in header.lower():
                    continue
                key = (segment, years[0], cell["unit"], cell["amount"])
                if cell["status"] == "display" and cell["amount"]:
                    pending.append((key, cell))
                if cell["status"] != "direct":
                    continue
                fact = facts[cell["facts"][0]]
                if (
                    fact["period_start"] != years[0] + "-01-01"
                    or fact["period_end"] != years[0] + "-12-31"
                    or "revenue" not in fact["concept"].lower()
                    or fact["unit"] != "USD"
                ):
                    continue
                members = [
                    v.split(":")[-1].lower() for v in fact["dimensions"].values()
                ]
                if members != [segment + "member"]:
                    continue
                identity = (
                    fact["concept"],
                    tuple(sorted(fact["dimensions"].items())),
                    fact["decimals"],
                )
                candidates[key][identity] = fact["source_id"]
    for key, cell in pending:
        choices = candidates.get(key, {})
        if len(choices) == 1:
            cell.update(status="corroborated", facts=list(choices.values()))


def extract(filing: Filing, downloads: Path) -> dict:
    meta = filing.metadata
    path = downloads / Path(meta.local_path).with_suffix(
        Path(meta.primary_document).suffix
    )
    data = path.read_bytes()
    root = html.fromstring(
        data, parser=html.HTMLParser(encoding="utf-8", no_network=True)
    )
    facts = extract_facts(root, meta.cik)
    nodes = root.xpath("//table")
    md = filing.markdown.replace("\r\n", "\n") + "\n"
    matches = list(BLOCK.finditer(md))
    if len(nodes) != len(matches):
        raise ValueError(
            f"{meta.accession_number}: HTML and Markdown table counts differ. Regenerate the export."
        )
    narrative = []
    tables = []
    section = ""
    start = 0
    for i, (node, match) in enumerate(zip(nodes, matches, strict=True)):
        before = md[start : match.start()].strip()
        narrative.append(before)
        for heading in OUTLINE.finditer(before):
            section = heading["heading"]
        nearby = [s.strip() for s in before.splitlines() if s.strip()][-3:]
        context = " ".join(nearby)[-500:]
        title = next(
            (s for s in reversed(nearby) if len(s) <= 220 and not s.startswith("(")),
            section,
        )
        grid = physical_grid(node)
        source_words = set(
            WORD.findall(" ".join(c.text for row in grid for c in row).casefold())
        )
        exported_words = set(WORD.findall(match[0].casefold()))
        if len(source_words & exported_words) * 2 < len(source_words):
            raise ValueError(
                f"{meta.accession_number}: HTML and Markdown disagree at table {i}"
            )
        table = normalize(grid, context, facts)
        after = md[match.end() : match.end() + 2500].strip().splitlines()
        notes = []
        for line in after:
            if not line.strip():
                continue
            if not re.match(r"^\(\d+\)|^\*", line):
                break
            notes.append(line.strip())
        anchor = node.get("id")
        if not anchor:
            ids = node.xpath("preceding::*[@id and (self::div or self::a)][1]/@id")
            anchor = ids[0] if ids else None
        table.update(
            index=i,
            section=section,
            title=title,
            anchor=anchor,
            notes=notes,
            markdown_start=match.start(),
            markdown_end=match.end(),
        )
        tables.append(table)
        start = match.end()
    narrative.append(md[start:].strip())
    corroborate(tables, facts)
    return {
        "version": VERSION,
        "accession": meta.accession_number,
        "source_sha256": sha256(data).hexdigest(),
        "markdown_sha256": sha256(filing.markdown.encode()).hexdigest(),
        "tables": tables,
        "facts": facts,
        "narrative": narrative,
    }
