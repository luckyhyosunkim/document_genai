import re
from dataclasses import dataclass
from pathlib import Path

from docling.datamodel.base_models import ConversionStatus, InputFormat
from docling.document_converter import DocumentConverter
from docling_core.transforms.chunker.doc_chunk import DocChunk
from docling_core.transforms.chunker.hierarchical_chunker import (
    ChunkingDocSerializer,
    ChunkingSerializerProvider,
    HierarchicalChunker,
)
from docling_core.transforms.chunker.hybrid_chunker import HybridChunker
from docling_core.transforms.chunker.tokenizer.openai import OpenAITokenizer
from docling_core.transforms.serializer.markdown import (
    MarkdownParams,
    MarkdownTableSerializer,
)
from docling_core.types.doc import DoclingDocument, TableItem, TextItem
from tiktoken import Encoding

CHUNK_TOKENS = 700
CHUNKING_VERSION = "docling-markdown-v1"
OUTLINE = re.compile(
    r"^(?P<heading>PART[ \t]+[IVX]+\.?|ITEM[ \t]+\d{1,2}[A-Z]?\.[^\n]{1,175})[ \t]*$",
    re.MULTILINE | re.IGNORECASE,
)
PERIOD_LABEL = re.compile(
    r"(?:(?:fiscal\s+)?(?:years?|quarters?|months?) ended|change|"
    r"(?:[A-Za-z]+\.?\s+\d{1,2},\s+)?(?:19|20)\d{2})",
    re.IGNORECASE,
)
TABLE_INTRO = re.compile(r"\b(?:following table|table below)\b", re.IGNORECASE)


class FilingSerializerProvider(ChunkingSerializerProvider):
    def get_serializer(self, doc: DoclingDocument) -> ChunkingDocSerializer:
        return ChunkingDocSerializer(
            doc=doc,
            table_serializer=MarkdownTableSerializer(),
            params=MarkdownParams(compact_tables=True, image_placeholder=""),
        )


@dataclass(frozen=True)
class Passage:
    content: str
    embedding_text: str
    token_count: int
    headings: tuple[str, ...]
    pages: tuple[int, ...]
    start_char: int | None
    end_char: int | None


def parse_markdown(
    converter: DocumentConverter, markdown: str, name: str
) -> DoclingDocument:
    # SEC exports often present Part and Item headings as standalone plain text.
    normalized = OUTLINE.sub(
        lambda match: (
            ("# " if match[0].upper().startswith("PART") else "## ")
            + match["heading"].rstrip()
        ),
        markdown.replace("\r\n", "\n"),
    )
    result = converter.convert_string(
        normalized, format=InputFormat.MD, name=Path(name).stem
    )
    if result.status != ConversionStatus.SUCCESS:
        raise ValueError(f"Docling could not parse {name}: {result.errors}")

    doc = result.document
    previous = None
    for item, _ in doc.iterate_items():
        if isinstance(item, TableItem):
            mark_period_headers(item)
            if (
                isinstance(previous, TextItem)
                and previous.text.rstrip().endswith(":")
                and TABLE_INTRO.search(previous.text)
            ):
                item.captions.append(previous.get_ref())
        previous = item
    return doc


def mark_period_headers(table: TableItem) -> None:
    # A blank GFM header often precedes the real period labels in Docling's SEC export.
    grid = table.data.grid
    if not grid or any(cell.text.strip() for cell in grid[0]):
        return
    for row in grid[1:]:
        labels = [cell.text.strip() for cell in row if cell.text.strip()]
        if not labels or not all(PERIOD_LABEL.fullmatch(label) for label in labels):
            break
        for cell in row:
            cell.column_header = True


def filing_passages(
    doc: DoclingDocument,
    markdown: str,
    encoding: Encoding,
    max_tokens: int = CHUNK_TOKENS,
) -> list[Passage]:
    chunker = HybridChunker(
        tokenizer=OpenAITokenizer(tokenizer=encoding, max_tokens=max_tokens),
        serializer_provider=FilingSerializerProvider(),
        repeat_table_header=True,
    )
    passages = []
    for chunk in chunker.chunk(dl_doc=doc):
        assert isinstance(chunk, DocChunk)
        content = chunk.text.strip()
        if not content:
            continue
        embedding_text = chunker.contextualize(chunk).strip()
        token_count = len(encoding.encode_ordinary(embedding_text))
        if not 0 < token_count <= max_tokens:
            raise ValueError(
                f"{doc.name}: chunk {len(passages)} has {token_count} tokens (limit {max_tokens})"
            )

        start = markdown.find(content)
        if start < 0 or markdown.find(content, start + 1) >= 0:
            start = None
        passages.append(
            Passage(
                content=content,
                embedding_text=embedding_text,
                token_count=token_count,
                headings=tuple(chunk.meta.headings or ()),
                pages=tuple(
                    sorted(
                        {
                            prov.page_no
                            for item in chunk.meta.doc_items
                            for prov in item.prov
                        }
                    )
                ),
                start_char=start,
                end_char=start + len(content) if start is not None else None,
            )
        )
    if not passages:
        raise ValueError(f"Docling produced no searchable chunks for {doc.name}")
    return passages


def hierarchical_chunk_count(doc: DoclingDocument) -> int:
    return sum(
        1
        for _ in HierarchicalChunker(
            serializer_provider=FilingSerializerProvider()
        ).chunk(dl_doc=doc)
    )
