"""Read numeric iXBRL occurrences from the primary SEC filing."""

import re
from datetime import date
from decimal import Decimal, InvalidOperation

from lxml.html import HtmlElement

ZERO = {"fixed-zero", "zerodash"}
DECIMAL = {"", "num-dot-decimal", "numdotdecimal"}


def text(node: HtmlElement) -> str:
    return " ".join(node.text_content().split())


def number(value: str) -> Decimal | None:
    cleaned = value.strip().replace(",", "").replace("−", "-")
    if cleaned.startswith("(") and cleaned.endswith(")"):
        cleaned = "-" + cleaned[1:-1]
    if not re.fullmatch(r"-?(?:\d+(?:\.\d*)?|\.\d+)", cleaned):
        return None
    return Decimal(cleaned)


def fact_value(node: HtmlElement) -> Decimal | None:
    transform = node.get("format", "").split(":")[-1].lower()
    if node.get("xsi:nil") in ("true", "1"):
        return None
    if transform in ZERO:
        return Decimal(0)
    amount = number(text(node))
    if transform not in DECIMAL or amount is None or amount < 0:
        return None
    try:
        scale = int(node.get("scale", "0"))
        if abs(scale) > 30 or node.get("sign") not in (None, "-"):
            return None
        value = amount.scaleb(scale)
    except (ValueError, InvalidOperation):
        return None
    return -value if node.get("sign") == "-" else value


def context(node: HtmlElement) -> dict:
    result = {"dimensions": {}}
    for part in node.iterdescendants():
        if part.tag == "xbrldi:explicitmember":
            result["dimensions"][part.get("dimension")] = text(part)
        elif part.tag == "xbrldi:typedmember":
            result["unsupported"] = True
        elif part.tag in ("xbrli:instant", "xbrli:startdate", "xbrli:enddate"):
            result[part.tag.split(":")[1]] = date.fromisoformat(text(part)).isoformat()
        elif part.tag == "xbrli:identifier":
            result["entity"] = text(part)
    return result


def extract_facts(root: HtmlElement, cik: str) -> dict[str, dict]:
    contexts = {e.get("id"): context(e) for e in root.iter("xbrli:context")}
    units = {}
    for e in root.iter("xbrli:unit"):
        measures = [text(m).split(":")[-1] for m in e.iter("xbrli:measure")]
        if len(measures) == 1 or (
            len(measures) == 2 and e.find("xbrli:divide") is not None
        ):
            units[e.get("id")] = "/".join(measures)
    facts = {}
    for index, node in enumerate(root.iter("ix:nonfraction")):
        key = node.get("id") or f"occurrence-{index}"
        if key in facts:
            raise ValueError(f"Duplicate iXBRL fact ID {key}")
        ctx = contexts.get(node.get("contextref"), {})
        unit = units.get(node.get("unitref"))
        value = fact_value(node)
        end = ctx.get("instant") or ctx.get("enddate")
        valid = (
            value is not None
            and unit
            and end
            and node.get("name")
            and not ctx.get("unsupported")
            and ctx.get("entity", "").lstrip("0") == cik.lstrip("0")
            and (ctx.get("instant") or ctx.get("startdate"))
        )
        facts[key] = {
            "source_id": key,
            "concept": node.get("name"),
            "entity": ctx.get("entity"),
            "period_start": ctx.get("startdate"),
            "period_end": end,
            "unit": unit,
            "dimensions": ctx.get("dimensions", {}),
            "amount": str(value) if value is not None else None,
            "scale": node.get("scale", "0"),
            "decimals": node.get("decimals"),
            "display": text(node),
            "status": "parsed" if valid else "unresolved",
        }
    return facts
