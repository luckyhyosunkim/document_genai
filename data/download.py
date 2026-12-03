from pathlib import Path
from urllib import request
import json
from datetime import UTC, datetime
import time
import shutil

USER_AGENT = "Document GenAI lukcyhyosunkim@gmail.com"
OUTPUT_DIR = Path(__file__).resolve().parent / "downloads"
TICKERS = ["AAPL", "MSFT", "NVDA", "TSLA", "GOOGL"]
COMPANY_CIKS = {
    "AAPL": "0000320193",
    "MSFT": "0000789019",
    "NVDA": "0001045810",
    "TSLA": "0001318605",
    "GOOGL": "0001652044",
}
FILINGS_PER_COMPANY = 5
CLEAR_OUTPUT_DIR = True


def get_json(url: str) -> dict:
    req = request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )

    with request.urlopen(req, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def get_bytes(url: str) -> bytes:
    req = request.Request(
        url,
        headers={
            "Accept": "text/html,application/xhtml+xml,application/xml",
            "User-Agent": USER_AGENT,
        },
    )

    with request.urlopen(req, timeout=60) as response:
        return response.read()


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
    if CLEAR_OUTPUT_DIR and OUTPUT_DIR.exists():
        shutil.rmtree(OUTPUT_DIR)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    manifest = {
        "downloaded_count": 0,
        "filings": [],
    }

    current_year = datetime.now(UTC).year
    years = range(current_year - FILINGS_PER_COMPANY, current_year)
    target_years = {str(year) for year in years}

    for ticker in TICKERS:
        print(f"Downloading {ticker} filings...")
        cik = COMPANY_CIKS[ticker]
        submission = get_json(
            f"https://data.sec.gov/submissions/CIK{cik}.json")

        filings = extract_10k_filings(submission, target_years)

        for filing in filings[:FILINGS_PER_COMPANY]:
            accession_path = filing["accession_number"].replace("-", "")
            source_url = (
                "https://www.sec.gov/Archives/edgar/data/"
                f"{int(cik)}/{accession_path}/{filing['primary_document']}"
            )
            year_dir = OUTPUT_DIR / filing["year"]
            year_dir.mkdir(parents=True, exist_ok=True)
            local_path = year_dir / (
                f"{ticker.lower()}_{filing['form'].lower()}_"
                f"{filing['filing_date']}_{filing['accession_number']}"
                f"{Path(filing['primary_document']).suffix or '.html'}"
            )
            local_path.write_bytes(get_bytes(source_url))

            manifest["filings"].append({
                "ticker": ticker,
                "cik": cik,
                "form": filing["form"],
                "filing_date": filing["filing_date"],
                "report_date": filing["report_date"],
                "accession_number": filing["accession_number"],
                "primary_document": filing["primary_document"],
                "source_url": source_url,
                "local_path": str(local_path.relative_to(OUTPUT_DIR)),
            })

            manifest["downloaded_count"] += 1
            time.sleep(0.2)

    manifest_path = OUTPUT_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(
        manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    result = download_filings()
    print(
        f"Downloaded {result['downloaded_count']} filing(s) to {OUTPUT_DIR}")
    print(f"Manifest: {OUTPUT_DIR / 'manifest.json'}")
