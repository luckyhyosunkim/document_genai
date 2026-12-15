"""Score the two extraction paths and replay structured citations offline."""

import json
import re
from collections import Counter
from xml.etree import ElementTree

from docling.datamodel.base_models import InputFormat
from docling.document_converter import DocumentConverter
from lxml import html

from app.grounding.tables import structured_table
from benchmarks.sec.retrieve import CORPUS, ROOT
from ingest.sec.tables import Cell, normalize, physical_grid


def docling_grid(converter: DocumentConverter, source: str) -> list[list[Cell]]:
    doc = converter.convert_string(
        f"<html><body>{source}</body></html>", format=InputFormat.HTML
    ).document
    if not doc.tables:
        return []
    table = doc.tables[0].data
    rows = [[] for _ in range(table.num_rows)]
    for cell in table.table_cells:
        i = cell.start_row_offset_idx
        rows[i].append(
            Cell(
                i,
                len(rows[i]),
                cell.start_col_offset_idx,
                cell.col_span,
                cell.row_span,
                cell.text.strip(),
            )
        )
    return rows


def expected_spans(source: str) -> list[tuple]:
    root = ElementTree.fromstring(
        f'<root xmlns:ix="urn:ix" xmlns:xsi="urn:xsi">{source}</root>'
    )
    spans = []
    occupied = set()
    for i, tr in enumerate(root.findall(".//tr")):
        col = 0
        for td in tr:
            while (i, col) in occupied:
                col += 1
            width = int(td.get("colspan", "1"))
            height = int(td.get("rowspan", "1"))
            spans.append((i, col, width, height))
            occupied.update(
                (y, x) for y in range(i, i + height) for x in range(col, col + width)
            )
            col += width
    return spans


def row_ok(table: dict, expected: dict) -> bool:
    row = next((r for r in table["rows"] if r["id"] == expected["row"]), None)
    return bool(
        row
        and row["label"] == expected["label"]
        and row["group"] == expected.get("group", "")
        and [c["display"] or None for c in row["cells"]] == expected["values"]
        and [c["unit"] for c in row["cells"]] == expected["units"]
    )


def replay(doc: dict, source: dict, expected: dict) -> bool:
    table = doc["tables"][source["table"]]
    citation = structured_table(table, expected["row"])
    if not citation or not row_ok(table, expected):
        return False
    columns = []
    for chunk in doc["chunks"]:
        if chunk.get("table_index") != source["table"]:
            continue
        for line, ref in chunk["line_refs"].items():
            if ref["row"] == expected["row"]:
                assert expected["label"] in chunk["content"].splitlines()[int(line) - 1]
                columns.extend(ref["columns"])
    if sorted(columns) != list(range(len(source["columns"]))):
        return False
    for heading, gold in zip(citation.headers[1:], source["columns"], strict=True):
        if re.findall(r"\d{4}", heading) != re.findall(r"\d{4}", gold):
            return False
    if expected.get("footnote") and not any(
        expected["footnote"].replace(" ", "") == note.replace(" ", "")
        for note in citation.notes
    ):
        return False
    return citation.rows[citation.cited_row] == [
        expected["label"],
        *(v or "" for v in expected["values"]),
    ]


def main() -> None:
    fixtures = json.loads((ROOT / "fixtures.json").read_text())
    directory = CORPUS.parent / "structured"
    entries = json.loads((directory / "manifest.json").read_text())
    converter = DocumentConverter(allowed_formats=[InputFormat.HTML])
    scores = Counter()
    for entry in entries:
        doc = json.loads((directory / f"{entry['revision']}.json").read_text())
        for t in fixtures["tables"]:
            if t["accession"] != entry["accession"]:
                continue
            raw = (ROOT / "excerpts" / t["excerpt"]).read_text()
            spans = expected_spans(raw)
            before = doc["narrative"][t["table"]]
            context = " ".join(s for s in before.splitlines() if s.strip())[-500:]
            paths = {
                "html": physical_grid(html.fromstring(raw)),
                "docling": docling_grid(converter, raw),
            }
            for path, grid in paths.items():
                actual = [
                    (c.row, c.start, c.width, c.height) for row in grid for c in row
                ]
                scores[path + " spans"] += int(actual == spans)
                scores[path + " tagged cells"] += sum(
                    bool(c.facts) for row in grid for c in row
                )
                table = normalize(grid, context, {})
                for row in t["rows"]:
                    if t["type"] == "layout":
                        scores[path + " layout"] += int(table["status"] == "layout")
                    elif row_ok(table, row):
                        scores[path + " logical"] += 1
                    else:
                        print(path, "mismatch", row["id"])
            if t["type"] != "layout":
                split = (
                    "holdout"
                    if entry["accession"] in fixtures["holdout_accessions"]
                    else "development"
                )
                for row in t["rows"]:
                    if replay(doc, t, row):
                        scores[split + " citations"] += 1
                    else:
                        print("citation mismatch", row["id"])
    print(dict(scores))


if __name__ == "__main__":
    main()
