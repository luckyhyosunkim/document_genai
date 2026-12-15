import re

from app.chat.schemas import CitationTable

YEAR = re.compile(r"^(?:FY\s*)?((?:19|20)\d{2})$", re.IGNORECASE)
YEAR_BANNER = re.compile(
    r"^(?:fiscal\s+)?years?\s+ended(?:\s+[A-Za-z]+\s+\d{1,2},?)?$", re.IGNORECASE
)
MILLIONS = re.compile(r"\bdollars in millions\b|\(in millions\)")
SEPARATOR = re.compile(r"^:?-{1,}:?$")


def _cells(line: str) -> list[str] | None:
    line = line.strip()
    if not line.startswith("|") or "|" not in line[1:]:
        return None
    return [cell.strip() for cell in line.strip("|").split("|")]


def _is_separator(cells: list[str]) -> bool:
    return (
        bool(cells)
        and any(cells)
        and all(not cell or SEPARATOR.fullmatch(cell) for cell in cells)
    )


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(value for value in values if value))


def _year_groups(headers: list[str]) -> list[tuple[int, str, int]]:
    groups = []
    index = 0
    while index < len(headers):
        match = YEAR.fullmatch(headers[index])
        if not match:
            index += 1
            continue
        year = match.group(1)
        end = index + 1
        while (
            end < len(headers)
            and YEAR.fullmatch(headers[end])
            and YEAR.fullmatch(headers[end]).group(1) == year
        ):
            end += 1
        groups.append((index, year, end - index))
        index = end
    return groups


def _header_groups(headers: list[str]) -> list[tuple[int, str, int]]:
    groups = []
    index = 0
    while index < len(headers):
        label = headers[index]
        if not label:
            index += 1
            continue
        end = index + 1
        while end < len(headers) and headers[end] == label:
            end += 1
        groups.append((index, label, end - index))
        index = end
    return groups


def _value(cells: list[str]) -> str:
    values = _unique(cells)
    if values and values[0] in {"$", "€", "£"}:
        values = values[1:]
    return " ".join(values)


def citation_table(content: str, line_number: int) -> CitationTable | None:
    lines = content.splitlines()
    target = line_number - 1
    if target < 0 or target >= len(lines) or _cells(lines[target]) is None:
        return None

    start = target
    while start > 0 and _cells(lines[start - 1]) is not None:
        start -= 1
    end = target + 1
    while end < len(lines) and _cells(lines[end]) is not None:
        end += 1

    raw_rows = [_cells(line) or [] for line in lines[start:end]]
    separators = [index for index, row in enumerate(raw_rows) if _is_separator(row)]
    if not separators:
        return None

    separator = separators[0]
    if separator > 0 and any(raw_rows[separator - 1]):
        header = raw_rows[separator - 1]
        body_start = separator + 1
    elif separator + 1 < len(raw_rows):
        header = raw_rows[separator + 1]
        body_start = separator + 2
    else:
        return None

    # Docling can export a spanning "Year Ended" label ahead of the actual years.
    if body_start < len(raw_rows) and all(
        YEAR_BANNER.fullmatch(cell) for cell in header if cell
    ):
        next_header = raw_rows[body_start]
        if (
            len(next_header) == len(header)
            and all(not cell or YEAR.fullmatch(cell) for cell in next_header)
            and len({cell for cell in next_header if cell}) >= 2
        ):
            header = next_header
            body_start += 1

    year_groups = _year_groups(header)
    if len(year_groups) >= 2:
        groups = year_groups
        first_data_column = groups[0][0]
        headers = ["Category", *(f"FY{year}" for _, year, _ in groups)]
        unit_context = " ".join(lines[max(0, start - 3) : start]).lower()
        if MILLIONS.search(unit_context) and (
            "dollars in millions" in unit_context
            or any("$" in row[first_data_column:] for row in raw_rows[body_start:])
        ):
            headers = [
                "Category",
                *(f"FY{year} (USD millions)" for _, year, _ in groups),
            ]

        def row_values(row: list[str]) -> list[str]:
            return [
                " ".join(_unique(row[:first_data_column])),
                *(_value(row[index : index + width]) for index, _, width in groups),
            ]
    else:
        groups = _header_groups(header)
        if len(groups) < 2:
            return None
        headers = [label for _, label, _ in groups]

        def row_values(row: list[str]) -> list[str]:
            return [_value(row[index : index + width]) for index, _, width in groups]

    rows = []
    cited_row = None
    for raw_index in range(body_start, len(raw_rows)):
        row = raw_rows[raw_index]
        if _is_separator(row):
            continue
        values = row_values(row)
        if not values[0] or not any(values[1:]):
            continue
        if raw_index == target - start:
            cited_row = len(rows)
        rows.append(values)

    if not rows:
        return None
    return CitationTable(headers=headers, rows=rows, cited_row=cited_row)


def table_for_quote(content: str, quote: str) -> CitationTable | None:
    target_cells = _cells(quote)
    if target_cells is None:
        return None
    for line_number, line in enumerate(content.splitlines(), start=1):
        if _cells(line) == target_cells:
            return citation_table(content, line_number)
    return None


def structured_table(data: dict, row_id: int) -> CitationTable | None:
    rows = data["rows"]
    index = next((i for i, r in enumerate(rows) if r["id"] == row_id), None)
    if index is None:
        return None
    return CitationTable(
        title=data["title"],
        headers=["Category", *data["headers"]],
        rows=[[r["label"], *(cell["display"] for cell in r["cells"])] for r in rows],
        groups=[r["group"] for r in rows],
        notes=data["notes"],
        units=[[c["unit"] for c in r["cells"]] for r in rows],
        statuses=[[c["status"] for c in r["cells"]] for r in rows],
        cited_row=index,
    )
