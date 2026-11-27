"""Минимальный писатель XLSX (Office Open XML) без внешних зависимостей."""

from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

MAX_COLS = 16384
MAX_WIDTH = 58.0
MIN_WIDTH = 9.0

_CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
{sheets}
<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
</Types>
"""

_ROOT_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>
"""

_STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<fonts count="2">
<font><sz val="11"/><color theme="1"/><name val="Calibri"/><family val="2"/></font>
<font><b/><sz val="11"/><color theme="1"/><name val="Calibri"/><family val="2"/></font>
</fonts>
<fills count="3">
<fill><patternFill patternType="none"/></fill>
<fill><patternFill patternType="gray125"/></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFEFF3FB"/><bgColor indexed="64"/></patternFill></fill>
</fills>
<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="2">
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>
</cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>
"""


@dataclass
class Sheet:
    """Один лист: заголовок, строки и (необязательно) ширины колонок."""

    name: str
    header: list[str]
    rows: list[list] = field(default_factory=list)
    freeze: bool = True


def _col_name(index: int) -> str:
    """1 -> A, 27 -> AA."""
    name = ""
    while index > 0:
        index, rest = divmod(index - 1, 26)
        name = chr(65 + rest) + name
    return name


def _clean(value) -> str:
    text = str(value)
    text = "".join(ch for ch in text if ch == "\t" or ch == "\n" or ord(ch) >= 32)
    return escape(text)


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _cell(ref: str, value, style: int = 0) -> str:
    if value is None or value == "":
        return f'<c r="{ref}" s="{style}"/>' if style else ""
    attr = f' s="{style}"' if style else ""
    if _is_number(value):
        number = int(value) if float(value).is_integer() else float(value)
        return f'<c r="{ref}"{attr}><v>{number}</v></c>'
    return f'<c r="{ref}"{attr} t="inlineStr"><is><t xml:space="preserve">{_clean(value)}</t></is></c>'


def _widths(sheet: Sheet) -> list[float]:
    count = min(max(len(sheet.header), *(len(r) for r in sheet.rows)) if sheet.rows
                else len(sheet.header), MAX_COLS)
    widths = []
    sample = sheet.rows[:400]
    for index in range(count):
        longest = len(str(sheet.header[index])) if index < len(sheet.header) else 0
        for row in sample:
            if index < len(row):
                longest = max(longest, len(str(row[index])))
        widths.append(max(MIN_WIDTH, min(MAX_WIDTH, longest + 2.5)))
    return widths


def _sheet_xml(sheet: Sheet) -> str:
    widths = _widths(sheet)
    cols = "".join(
        f'<col min="{i}" max="{i}" width="{w:.1f}" customWidth="1"/>'
        for i, w in enumerate(widths, start=1))

    lines = []
    header_cells = "".join(
        _cell(f"{_col_name(i)}1", title, 1)
        for i, title in enumerate(sheet.header, start=1))
    lines.append(f'<row r="1" ht="18" customHeight="1">{header_cells}</row>')

    for row_index, row in enumerate(sheet.rows, start=2):
        cells = "".join(
            _cell(f"{_col_name(i)}{row_index}", value)
            for i, value in enumerate(row, start=1))
        if not cells:
            continue
        lines.append(f'<row r="{row_index}">{cells}</row>')

    last_col = _col_name(max(1, len(sheet.header)))
    last_row = max(1, len([r for r in sheet.rows if any(v not in (None, "") for v in r)])) + 1
    views = ('<sheetViews><sheetView workbookViewId="0">'
             '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
             '</sheetView></sheetViews>' if sheet.freeze else "")
    cols_xml = f"<cols>{cols}</cols>" if cols else ""

    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'{views}{cols_xml}<sheetData>{"".join(lines)}</sheetData>'
        f'<autoFilter ref="A1:{last_col}{last_row}"/>'
        '</worksheet>'
    )


def _workbook_xml(sheets: list[Sheet]) -> str:
    items = "".join(
        f'<sheet name="{_clean(sheet.name[:31])}" sheetId="{i}" r:id="rId{i}"/>'
        for i, sheet in enumerate(sheets, start=1))
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets>{items}</sheets></workbook>'
    )


def _workbook_rels(sheets: list[Sheet]) -> str:
    items = "".join(
        f'<Relationship Id="rId{i}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        f'Target="worksheets/sheet{i}.xml"/>'
        for i in range(1, len(sheets) + 1))
    styles_id = len(sheets) + 1
    items += (f'<Relationship Id="rId{styles_id}" '
              'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
              'Target="styles.xml"/>')
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'{items}</Relationships>')


def write_workbook(path: Path, sheets: list[Sheet]) -> Path:
    """Собирает xlsx-файл: один лист на каждую запись sheets."""
    path.parent.mkdir(parents=True, exist_ok=True)
    overrides = "".join(
        f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for i in range(1, len(sheets) + 1))

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", _CONTENT_TYPES.format(sheets=overrides))
        archive.writestr("_rels/.rels", _ROOT_RELS)
        archive.writestr("xl/workbook.xml", _workbook_xml(sheets))
        archive.writestr("xl/_rels/workbook.xml.rels", _workbook_rels(sheets))
        archive.writestr("xl/styles.xml", _STYLES)
        for i, sheet in enumerate(sheets, start=1):
            archive.writestr(f"xl/worksheets/sheet{i}.xml", _sheet_xml(sheet))
    return path
