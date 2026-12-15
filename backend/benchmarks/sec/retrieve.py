"""Capture read-only top-five results for the frozen questions."""

import asyncio
import json
from hashlib import sha256
from pathlib import Path

from sqlalchemy import func, select

from app.retrieval.queries import CHUNKS, DOCUMENTS
from app.retrieval.retriever import SearchRequest, open_retriever
from ingest.markdown import read_corpus

ROOT = Path(__file__).parent
CORPUS = ROOT.parents[2] / "data" / "markdown"


def cells(line: str) -> tuple[str, ...]:
    return tuple(value.strip() for value in line.strip().strip("|").split("|"))


def evidence_lines(case: dict, markdown: str) -> set[tuple[str, ...]]:
    if "text" in case:
        return set()
    lines = markdown.splitlines()
    numbers = [case["line"], *case.get("also_at", [])]
    return {cells(lines[n - 1]) for n in numbers}


def contains_evidence(content: str, case: dict, targets: set[tuple[str, ...]]) -> bool:
    if "text" in case:
        return case["text"] in " ".join(content.split())
    return any(cells(line) in targets for line in content.splitlines() if "|" in line)


async def capture() -> dict:
    fixtures = json.loads((ROOT / "fixtures.json").read_text())
    targets = {
        row["id"]: (table, row) for table in fixtures["tables"] for row in table["rows"]
    }
    targets.update({item["id"]: (item, item) for item in fixtures["narrative"]})
    markdown = {f.metadata.accession_number: f.markdown for f in read_corpus(CORPUS)}
    questions = (ROOT / "questions.json").read_bytes()
    results = {}
    async with open_retriever() as retriever:
        statement = (
            select(
                DOCUMENTS.c.accession_number,
                func.count(),
                func.sum(CHUNKS.c.token_count),
            )
            .join_from(DOCUMENTS, CHUNKS)
            .group_by(DOCUMENTS.c.accession_number)
            .order_by(DOCUMENTS.c.accession_number)
        )
        with retriever._reader() as connection:
            stored = {
                accession: {"chunks": count, "tokens": tokens}
                for accession, count, tokens in connection.execute(statement)
            }
        for question in json.loads(questions):
            key = question["target"]
            source, case = targets[key]
            request = SearchRequest(
                query=question["query"],
                lexical_query=question["lexical_query"],
                ticker=source["ticker"],
                fiscal_year=source["year"],
                limit=5,
            )
            hits = await retriever.search(request)
            evidence = evidence_lines(case, markdown[source["accession"]])
            matches = set()
            for hit in hits:
                for p in (hit.passage, *hit.neighbors):
                    if p.accession_number != source["accession"]:
                        raise ValueError(f"Unexpected filing returned for {key}")
                    if contains_evidence(p.content, case, evidence):
                        matches.add(p.chunk_index)
            results[key] = {
                "indexes": [hit.passage.chunk_index for hit in hits],
                "matching_indexes_including_neighbors": sorted(matches),
                "sha256": sha256(
                    json.dumps([hit.passage.content for hit in hits]).encode()
                ).hexdigest(),
            }
            print(key, results[key]["indexes"], sorted(matches), flush=True)
        return {
            "model": retriever.model,
            "dimensions": retriever.dimensions,
            "questions_sha256": sha256(questions).hexdigest(),
            "stored": stored,
            "results": results,
        }


if __name__ == "__main__":
    snapshot = asyncio.run(capture())
    (ROOT / "rankings.json").write_text(json.dumps(snapshot, indent=2) + "\n")
