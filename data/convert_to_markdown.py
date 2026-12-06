"""Convert the local SEC filing corpus using the backend's Docling environment."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from docling.datamodel.base_models import ConversionStatus, InputFormat
from docling.document_converter import DocumentConverter

DATA_DIR = Path(__file__).resolve().parent
HTML_SUFFIXES = {".htm", ".html", ".xhtml"}


def markdown_manifest(source_dir: Path, output_paths: dict[str, str]) -> dict:
    manifest = json.loads((source_dir / "manifest.json").read_text(encoding="utf-8"))
    filings = manifest["filings"]
    unlisted_paths = output_paths.copy()

    for filing in filings:
        source_path = Path(filing["local_path"]).as_posix()
        if source_path not in unlisted_paths:
            raise ValueError(
                f"Missing or duplicate HTML path in manifest: {source_path}"
            )
        filing["local_path"] = unlisted_paths.pop(source_path)

    filings.extend({"local_path": path} for path in unlisted_paths.values())
    manifest["downloaded_count"] = len(filings)
    return manifest


def convert_filings(source_dir: Path, output_dir: Path) -> None:
    html_paths = sorted(
        path.relative_to(source_dir).as_posix()
        for path in source_dir.rglob("*")
        if path.is_file() and path.suffix.lower() in HTML_SUFFIXES
    )
    if not html_paths:
        raise ValueError(f"No HTML files found under {source_dir}")

    output_paths = {
        path: Path(path).with_suffix(".md").as_posix() for path in html_paths
    }
    if len(set(output_paths.values())) != len(output_paths):
        raise ValueError("Multiple HTML files map to the same Markdown path")
    manifest = markdown_manifest(source_dir, output_paths)

    # Docling detects SEC HTML filings as inline XBRL and renders their HTML body.
    converter = DocumentConverter(
        allowed_formats=[InputFormat.HTML, InputFormat.XML_XBRL]
    )
    # Stage the batch so a conversion failure leaves the previous export intact.
    with TemporaryDirectory(dir=output_dir.parent) as temporary_dir:
        staging_dir = Path(temporary_dir)
        for index, (source_path, markdown_path) in enumerate(
            output_paths.items(), start=1
        ):
            result = converter.convert(source_dir / source_path)
            if result.status != ConversionStatus.SUCCESS:
                raise RuntimeError(
                    f"Conversion failed for {source_path}: {result.errors}"
                )
            markdown = result.document.export_to_markdown().rstrip()
            if not markdown:
                raise ValueError(f"Empty Markdown for {source_path}")

            staged_path = staging_dir / markdown_path
            staged_path.parent.mkdir(parents=True, exist_ok=True)
            staged_path.write_text(markdown + "\n", encoding="utf-8")
            print(f"[{index}/{len(html_paths)}] {markdown_path}", flush=True)

        manifest_path = staging_dir / "manifest.json"
        manifest_path.write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
        for markdown_path in output_paths.values():
            destination = output_dir / markdown_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            (staging_dir / markdown_path).replace(destination)
        manifest_path.replace(output_dir / manifest_path.name)

    print(f"Exported {len(html_paths)} filings to {output_dir}")


if __name__ == "__main__":
    convert_filings(DATA_DIR / "downloads", DATA_DIR / "markdown")
