from argparse import ArgumentParser
from pathlib import Path

import tiktoken
from docling.datamodel.base_models import InputFormat
from docling.document_converter import DocumentConverter
from openai import OpenAI
from sqlalchemy import create_engine, make_url

from app.config import settings
from ingest.chunking import filing_passages, hierarchical_chunk_count, parse_markdown
from ingest.markdown import read_corpus
from ingest.storage import CHUNKS, ingest_filings, prepare_filing

CORPUS_DIR = Path(__file__).resolve().parents[2] / "data" / "markdown"
SMALL_EMBEDDING_PRICE_PER_MILLION = 0.02


def main() -> None:
    parser = ArgumentParser(
        description="Preview or import Docling Markdown filings into Supabase."
    )
    parser.add_argument("corpus", type=Path, nargs="?", default=CORPUS_DIR)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run", action="store_true", help="Preview locally only (default)."
    )
    mode.add_argument(
        "--smoke-test", action="store_true", help="Embed and verify one selected chunk."
    )
    mode.add_argument(
        "--write",
        action="store_true",
        help="Embed and insert all missing chunks in the selection.",
    )
    parser.add_argument("--accession", help="Select a filing by accession number.")
    parser.add_argument(
        "--chunk-index",
        type=int,
        help="Preview or smoke-test one zero-based chunk index.",
    )
    parser.add_argument(
        "--search-term",
        help="Text that must match the smoke-test chunk in Postgres full-text search.",
    )
    args = parser.parse_args()
    if args.chunk_index is not None and (
        not args.accession or args.chunk_index < 0 or args.write
    ):
        parser.error(
            "--chunk-index requires --accession and preview or smoke-test mode"
        )
    if args.smoke_test and (
        args.chunk_index is None or not args.search_term or not args.search_term.strip()
    ):
        parser.error(
            "--smoke-test requires --accession, --chunk-index, and --search-term"
        )
    if args.search_term is not None and not args.smoke_test:
        parser.error("--search-term is only used with --smoke-test")

    model = settings.openai_embedding_model
    dimensions = settings.openai_embedding_dimensions
    if dimensions != CHUNKS.c.embedding.type.dim:
        parser.error("OpenAI embedding dimensions must match document_chunks.embedding")
    filings = read_corpus(args.corpus)
    if args.accession:
        filings = [
            filing
            for filing in filings
            if filing.metadata.accession_number == args.accession
        ]
        if not filings:
            parser.error(f"No filing in the manifest has accession {args.accession}")

    encoding = tiktoken.encoding_for_model(model)
    converter = DocumentConverter(allowed_formats=[InputFormat.MD])
    prepared = []
    chunk_total = token_total = 0
    for filing in filings:
        accession = filing.metadata.accession_number
        doc = parse_markdown(converter, filing.markdown, filing.metadata.local_path)
        passages = filing_passages(doc, filing.markdown, encoding)
        if args.chunk_index is not None and args.chunk_index >= len(passages):
            parser.error(
                f"{accession} has {len(passages)} chunks; index {args.chunk_index} is out of range"
            )
        selected = (
            passages if args.chunk_index is None else [passages[args.chunk_index]]
        )
        tokens = sum(passage.token_count for passage in selected)
        chunk_total += len(selected)
        token_total += tokens
        print(
            f"{accession}: {len(passages)} hybrid chunks, {tokens:,} selected embedding tokens",
            flush=True,
        )
        if args.write or args.smoke_test:
            prepared.append(prepare_filing(filing, passages, model))
        elif args.accession:
            print(
                f"Hierarchical preview: {hierarchical_chunk_count(doc)} chunks, {len(doc.tables)} parsed tables"
            )
            if args.chunk_index is None:
                for index, passage in enumerate(passages):
                    first_line = next(
                        (
                            line
                            for line in passage.content.splitlines()
                            if any(c.isalnum() for c in line)
                        ),
                        "",
                    )
                    print(
                        f"  {index:>4} · {passage.token_count:>3} tokens · {first_line[:140]}"
                    )
            else:
                passage = selected[0]
                print(
                    f"Chunk {args.chunk_index} embedding input ({passage.token_count} tokens)\n\n{passage.embedding_text}\n"
                )

    print(
        f"{len(filings)} filings · {chunk_total:,} selected chunks · {token_total:,} embedding tokens"
    )
    if model == "text-embedding-3-small":
        estimated_cost = token_total * SMALL_EMBEDDING_PRICE_PER_MILLION / 1_000_000
        print(
            f"Estimated maximum at $0.02 per million input tokens: ${estimated_cost:.6f}"
        )
    if not (args.smoke_test or args.write):
        return

    url = make_url(settings.database_url).set(drivername="postgresql+psycopg")
    engine = create_engine(url, hide_parameters=True)
    try:
        with OpenAI(
            api_key=settings.openai_api_key,
            timeout=60,
            max_retries=0 if args.smoke_test else 2,
        ) as client:
            ingest_filings(
                engine,
                client,
                model,
                dimensions,
                prepared,
                args.chunk_index,
                args.search_term,
            )
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
