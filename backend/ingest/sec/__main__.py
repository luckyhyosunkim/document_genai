"""Build immutable, content-addressed SEC revisions and stage or activate them."""

import json
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

import tiktoken
from docling.datamodel.base_models import InputFormat
from docling.document_converter import DocumentConverter

from app.config import settings
from ingest.markdown import read_corpus
from ingest.sec.chunks import build_passages
from ingest.sec.extract import extract

DATA = Path(__file__).resolve().parents[3] / "data"


def build(output: Path) -> None:
    converter = DocumentConverter(allowed_formats=[InputFormat.MD])
    encoding = tiktoken.encoding_for_model(settings.openai_embedding_model)
    output.mkdir(parents=True, exist_ok=True)
    manifest = []
    with TemporaryDirectory(dir=output) as tmp:
        for filing in read_corpus(DATA / "markdown"):
            meta = filing.metadata
            document = extract(filing, DATA / "downloads")
            label = f"{meta.ticker} {meta.form} · filed {meta.filing_date}"
            markdown, chunks = build_passages(document, converter, encoding, label)
            document.update(
                metadata=meta.model_dump(mode="json"),
                chunks=chunks,
                model=settings.openai_embedding_model,
                dimensions=settings.openai_embedding_dimensions,
            )
            payload = json.dumps(document, ensure_ascii=False, sort_keys=True).encode()
            digest = sha256(payload).hexdigest()
            revision = str(UUID(digest[:32]))
            for ext, data in [("json", payload), ("md", markdown.encode())]:
                path = Path(tmp) / f"{revision}.{ext}"
                path.write_bytes(data)
                path.replace(output / path.name)
            counts = Counter(t["status"] for t in document["tables"])
            entry = {
                "accession": meta.accession_number,
                "revision": revision,
                "sha256": digest,
                "chunks": len(chunks),
                "tokens": sum(c["token_count"] for c in chunks),
                "tables": counts,
                "facts": len(document["facts"]),
            }
            manifest.append(entry)
            print(
                meta.ticker,
                meta.report_date,
                entry["chunks"],
                entry["tokens"],
                dict(counts),
                flush=True,
            )
        path = Path(tmp) / "manifest.json"
        path.write_text(json.dumps(manifest, indent=2) + "\n")
        path.replace(output / path.name)


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["build", "stage", "activate", "rollback"])
    parser.add_argument("--output", type=Path, default=DATA / "structured")
    args = parser.parse_args()
    if args.action == "build":
        build(args.output)
    else:
        from ingest.sec.storage import publish

        publish(args.output, args.action)


if __name__ == "__main__":
    main()
