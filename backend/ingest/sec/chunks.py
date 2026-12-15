"""Render Markdown and searchable, line-addressable passages from the same rows."""

from docling.document_converter import DocumentConverter
from tiktoken import Encoding

from ingest.chunking import CHUNK_TOKENS, OUTLINE, filing_passages, parse_markdown


def pipe(values: list[str]) -> str:
    return "| " + " | ".join(v.replace("|", "&#124;") for v in values) + " |"


def row_text(row: dict, columns: list[int], searchable: bool) -> str:
    label = " / ".join(filter(None, [row["group"], row["label"]]))
    values = []
    for index in columns:
        cell = row["cells"][index]
        value = cell["display"]
        if value and cell["unit"] and cell["unit"] != "%":
            value += " " + cell["unit"]
        values.append(value)
    if searchable:
        label = f"r{row['id']} · {label}"
    return pipe([label, *values])


def fallback(table: dict) -> str:
    lines = []
    for row in table["physical"]:
        labels = [c["text"] for c in row if c["text"] and not c["hidden"]]
        if labels:
            lines.append(" · ".join(labels))
    return "\n\n".join(lines)


def markdown(table: dict) -> str:
    if not table["rows"]:
        return fallback(table)
    cols = list(range(len(table["headers"])))
    lines = [pipe(["Category", *table["headers"]]), pipe(["---"] * (len(cols) + 1))]
    lines.extend(row_text(row, cols, False) for row in table["rows"])
    return "\n".join(lines)


def table_chunks(table: dict, encoding: Encoding, filing_label: str) -> list[dict]:
    prefix = "\n".join(filter(None, [filing_label, table["section"], table["title"]]))
    chunks = []

    def pack(cols: list[int]) -> None:
        header = pipe(["Category", *(table["headers"][i] for i in cols)])
        base = [prefix, header, pipe(["---"] * (len(cols) + 1))]
        rendered = [row_text(row, cols, True) for row in table["rows"]]
        if any(
            len(encoding.encode_ordinary("\n".join([*base, text]))) > CHUNK_TOKENS
            or len(text) > 2000
            for text in rendered
        ):
            if len(cols) == 1:
                raise OverflowError
            mid = len(cols) // 2
            pack(cols[:mid])
            pack(cols[mid:])
            return
        lines = base.copy()
        refs = {}

        def emit() -> None:
            content = "\n".join(lines)
            chunks.append(
                {
                    "content": content,
                    "token_count": len(encoding.encode_ordinary(content)),
                    "section": table["section"],
                    "table_index": table["index"],
                    "line_refs": refs.copy(),
                    "kind": "table",
                }
            )

        for row, text in zip(table["rows"], rendered, strict=True):
            if len(encoding.encode_ordinary("\n".join([*lines, text]))) > CHUNK_TOKENS:
                emit()
                lines = base.copy()
                refs.clear()
            lines.append(text)
            refs[str(len("\n".join(lines).splitlines()))] = {
                "row": row["id"],
                "columns": cols,
            }
        if refs:
            emit()

    try:
        pack(list(range(len(table["headers"]))))
    except OverflowError:
        table["status"] = "oversized"
        return []
    return chunks


def build_passages(
    document: dict, converter: DocumentConverter, encoding: Encoding, label: str
) -> tuple[str, list[dict]]:
    chunks = []
    blocks = []
    section = ""

    def narrative(text: str, position: int, kind: str) -> None:
        text = text.replace("<!-- image -->", "").strip()
        if not text:
            return
        # Standalone headings and layout fragments have no Docling body to chunk.
        short = "\n".join(filter(None, [section, text]))
        count = len(encoding.encode_ordinary(short))
        if count <= CHUNK_TOKENS and (
            kind != "text" or "\n" not in text or OUTLINE.fullmatch(text)
        ):
            chunks.append(
                {
                    "content": text,
                    "embedding_text": short,
                    "token_count": count,
                    "section": section,
                    "kind": kind,
                    "block": position,
                }
            )
            return
        parsed = parse_markdown(converter, text, document["accession"])
        for p in filing_passages(parsed, text, encoding):
            chunks.append(
                {
                    "content": p.content,
                    "embedding_text": p.embedding_text,
                    "token_count": p.token_count,
                    "section": p.headings[-1] if p.headings else section,
                    "kind": kind,
                    "block": position,
                    "start_char": p.start_char,
                    "end_char": p.end_char,
                }
            )

    for i, before in enumerate(document["narrative"]):
        blocks.append(before)
        narrative(before, i, "text")
        if i == len(document["tables"]):
            break
        table = document["tables"][i]
        section = table["section"]
        rendered = markdown(table)
        blocks.append(rendered)
        parts = table_chunks(table, encoding, label) if table["rows"] else []
        if parts:
            chunks.extend(parts)
        else:
            narrative(fallback(table), i, table["status"])
    if not chunks or any(not 0 < c["token_count"] <= CHUNK_TOKENS for c in chunks):
        raise ValueError(f"Invalid passage plan for {document['accession']}")
    return "\n\n".join(filter(None, blocks)) + "\n", chunks
