"""SEC grid reconstruction. All coordinates refer to the unfiltered HTML."""

import re
from dataclasses import asdict, dataclass
from decimal import Decimal

from lxml.html import HtmlElement

from ingest.sec.facts import number

YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
UNITS = re.compile(
    r"^\(?\s*(?:dollars )?in (?:millions|thousands|billions)\b", re.IGNORECASE
)
SCALE = {"millions": 6, "thousands": 3, "billions": 9}
DASHES = {"—", "–", "-"}
MARKS = {"$", "€", "£", "(", ")", "%"}
HIDDEN = re.compile(
    r"display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse)", re.IGNORECASE
)


@dataclass
class Cell:
    row: int
    index: int
    start: int
    width: int
    height: int
    text: str
    hidden: bool = False
    style: str = ""
    facts: tuple[str, ...] = ()

    @property
    def end(self) -> int:
        return self.start + self.width


def physical_grid(table: HtmlElement) -> list[list[Cell]]:
    rows = []
    occupied = {}
    for i, tr in enumerate(table.xpath("./tr|./thead/tr|./tbody/tr|./tfoot/tr")):
        row = []
        start = 0
        for j, td in enumerate(tr.xpath("./td|./th")):
            while occupied.get(start, 0) > i:
                start += 1
            width = max(1, int(td.get("colspan", "1")))
            height = max(1, int(td.get("rowspan", "1")))
            if width > 1000 or height > 65534:
                raise ValueError("Invalid table span")
            for col in range(start, start + width):
                occupied[col] = i + height
            style = td.get("style", "")
            hidden = bool(HIDDEN.search(style + ";" + tr.get("style", "")))
            content = td.text_content()
            if td.find(".//br") is not None:
                content = " ".join(td.itertext())
            row.append(
                Cell(
                    i,
                    j,
                    start,
                    width,
                    height,
                    " ".join(content.split()),
                    hidden,
                    style,
                    tuple(
                        n.get("id") for n in td.iter("ix:nonfraction") if n.get("id")
                    ),
                )
            )
            start += width
        rows.append(row)
    return rows


def header_index(rows: list[list[Cell]]) -> int | None:
    for i, row in enumerate(rows[:9]):
        fields = [c for c in row if c.start > 0 and c.text]
        if not fields:
            continue
        labels = [c.text for c in fields]
        recognized = all(
            v in MARKS
            or YEAR.search(v)
            or re.search(
                r"change|per share|purchased|price|acquisitions|other", v, re.IGNORECASE
            )
            for v in labels
        )
        if recognized and any(
            YEAR.search(v) or "purchased" in v.lower() for v in labels
        ):
            if i + 1 < len(rows) and any(
                c.start and YEAR.fullmatch(c.text) for c in rows[i + 1]
            ):
                continue
            return i
        if any(c.facts or number(c.text) is not None for c in fields):
            break
    return None


def column_names(rows: list[list[Cell]], header: int, fields: list[Cell]) -> list[str]:
    names = []
    for i, field in enumerate(fields):
        parents = [
            c.text
            for row in rows[:header]
            for c in row
            if c.start <= field.start < c.end and c.text and not UNITS.match(c.text)
        ]
        label = field.text
        if re.fullmatch("change|percentage\\s*change", label, re.IGNORECASE):
            years = [c.text for c in fields if YEAR.fullmatch(c.text)]
            before = [c.text for c in fields[:i] if YEAR.fullmatch(c.text)]
            if len(years) >= 2:
                offset = min(max(len(before) - 1, 0), len(years) - 2)
                label = f"FY{years[offset]} vs FY{years[offset + 1]} change"
        elif YEAR.fullmatch(label) and not parents:
            label = f"FY{label}"
        elif label.lower() in ("acquisitions", "other"):
            following = next(
                (YEAR.search(c.text) for c in fields[i + 1 :] if YEAR.search(c.text)),
                None,
            )
            if following:
                label = f"FY{following[0]} {label.lower()}"
        names.append(" · ".join(dict.fromkeys([*parents, label])))
    return names


def display(parts: list[Cell]) -> tuple[str, bool]:
    fragments = [p.text for p in parts if p.text and p.text != "$"]
    if len(fragments) == 1:
        return fragments[0], True
    if sum(s not in MARKS for s in fragments) > 1:
        return " ".join(fragments), False
    return "".join(fragments), True


def unit_label(label: str, group: str, display_text: str, context: str) -> str:
    if display_text.endswith("%") or label.endswith("%"):
        return "%"
    if re.search(r"per share|price\s*paid", label, re.IGNORECASE):
        return "USD/share"
    if re.search(r"number\s*of shares", label, re.IGNORECASE):
        return "thousand shares" if "thousands" in context.lower() else "shares"
    if re.search("weighted average shares|shares used", group, re.IGNORECASE):
        return "million shares" if "millions" in context.lower() else "shares"
    if "per share" in group.lower():
        return "USD/share"
    scale = re.search(r"\bin (millions|billions|thousands)\b", context, re.IGNORECASE)
    return "USD " + scale[1].lower() if scale else ""


def logical_cell(
    parts: list[Cell], header: str, group: str, context: str, facts: dict
) -> dict:
    value, ok = display(parts)
    unit = unit_label(header, group, value, context)
    amount = number(value.removesuffix("%"))
    if amount is not None:
        power = -2 if unit == "%" else SCALE.get(unit.split(" ")[-1], 0)
        if unit == "thousand shares":
            power = 3
        if unit == "million shares":
            power = 6
        amount = amount.scaleb(power)
    ids = [key for c in parts for key in c.facts]
    status = "display" if ok else "ambiguous"
    if ids:
        fact = facts.get(ids[0])
        if len(ids) != 1 or not fact or fact["status"] != "parsed" or not ok:
            status = "unresolved"
        else:
            base = fact["unit"]
            power = int(fact["scale"])
            expected = "pure" if unit == "%" else unit.split(" ")[0]
            if "shares" in unit:
                expected = "shares"
            if expected == "USD/share":
                expected = "USD/shares"
            if not unit and base == "USD":
                unit = {
                    0: "USD",
                    3: "USD thousands",
                    6: "USD millions",
                    9: "USD billions",
                }.get(power, "")
                if amount is not None:
                    amount = amount.scaleb(power)
            end = fact["period_end"]
            years = YEAR.findall(header)
            period_ok = not years or end[:4] in years
            unit_ok = not expected or expected == base
            tagged = Decimal(fact["amount"])
            if value in DASHES and tagged == 0:
                amount = Decimal(0)
            if (
                amount is None
                or abs(amount) != abs(tagged)
                or not unit_ok
                or not period_ok
            ):
                status = "conflict"
            elif amount != tagged:
                status = "presentation-sign"
            else:
                status = "direct"
    return {
        "display": value,
        "unit": unit,
        "amount": str(amount) if amount is not None else None,
        "source": [c.index for c in parts],
        "facts": ids,
        "status": status,
    }


def normalize(grid: list[list[Cell]], context: str, facts: dict) -> dict:
    rows = [[c for c in row if c.text and not c.hidden] for row in grid]
    header = header_index(rows)
    raw = [[asdict(c) for c in row] for row in grid]
    table = {"physical": raw, "headers": [], "rows": [], "status": "unsupported"}
    if header is None:
        if len(grid) == 1 and not any(c.facts for c in grid[0]):
            table["status"] = "layout"
        return table
    context = (
        " ".join(
            c.text for row in rows[: header + 1] for c in row if UNITS.match(c.text)
        )
        + " "
        + context
    )
    fields = [c for c in rows[header] if c.start > 0]
    names = column_names(rows, header, fields)
    table.update(headers=names, header_row=header, status="normalized")
    group = ""
    parent = ""
    for i, row in enumerate(rows):
        if i <= header or not row:
            continue
        labels = [c.text for c in row if c.start < fields[0].start]
        label = " ".join(labels)
        data = [c for c in row if c.start >= fields[0].start]
        for c in row:
            if UNITS.match(c.text):
                context = c.text + " " + context
        if not data or all(UNITS.match(c.text) for c in data):
            if label and not UNITS.match(label):
                clean = label.rstrip(":")
                if re.match(
                    r"cash flows from |^assets$|^liabilities$", clean, re.IGNORECASE
                ):
                    parent = clean
                    group = clean
                else:
                    group = " / ".join(filter(None, [parent, clean]))
            continue
        if parent and (
            label.lower().startswith("net cash")
            or label.lower() == "total " + parent.lower()
        ):
            group = parent
        values = []
        for j, field in enumerate(fields):
            end = fields[j + 1].start if j + 1 < len(fields) else float("inf")
            parts = [c for c in data if field.start <= c.start < end]
            cell = logical_cell(parts, names[j], group, context, facts)
            if any(c.end > end for c in parts):
                cell["status"] = "ambiguous"
            if cell["status"] in (
                "unresolved",
                "ambiguous",
                "conflict",
                "presentation-sign",
            ):
                table["status"] = "review"
            values.append(cell)
        if not label:
            table["status"] = "review"
        table["rows"].append({"id": i, "label": label, "group": group, "cells": values})
    if not table["rows"]:
        table["status"] = "unsupported"
    return table
