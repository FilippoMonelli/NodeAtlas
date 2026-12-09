"""
Minimal reading and writing of ODS files (OpenDocument spreadsheet: LibreOffice, also opens in Excel).

Only what the bulk import needs: text/number sheets, bold headers,
drop-down lists. No dependencies: an ODS is a zip with `content.xml`.

The file comes from the user, so reading is cautious: size limits before decompressing,
no DOCTYPE/entities, and "repeated" empty rows and columns (LibreOffice writes more than a million at the end
of the sheet) are not expanded.
"""

import re
import zipfile
from io import BytesIO
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape, quoteattr

MIMETYPE = "application/vnd.oasis.opendocument.spreadsheet"
MAX_CONTENT_BYTES = 20 * 1024 * 1024  # content.xml, decompressed
MAX_ROWS = 10_000  # non-empty rows per sheet
MAX_COLUMNS = 50
MAX_CELL_CHARS = 2000

NS = {
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
}
T = {key: "{" + uri + "}" for key, uri in NS.items()}


class OdsError(ValueError):
    """The file is not a readable ODS (message for the user, already in their language where needed)."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


def _clean(text: str) -> str:
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)[:MAX_CELL_CHARS]


def _text_of(element) -> str:
    """Text of a `text:p`: includes spans, links, repeated spaces, tabs and line breaks."""
    parts = []

    def walk(node):
        if node.text:
            parts.append(node.text)
        for child in node:
            tag = child.tag
            if tag == T["text"] + "s":
                parts.append(" " * int(child.get(T["text"] + "c", "1") or 1))
            elif tag == T["text"] + "tab":
                parts.append("\t")
            elif tag == T["text"] + "line-break":
                parts.append("\n")
            else:
                walk(child)
            if child.tail:
                parts.append(child.tail)

    walk(element)
    return "".join(parts)


def _number_text(raw: str) -> str:
    try:
        value = float(raw)
    except ValueError:
        return raw
    return str(int(value)) if value == int(value) and abs(value) < 1e15 else repr(value)


def _cell_value(cell) -> str:
    kind = cell.get(T["office"] + "value-type")
    if kind in ("float", "percentage", "currency") and cell.get(T["office"] + "value") is not None:
        return _number_text(cell.get(T["office"] + "value"))
    if kind == "boolean" and cell.get(T["office"] + "boolean-value") is not None:
        return cell.get(T["office"] + "boolean-value")
    paragraphs = [_text_of(p) for p in cell.findall(T["text"] + "p")]
    return _clean("\n".join(paragraphs))


def read_ods(fileobj) -> dict[str, list[list[str]]]:
    """
    Returns {sheet name: rows}, each row being a list of texts (numbers rendered as text,
    without useless decimals). Fully empty rows stay in place as empty lists,
    so the row number matches what the user sees in the sheet.
    """
    try:
        archive = zipfile.ZipFile(fileobj)
    except (zipfile.BadZipFile, OSError, ValueError):
        raise OdsError("not_zip") from None
    with archive:
        names = set(archive.namelist())
        if "content.xml" not in names:
            raise OdsError("excel" if "[Content_Types].xml" in names else "not_ods")
        if "mimetype" in names and archive.read("mimetype")[:200].decode("ascii", "ignore").strip() != MIMETYPE:
            raise OdsError("not_ods")
        info = archive.getinfo("content.xml")
        if info.file_size > MAX_CONTENT_BYTES:
            raise OdsError("too_big")
        with archive.open("content.xml") as handle:
            raw = handle.read(MAX_CONTENT_BYTES + 1)
    if len(raw) > MAX_CONTENT_BYTES:
        raise OdsError("too_big")
    if re.search(rb"<!(DOCTYPE|ENTITY)", raw, re.I):  # no DTD: no entity expansion
        raise OdsError("not_ods")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        raise OdsError("not_ods") from None

    sheets: dict[str, list[list[str]]] = {}
    for table in root.iter(T["table"] + "table"):
        name = table.get(T["table"] + "name") or ""
        rows: list[list[str]] = []
        for row in table.iter(T["table"] + "table-row"):
            repeat = int(row.get(T["table"] + "number-rows-repeated", "1") or 1)
            cells: list[str] = []
            for cell in row:
                if cell.tag not in (T["table"] + "table-cell", T["table"] + "covered-table-cell"):
                    continue
                times = int(cell.get(T["table"] + "number-columns-repeated", "1") or 1)
                value = "" if cell.tag.endswith("covered-table-cell") else _cell_value(cell)
                if not value and times > MAX_COLUMNS:
                    times = 1  # empty cells repeated up to the sheet edge: not needed
                cells.extend([value] * min(times, MAX_COLUMNS))
                if len(cells) > MAX_COLUMNS:
                    cells = cells[:MAX_COLUMNS]
            while cells and not cells[-1].strip():
                cells.pop()
            if not any(c.strip() for c in cells):
                # empty rows (often "repeated" a million times at the end): only as many as needed are kept
                rows.extend([] for _ in range(max(0, min(repeat, MAX_ROWS + 1 - len(rows)))))
            else:
                if len(rows) + repeat > MAX_ROWS:
                    raise OdsError("too_many_rows", name)
                for _ in range(repeat):
                    rows.append(list(cells))
        while rows and not rows[-1]:
            rows.pop()
        sheets[name] = rows
    return sheets


# ------------------------------------------------------------------------------------------------ writing

CONTENT_HEAD = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
    'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
    'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
    'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" '
    'xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" '
    'xmlns:of="urn:oasis:names:tc:opendocument:xmlns:of:1.2" office:version="1.2">\n'
)
STYLES = (
    "<office:automatic-styles>"
    '<style:style style:name="coW" style:family="table-column"><style:table-column-properties style:column-width="5.2cm"/></style:style>'
    '<style:style style:name="coN" style:family="table-column"><style:table-column-properties style:column-width="3.2cm"/></style:style>'
    '<style:style style:name="ceH" style:family="table-cell">'
    '<style:table-cell-properties fo:background-color="#2f6fd0" fo:border="0.5pt solid #1d4f9e"/>'
    '<style:text-properties fo:font-weight="bold" fo:color="#ffffff"/></style:style>'
    "</office:automatic-styles>\n"
)
MANIFEST = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.2">'
    f'<manifest:file-entry manifest:full-path="/" manifest:version="1.2" manifest:media-type="{MIMETYPE}"/>'
    '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>'
    "</manifest:manifest>"
)


def _cell(value, *, style=None, validation=None) -> str:
    attrs = ""
    if style:
        attrs += f' table:style-name="{style}"'
    if validation:
        attrs += f' table:content-validation-name="{validation}"'
    if value is None or value == "":
        return f"<table:table-cell{attrs}/>"
    if isinstance(value, int) and not isinstance(value, bool):
        return f'<table:table-cell{attrs} office:value-type="float" office:value="{value}"><text:p>{value}</text:p></table:table-cell>'
    text = escape(_clean(str(value)))
    return f'<table:table-cell{attrs} office:value-type="string"><text:p>{text}</text:p></table:table-cell>'


def write_ods(sheets, *, input_rows: int = 500) -> bytes:
    """
    `sheets`: list of dicts {name, headers, rows, widths (optional), lists}.
    `lists`: {column index: [allowed values]} or {index: ("range", "Nodi", "A")} for a drop-down list
    that draws from another column. After the example rows, `input_rows` empty rows with the list active remain.
    """
    validations = []
    tables = []
    for number, sheet in enumerate(sheets):
        column_names = {}
        for column, source in sheet.get("lists", {}).items():
            name = f"val{number}_{column}"
            column_names[column] = name
            letter = chr(ord("A") + column)
            if isinstance(source, tuple):
                condition = f"of:cell-content-is-in-list([${source[1]}.${source[2]}$2:${source[2]}${input_rows + 1}])"
            else:
                condition = "of:cell-content-is-in-list(" + ";".join('"' + v.replace('"', '""') + '"' for v in source) + ")"
            message = sheet.get("list_messages", {}).get(column, "")
            validations.append(
                f"<table:content-validation table:name={quoteattr(name)} table:condition={quoteattr(condition)} "
                f'table:allow-empty-cell="true" table:display-list="unsorted" table:base-cell-address="{sheet["name"]}.{letter}2">'
                f'<table:error-message table:message-type="stop" table:display="true"><text:p>{escape(message)}</text:p></table:error-message>'
                "</table:content-validation>"
            )
        width = len(sheet["headers"])
        xml = [f"<table:table table:name={quoteattr(sheet['name'])}>"]
        for column in range(width):
            style = "coN" if column in sheet.get("narrow", ()) else "coW"
            xml.append(f'<table:table-column table:style-name="{style}"/>')
        xml.append("<table:table-row>" + "".join(_cell(h, style="ceH") for h in sheet["headers"]) + "</table:table-row>")
        for row in sheet.get("rows", []):
            xml.append("<table:table-row>" + "".join(
                _cell(row[c] if c < len(row) else None, validation=column_names.get(c)) for c in range(width)) + "</table:table-row>")
        blank = "".join(_cell(None, validation=column_names.get(c)) for c in range(width))
        remaining = max(1, input_rows - len(sheet.get("rows", [])))
        xml.append(f'<table:table-row table:number-rows-repeated="{remaining}">{blank}</table:table-row>')
        xml.append("</table:table>")
        tables.append("".join(xml))
    body = (
        CONTENT_HEAD + STYLES + "<office:body><office:spreadsheet>"
        + ("<table:content-validations>" + "".join(validations) + "</table:content-validations>" if validations else "")
        + "".join(tables) + "</office:spreadsheet></office:body></office:document-content>"
    )
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(zipfile.ZipInfo("mimetype"), MIMETYPE, compress_type=zipfile.ZIP_STORED)  # first and uncompressed
        archive.writestr("META-INF/manifest.xml", MANIFEST, compress_type=zipfile.ZIP_DEFLATED)
        archive.writestr("content.xml", body, compress_type=zipfile.ZIP_DEFLATED)
    return buffer.getvalue()
