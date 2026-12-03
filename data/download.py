from pathlib import Path
from urllib import request
import json
from datetime import UTC, datetime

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
FILINGS_PER_COMPANY = 5


def get_json(url: str) -> dict:
    req = request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )

    with request.urlopen(req, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def extract_10k_filings(submission, target_years):
    recent = submission["filings"]["recent"]
    filings = []
    for form, accession, document, filing_date, report_date in zip(
        recent["form"],
        recent["accessionNumber"],
        recent["primaryDocument"],
        recent["filingDate"],
        recent["reportDate"],
        strict=True,
    ):
        year = (report_date or filing_date)[:4]
        if form == "10-K" and year in target_years:
            filings.append({
                "year": year,
                "form": form,
                "accession_number": accession,
                "primary_document": document,
                "filing_date": filing_date,
                "report_date": report_date,
            })
    return filings


def download_filings():
    for ticker in TICKERS:
        print(f"Downloading {ticker} filings...")
        cik = COMPANY_CIKS[ticker]
        submission = get_json(
            f"https://data.sec.gov/submissions/CIK{cik}.json")

    current_year = datetime.now(UTC).year
    years = range(current_year - FILINGS_PER_COMPANY, current_year)
    target_years = {str(year) for year in years}

    result = extract_10k_filings(submission, target_years)
    print(result)

    manifest = {
        "downloaded_count": 0,
    }
    return manifest


if __name__ == "__main__":
    result = download_filings()
    print(
        f"Downloaded {result['downloaded_count']} filing(s) to {OUTPUT_DIR}")
    print(f"Manifest: {OUTPUT_DIR / 'manifest.json'}")
