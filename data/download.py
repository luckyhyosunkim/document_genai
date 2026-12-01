from pathlib import Path

OUTPUT_DIR = Path(__file__).resolve().parent / "downloads"


def download_filings():
    return "result"


if __name__ == "__main__":
    result = download_filings()
    print(f"Downloaded {result} filling(s) to {OUTPUT_DIR}")
    print(f"Manifest: {OUTPUT_DIR / 'manifest.json'}")
