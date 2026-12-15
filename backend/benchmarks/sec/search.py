"""Run the frozen questions against an activated structured test corpus."""

import asyncio
import json

from app.retrieval.retriever import Passage, SearchRequest, open_retriever
from benchmarks.sec.retrieve import CORPUS, ROOT
from ingest.markdown import read_corpus


def matches(passage: Passage, expected: dict, alternate_offsets: list[int]) -> bool:
    if "text" in expected:
        return expected["text"] in " ".join(passage.content.split())
    if not passage.source_table:
        return False
    table = passage.source_table
    equivalent = any(
        table["markdown_start"] <= offset < table["markdown_end"]
        for offset in alternate_offsets
    )
    for ref in (passage.line_refs or {}).values():
        row = next(r for r in passage.source_table["rows"] if r["id"] == ref.row)
        if row["label"] != expected["label"] or (
            not equivalent and row["group"] != expected.get("group", "")
        ):
            continue
        values = [row["cells"][col]["display"] or None for col in ref.columns]
        if values == expected["values"] or (
            equivalent and values[-len(expected["values"]) :] == expected["values"]
        ):
            return True
    return False


async def compare() -> None:
    fixtures = json.loads((ROOT / "fixtures.json").read_text())
    targets = {r["id"]: (t, r) for t in fixtures["tables"] for r in t["rows"]}
    targets.update({n["id"]: (n, n) for n in fixtures["narrative"]})
    corpus = {
        f.metadata.accession_number: f.markdown.splitlines(keepends=True)
        for f in read_corpus(CORPUS)
    }
    async with open_retriever() as retriever:
        for q in json.loads((ROOT / "questions.json").read_text()):
            key = q["target"]
            t, r = targets[key]
            offsets = [
                sum(map(len, corpus[t["accession"]][: n - 1]))
                for n in r.get("also_at", [])
            ]
            hits = await retriever.search(
                SearchRequest(
                    query=q["query"],
                    lexical_query=q["lexical_query"],
                    ticker=t["ticker"],
                    fiscal_year=t["year"],
                    limit=5,
                )
            )
            direct = []
            context = []
            for i, hit in enumerate(hits, 1):
                if matches(hit.passage, r, offsets):
                    direct.append(i)
                if any(matches(p, r, offsets) for p in (hit.passage, *hit.neighbors)):
                    context.append(i)
            print(
                key, [h.passage.chunk_index for h in hits], direct, context, flush=True
            )


if __name__ == "__main__":
    asyncio.run(compare())
