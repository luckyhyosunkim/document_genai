from pathlib import Path
from urllib import request
import json

USER_AGENT = "Document GenAI lukcyhyosunkim@gmail.com"
OUTPUT_DIR = Path(__file__).resolve().parent / "downloads"
TICKERS = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL"]
COMPANY_CIKS = {
    "AAPL": "0000320193",
    "MSFT": "0000789019",
    "NVDA": "0001045810",
    "AMZN": "0001018724",
    "GOOGL": "0001652044",
}


def get_json(url: str) -> dict:
    req = request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )

    with request.urlopen(req, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def download_filings():
    for ticker in TICKERS:
        print(f"Downloading {ticker} filings...")
        cik = COMPANY_CIKS[ticker]
        submission = get_json(
            f"https://data.sec.gov/submissions/CIK{cik}.json")

    manifest = {
        "downloaded_count": 0,
    }
    return manifest


if __name__ == "__main__":
    result = download_filings()
    print(
        f"Downloaded {result['downloaded_count']} filing(s) to {OUTPUT_DIR}")
    print(f"Manifest: {OUTPUT_DIR / 'manifest.json'}")
