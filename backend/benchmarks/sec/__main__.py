"""Print the baseline report using the local importer and saved retrieval snapshot."""

import json

from benchmarks.sec.baseline import measure
from benchmarks.sec.retrieve import ROOT


def retrieval_rows() -> list[tuple]:
    fixtures = json.loads((ROOT / "fixtures.json").read_text())
    snapshot = json.loads((ROOT / "rankings.json").read_text())
    sources = {
        row["id"]: table for table in fixtures["tables"] for row in table["rows"]
    }
    sources.update({item["id"]: item for item in fixtures["narrative"]})
    rows = []
    for key, result in snapshot["results"].items():
        source = sources[key]
        indexes = result["indexes"]
        evidence = set(result["matching_indexes_including_neighbors"])
        direct = next((r for r, i in enumerate(indexes, 1) if i in evidence), None)
        context = next(
            (
                r
                for r, i in enumerate(indexes, 1)
                if evidence.intersection((i - 1, i, i + 1))
            ),
            None,
        )
        rows.append(
            (
                key,
                source["ticker"],
                source["year"],
                source.get("type", "narrative"),
                ", ".join(map(str, indexes)),
                direct,
                context,
            )
        )
    return rows


def report() -> None:
    filings = measure()
    questions = retrieval_rows()
    local_tokens = sum(f["tokens"] for f in filings)
    stored_tokens = sum(f["stored"]["tokens"] for f in filings)
    print("# Phase 1 baseline\n")
    print(
        "See the [benchmark protocol](README.md) for scoring rules and limitations.\n"
    )
    print("## Corpus\n")
    print(
        "| Filing | Markdown tables | Local chunks | Input tokens | Stored chunks | Stored tokens |"
    )
    print("| --- | ---: | ---: | ---: | ---: | ---: |")
    for f in filings:
        stored = f["stored"]
        print(
            f"| {f['filing']} | {f['tables']} | {f['chunks']} | {f['tokens']:,} | {stored['chunks']} | {stored['tokens']:,} |"
        )
    print(
        f"| **Total** | {sum(f['tables'] for f in filings):,} | {sum(f['chunks'] for f in filings):,} | {local_tokens:,} | {sum(f['stored']['chunks'] for f in filings):,} | {stored_tokens:,} |"
    )
    print(
        f"\nEstimated local embedding cost at $0.02 per million input tokens is ${local_tokens * 0.02 / 1_000_000:.6f}.\n"
    )
    print("## Extraction and citation checks\n")
    print("| Filing | Type | Fixture | Text and amounts present | Citation outcome |")
    print("| --- | --- | --- | --- | --- |")
    for f in filings:
        for row in f["rows"]:
            print(
                f"| {f['filing']} | {row['type']} | {row['id']} | {'yes' if row['present'] else 'no'} | {row['status']} |"
            )
    print("\n## Hybrid retrieval\n")
    print(
        "| Question | Issuer | FY | Type | Ranked stored chunk indexes | First direct rank | With neighbors |"
    )
    print("| --- | --- | --- | --- | --- | ---: | ---: |")
    for row in questions:
        print(
            "| " + " | ".join(str(v) if v is not None else "miss" for v in row) + " |"
        )
    print("\n## Split summary\n")
    print(
        "| Split | Financial rows present | Exact citations | Direct top 5 | With neighbors |"
    )
    print("| --- | ---: | ---: | ---: | ---: |")
    for split, flag in [("Development", False), ("Holdout", True), ("All", None)]:
        selected = [f for f in filings if flag is None or f["holdout"] == flag]
        rows = [r for f in selected for r in f["rows"] if r["type"] != "layout"]
        names = {f["filing"] for f in selected}
        queries = [q for q in questions if f"{q[1]} {q[2]}" in names]
        present = sum(r["present"] for r in rows)
        exact = sum(r["status"] == "exact" for r in rows)
        direct = sum(q[-2] is not None for q in queries)
        context = sum(q[-1] is not None for q in queries)
        print(
            f"| {split} | {present}/{len(rows)} | {exact}/{len(rows)} | {direct}/{len(queries)} | {context}/{len(queries)} |"
        )


if __name__ == "__main__":
    report()
