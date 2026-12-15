import json
from decimal import Decimal

from lxml import html
from tiktoken import Encoding

from benchmarks.sec.retrieve import ROOT
from ingest.sec.chunks import table_chunks
from ingest.sec.facts import extract_facts
from ingest.sec.tables import normalize, physical_grid


def test_grid_retains_spans_and_does_not_duplicate_equal_amounts():
    source = html.fromstring("""
        <table>
          <tr><td rowspan="2">Metric</td><td colspan="4">Year ended</td></tr>
          <tr><td colspan="2">2024</td><td colspan="2">2023</td></tr>
          <tr><td>Cloud</td><td>$</td><td>42</td><td colspan="2">42</td></tr>
        </table>
    """)
    grid = physical_grid(source)
    assert [c.start for c in grid[1]] == [1, 3]
    table = normalize(grid, "in millions", {})
    assert [c["display"] for c in table["rows"][0]["cells"]] == ["42", "42"]


def test_fact_scale_and_negative_sign_are_applied_once():
    root = html.fromstring("""
    <html><body>
    <xbrli:context id="c"><xbrli:identifier>000012</xbrli:identifier>
    <xbrli:instant>2024-12-31</xbrli:instant></xbrli:context>
    <xbrli:unit id="u"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>
    <ix:nonfraction id="f" name="ex:Loss" contextRef="c" unitRef="u" scale="6" sign="-">3,789</ix:nonfraction>
    <ix:nonfraction id="bad" name="ex:Unknown" contextRef="c" unitRef="u" format="unknown">3</ix:nonfraction>
    </body></html>
    """)
    facts = extract_facts(root, "12")
    assert facts["f"]["status"] == "parsed"
    assert Decimal(facts["f"]["amount"]) == -3789000000
    assert facts["bad"]["status"] == "unresolved"


def test_wide_tables_preserve_source_columns_and_each_cell_once():
    encoding = Encoding(
        "test_bytes",
        pat_str=r"(?s:.)",
        mergeable_ranks={bytes([byte]): byte for byte in range(256)},
        special_tokens={},
    )
    table = normalize(
        physical_grid(
            html.fromstring((ROOT / "excerpts" / "TSLA-2024-12.htm").read_text())
        ),
        "",
        {},
    )
    table.update(title="Revenues", section="Item 7", index=12)
    table["headers"] = [
        name + " " * 2 + "long header " * 8 for name in table["headers"]
    ]
    chunks = table_chunks(table, encoding, "TSLA")
    assert len(chunks) > 1
    seen = []
    for chunk in chunks:
        assert chunk["token_count"] <= 700
        for line, ref in chunk["line_refs"].items():
            assert f"r{ref['row']} ·" in chunk["content"].splitlines()[int(line) - 1]
            seen.extend((ref["row"], col) for col in ref["columns"])
    assert sorted(seen) == [
        (row["id"], i) for row in table["rows"] for i in range(len(table["headers"]))
    ]


def test_structured_google_row_matches_untagged_source():
    from app.grounding.tables import structured_table

    fixture = next(
        t
        for t in json.loads((ROOT / "fixtures.json").read_text())["tables"]
        if t["excerpt"] == "GOOGL-2024-48.htm"
    )
    table = normalize(
        physical_grid(
            html.fromstring((ROOT / "excerpts" / fixture["excerpt"]).read_text())
        ),
        "in millions",
        {},
    )
    table.update(title=fixture["title"], notes=[])
    result = structured_table(table, 9)
    assert result.rows[result.cited_row] == ["Google Cloud", "33,088", "43,229"]
    assert result.units[result.cited_row] == ["USD millions", "USD millions"]
    assert len(result.headers) == 3
    assert structured_table(table, 999) is None
