import json
from decimal import Decimal
from xml.etree import ElementTree

from benchmarks.sec.baseline import has_values
from benchmarks.sec.retrieve import CORPUS, ROOT


def test_source_coordinates_and_display_values():
    fixtures = json.loads((ROOT / "fixtures.json").read_text())
    for table in fixtures["tables"]:
        # These XHTML fragments inherit namespace declarations from the filing.
        fragment = (ROOT / "excerpts" / table["excerpt"]).read_text()
        tree = ElementTree.fromstring(
            f'<root xmlns:ix="urn:ix" xmlns:xsi="urn:xsi">{fragment}</root>'
        )
        rows = tree.findall(".//tr")
        for expected in table["rows"]:
            source = rows[expected["row"]]
            cells = ["".join(cell.itertext()).strip() for cell in source]
            assert expected["label"] in cells
            values = []
            for index in expected["source_cells"]:
                indexes = index if isinstance(index, list) else [index]
                values.append("".join(cells[i] for i in indexes) or None)
            assert values == expected["values"], expected["id"]
            assert len(values) == len(table["columns"]) == len(expected["units"])
            facts = source.findall(".//{urn:ix}nonFraction")
            if "fact_ids" in expected:
                assert [fact.attrib["id"] for fact in facts] == expected["fact_ids"]
            if "fact_values" in expected:
                amounts = []
                for fact in facts:
                    number = "".join(fact.itertext()).strip().replace(",", "")
                    if fact.get("format") == "ixt:fixed-zero":
                        number = "0"
                    amount = Decimal(fact.get("sign", "") + number)
                    amounts.append(amount.scaleb(int(fact.attrib["scale"])))
                assert amounts == list(map(Decimal, expected["fact_values"]))


def test_holdout_is_the_entire_2025_cohort():
    fixtures = json.loads((ROOT / "fixtures.json").read_text())
    filings = json.loads((CORPUS / "manifest.json").read_text())["filings"]
    held_out = set(fixtures["holdout_accessions"])
    assert held_out == {
        f["accession_number"] for f in filings if f["report_date"].startswith("2025")
    }
    assert held_out <= {table["accession"] for table in fixtures["tables"]}


def test_presence_requires_repeated_values_signs_and_percentages():
    row = {"label": "Example", "values": ["21%", "21%", "(28)"]}
    assert has_values("| Example | 21 | % | 21% | (28 | ) |", row)
    assert not has_values("| Example | 21% | (28) |", row)
    assert not has_values("| Example | 21 | 21 | (28) |", row)
    assert not has_values("| Example | 21% | 21% | 28 |", row)
