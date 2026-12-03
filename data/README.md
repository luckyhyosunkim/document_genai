# Data

Local data artifacts for development live here.

- `downloads/` holds raw source files fetched from SEC EDGAR, grouped by year.
- Downloaded payloads are gitignored because the corpus can get large.
- Once the downloader is complete, fetch a sample corpus from the repo root with `uv run data/download.py`.

## TODOs

Start with the existing `download.py`. Each pass adds a small piece of behavior. Type the substeps in order and run the check before moving on. Temporary prints and variables are there to show you what Python sees. Remove them as you go.

1. **Make the stub return a result you can use**
   1. [x] Run `uv run data/download.py` from the repo root. Find the call in the `__main__` block and trace it to the stub that returns outputs of print method.
   2. [x] Inside `download_filings()`, create a dictionary named `manifest` with `downloaded_count` set to zero. Return it in place of the string.
   3. [x] Change the first print to read `result["downloaded_count"]`. Run again and look for zero. Add the manifest path print back when the file is actually written.

2. **See what the SEC sends for one company**
   1. [x] Before the return, temporarily set `ticker = "AAPL"`. Look up `COMPANY_CIKS[ticker]` and interpolate the padded CIK into `https://data.sec.gov/submissions/CIK{cik}.json`. Print the URL to check the substitution.
   2. [x] Add the `urllib.request` and `json` imports when you need them. Build a request with your app name and contact email in `USER_AGENT` and `application/json` in the Accept header.
   3. [x] Open the request in a `with` block with a 30-second timeout. Read the bytes, decode them as UTF-8, and parse the text with `json.loads()`. The `with` block closes the response.
   4. [x] Extract the request and parsing lines into `get_json(url)`.
   5. [x] Check the result [JSON output](https://data.sec.gov/submissions/CIK0000320193.json) online.

3. **Turn one response into filing records**
   1. [x] Import `UTC` and `datetime` and get the current UTC year. Print the values of `range(current_year - FILINGS_PER_COMPANY, current_year)`, then turn them into a set of strings. The upper bound excludes the current year, and strings match the year slices from the dates.
   2. [x] Create `extract_10k_filings(submission, target_years)`. Start with the columns under `filings.recent` and an empty list named `filings`.
   3. [x] Use `zip(..., strict=True)` to walk the form, accession number, primary document, filing date, and report date columns together. Print one row to see how values at the same index describe the same filing. `strict=True` catches unequal column lengths.
   4. [x] Inside the loop, take the first four characters of `report_date or filing_date`. If the form is `10-K` and the year is in the set, append a dictionary with the year and the five row values.
   5. [x] Return the list after the loop. Call the helper from `download_filings()` and print the selected years and forms for Apple. Remove the temporary row print.

4. **Save one document end to end**
   1. [x] Loop over `filings[:1]` so this pass tries at most one download. Strip the hyphens from the accession number and use `int(cik)` to drop the CIK's leading zeros for the archive URL.
   2. [x] Build and print `https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession_path}/{primary_document}`. The primary document is the filename from the filing record.
   3. [x] Write `get_bytes(url)` using the request pattern you already tried. Use the HTML/XML Accept header and a 60-second timeout. Return the raw bytes so the file is saved as received.
   4. [x] Create `OUTPUT_DIR / filing["year"]` with `mkdir(parents=True, exist_ok=True)`. Build the filename from the lowercase ticker and form, filing date, and original accession number. Use the document suffix or fall back to `.html`.
   5. [x] Save the bytes with `local_path.write_bytes()`. Run the script and open the saved document. Keep cleanup disabled while developing.

5. **Make the manifest describe what was saved**
   1. [x] Immediately after writing the file, append a record to `manifest["filings"]`. Include the ticker, CIK, form, both dates, accession number, primary document, source URL, and local path.
   2. [x] Store the local path as `str(local_path.relative_to(OUTPUT_DIR))` so it can be resolved from the downloads directory. Increment `downloaded_count` after saving the file.
   3. [x] Add the source, UTC generation timestamp, and form to the manifest. After the loop, serialize it with `json.dumps(..., indent=2)` and write it to `manifest.json` with UTF-8 encoding and a trailing newline.
   4. [x] Restore the manifest path print and run again. Check that the printed count equals the number of entries and that each relative path points to a file.

6. **Expand from one filing to the full corpus**
   1. [x] Replace the temporary Apple assignment with a loop over `TICKERS`. Move the lookup, fetch, selection, and download into that loop. Keep the manifest setup before the loop and its write and return after the loop.
   2. [x] Match the supplied target by replacing `TSLA` with `AMZN` in the current ticker list. Each ticker needs an entry in `COMPANY_CIKS` for the lookup to work.
   3. [ ] For each ticker, start `submissions` with the main response.
      - additional: Fetch each filename under `filings.files` from the SEC submissions endpoint and add the response to the list.
   4. [x] Update the extractor to read the columns from the top level for historical responses.
      - additional: Start a fresh `filings` list for each company, extend it with each response's matches, and stop scanning once the list reaches the limit. The supplied code fetches the historical responses before scanning them.
   5. [x] Replace `[:1]` with `[:FILINGS_PER_COMPANY]` and add `time.sleep(0.2)` after each document download. The pause spaces document downloads. The earlier metadata requests run separately from that pause.
   6. [x] First try two tickers. Check that each saves at most five documents and that the manifest combines both companies. Restore the full ticker list for the final run.

7. **Add the optional clean start**
   1. [x] Add `CLEAR_OUTPUT_DIR` and import `shutil`. At the start of `download_filings()`, use `shutil.rmtree(OUTPUT_DIR)` only if the flag is enabled and the directory exists. This deletes everything in `downloads/`.
   2. [x] Create `OUTPUT_DIR` after that check. Creating it before fetching ensures the manifest has a destination even if no filings match.
   3. [x] Run the full script with your contact email and choose the cleanup setting before the run. Verify the count, year directories, and manifest paths.
