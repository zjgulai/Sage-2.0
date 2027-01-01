"""Pure-stdlib CSV/XLSX validation, formula-injection neutralization, and XLSX writer."""
from __future__ import annotations

import csv, io, re, zipfile  # noqa: E401
from decimal import Decimal
from typing import Any
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape as xml_escape

MAX_RAW_BYTES, MAX_UNZIPPED_BYTES, MAX_ROWS = 10 * 1024 * 1024, 25 * 1024 * 1024, 50_000
_REAL_ASIN_RE = re.compile(rf'\b{"B" + "0"}[A-Z0-9]{{8}}\b')
_FORMULA_PREFIXES = ('=', '+', '-', '@', '\t', '\r')
_CTRL_RE = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')
_DTD_ENTITY_RE = re.compile(rb'<!\s*(?:doctype|entity)\b', re.IGNORECASE)
_CELL_REF_RE = re.compile(r'^([A-Za-z]+)\d+$')
_BAD_SHEET_CHARS_RE = re.compile(r'[\[\]:*?/\\]')
_XML_HDR = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
_NS_MAIN = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
_NS_REL = 'http://schemas.openxmlformats.org/package/2006/relationships'
_NS_DOC_REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'


class TabularParseError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


def escape_excel_text(value: Any) -> str:
    text = _CTRL_RE.sub('', '' if value is None else str(value))
    return "'" + text if text and text[0] in _FORMULA_PREFIXES else text


def _local(tag: str) -> str:
    return tag.rsplit('}', 1)[-1] if '}' in tag else tag


def _col_idx(letters: str) -> int:
    idx = 0
    for ch in letters.upper():
        idx = idx * 26 + (ord(ch) - 64)
    return idx - 1


def _col_letters(index: int) -> str:
    out, n = [], index + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        out.append(chr(65 + rem))
    return ''.join(reversed(out))


def _check_asin(text: str) -> None:
    if text and _REAL_ASIN_RE.search(text):
        raise TabularParseError('REAL_ASIN_BLOCKED', '表格检出未脱敏真实 ASIN，请脱敏为合成短码后上传。')


def _read_bounded(zf: zipfile.ZipFile, info: zipfile.ZipInfo, budget: list[int]) -> bytes:
    chunks: list[bytes] = []
    with zf.open(info, 'r') as fp:
        while (buf := fp.read(65536)):
            budget[0] += len(buf)
            if budget[0] > MAX_UNZIPPED_BYTES:
                raise TabularParseError('ZIP_BOMB_BLOCKED', '表格解压后体积超过 25 MB 上限，已拦截。')
            chunks.append(buf)
    return b''.join(chunks)


def _parse_shared_strings(xml_bytes: bytes) -> list[str]:
    out = []
    for elem in ET.fromstring(xml_bytes):
        if _local(elem.tag) == 'si':
            text = ''.join(n.text or '' for n in elem.iter() if _local(n.tag) == 't')
            _check_asin(text)
            out.append(text)
    return out


def _parse_sheet(xml_bytes: bytes, shared: list[str], max_rows: int) -> tuple[list[str], list[dict[str, Any]]]:
    sheet_data = next((el for el in ET.fromstring(xml_bytes).iter() if _local(el.tag) == 'sheetData'), None)
    if sheet_data is None:
        raise TabularParseError('INVALID_XLSX', '工作表缺少有效数据区。')
    columns: list[str] = []
    rows: list[dict[str, Any]] = []
    for row_el in sheet_data:
        if _local(row_el.tag) != 'row':
            continue
        cells, next_idx = {}, 0
        for cell_el in row_el:
            if _local(cell_el.tag) != 'c':
                continue
            m = _CELL_REF_RE.match(cell_el.attrib.get('r', ''))
            col_i = _col_idx(m.group(1)) if m else next_idx
            next_idx, ctype = col_i + 1, cell_el.attrib.get('t', '')
            if ctype == 'inlineStr':
                val = ''.join(n.text or '' for n in cell_el.iter() if _local(n.tag) == 't')
            else:
                v_el = next((n for n in cell_el if _local(n.tag) == 'v'), None)
                raw_v = '' if v_el is None or v_el.text is None else v_el.text
                if ctype == 's':
                    try:
                        val = shared[int(raw_v)]
                    except (ValueError, IndexError) as exc:
                        raise TabularParseError('INVALID_XLSX', '工作表共享字符串索引损坏。') from exc
                else:
                    val = ('true' if raw_v.strip() == '1' else 'false') if ctype == 'b' else raw_v
            _check_asin(val)
            cells[col_i] = val.strip()
        if not any(cells.values()):
            continue
        if not columns:
            columns = [cells.get(i, '') for i in range(max(cells) + 1)]
            if not all(columns) or len(set(columns)) != len(columns):
                raise TabularParseError('INVALID_HEADER', '表头不能为空且不能包含重复列名。')
            continue
        if len(rows) >= max_rows:
            raise TabularParseError('ROW_LIMIT_EXCEEDED', f'表格行数超过 {max_rows} 行上限。')
        rows.append({col: cells.get(i, '') for i, col in enumerate(columns)})
    if not columns:
        raise TabularParseError('EMPTY_TABLE', '表格缺少有效表头。')
    return columns, rows


def _parse_xlsx(raw_bytes: bytes, max_rows: int) -> tuple[str, list[str], list[dict[str, Any]]]:
    if not raw_bytes.startswith(b'PK\x03\x04'):
        raise TabularParseError('INVALID_XLSX', '无效的 .xlsx 文件头。')
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes))
    except zipfile.BadZipFile as exc:
        raise TabularParseError('INVALID_XLSX', '无法解析 .xlsx 压缩归档。') from exc
    with zf:
        infos, total_declared = zf.infolist(), 0
        for info in infos:
            if info.file_size < 0 or info.filename.startswith('/') or '..' in info.filename.split('/'):
                raise TabularParseError('INVALID_XLSX', '压缩归档包含非法路径条目。')
            total_declared += info.file_size
            if total_declared > MAX_UNZIPPED_BYTES:
                raise TabularParseError('ZIP_BOMB_BLOCKED', '表格解压后体积超过 25 MB 上限，已拦截。')
        xml_cache, budget = {}, [0]
        for info in infos:
            if info.filename.lower().endswith(('.xml', '.rels')):
                data = _read_bounded(zf, info, budget)
                if _DTD_ENTITY_RE.search(data):
                    raise TabularParseError('XXE_DTD_BLOCKED', '表格包含不安全的 XML DTD/ENTITY 声明，已拦截。')
                xml_cache[info.filename] = data
        sheets = sorted(k for k in xml_cache if k.startswith('xl/worksheets/sheet') and k.endswith('.xml'))
        sheet_key = 'xl/worksheets/sheet1.xml' if 'xl/worksheets/sheet1.xml' in xml_cache else (sheets[0] if sheets else '')
        if not sheet_key:
            raise TabularParseError('INVALID_XLSX', '未在 .xlsx 中找到工作表。')
        try:
            shared = _parse_shared_strings(xml_cache['xl/sharedStrings.xml']) if 'xl/sharedStrings.xml' in xml_cache else []
            columns, rows = _parse_sheet(xml_cache[sheet_key], shared, max_rows)
        except ET.ParseError as exc:
            raise TabularParseError('INVALID_XLSX', '工作表 XML 结构损坏。') from exc
    return 'application/x-xlsx', columns, rows


def _parse_csv(raw_bytes: bytes, max_rows: int) -> tuple[str, list[str], list[dict[str, Any]]]:
    if b'\x00' in raw_bytes[:4096]:
        raise TabularParseError('BINARY_NOT_ALLOWED', 'CSV 文件不得包含二进制 NUL 字节。')
    try:
        text = raw_bytes.decode('utf-8-sig')
    except UnicodeDecodeError as exc:
        raise TabularParseError('ENCODING_INVALID', 'CSV 必须为 UTF-8 编码。') from exc
    _check_asin(text)
    columns, rows = [], []
    for raw_row in csv.reader(io.StringIO(text)):
        if not any(cell.strip() for cell in raw_row):
            continue
        if not columns:
            columns = [cell.strip() for cell in raw_row]
            if not all(columns) or len(set(columns)) != len(columns):
                raise TabularParseError('INVALID_HEADER', 'CSV 表头不能为空且不能包含重复列名。')
            continue
        if len(rows) >= max_rows:
            raise TabularParseError('ROW_LIMIT_EXCEEDED', f'表格行数超过 {max_rows} 行上限。')
        rows.append({col: (raw_row[i].strip() if i < len(raw_row) else '') for i, col in enumerate(columns)})
    if not columns:
        raise TabularParseError('EMPTY_TABLE', 'CSV 文件缺少有效表头。')
    return 'text/csv', columns, rows


def sniff_and_validate_tabular_upload(filename: str, raw_bytes: bytes, *, max_rows: int = MAX_ROWS) -> tuple[str, list[str], list[dict[str, Any]]]:
    """Validate CSV/XLSX bytes and return `(content_type, columns, rows)`."""
    if not isinstance(raw_bytes, (bytes, bytearray)) or not raw_bytes:
        raise TabularParseError('EMPTY_FILE', '上传的表格文件为空。')
    if len(raw_bytes) > MAX_RAW_BYTES:
        raise TabularParseError('FILE_TOO_LARGE', '单个表格文件不能超过 10 MB。')
    data, lower = bytes(raw_bytes), (filename or '').strip().lower()
    if data.startswith(b'PK\x03\x04') or lower.endswith('.xlsx'):
        return _parse_xlsx(data, max_rows)
    if lower.endswith('.csv') or '.' not in lower:
        return _parse_csv(data, max_rows)
    raise TabularParseError('UNSUPPORTED_FORMAT', '仅支持 .csv 或 .xlsx 表格文件。')


def _sheet_xml(headers: list[str], rows: list[list[Any]]) -> bytes:
    parts = [f'{_XML_HDR}<worksheet xmlns="{_NS_MAIN}"><sheetData>']
    for r_i, row in enumerate([[escape_excel_text(h) for h in headers], *rows], start=1):
        cells = [
            f'<c r="{_col_letters(c_i)}{r_i}" t="n"><v>{v}</v></c>'
            if r_i > 1 and isinstance(v, (int, Decimal)) and not isinstance(v, bool) and (isinstance(v, int) or v.is_finite())
            else f'<c r="{_col_letters(c_i)}{r_i}" t="inlineStr"><is><t>{xml_escape(escape_excel_text(v))}</t></is></c>'
            for c_i, v in enumerate(row)
        ]
        parts.append(f'<row r="{r_i}">{"".join(cells)}</row>')
    return (''.join(parts) + '</sheetData></worksheet>').encode('utf-8')


def build_xlsx_workbook(sheets: list[tuple[str, list[str], list[list[Any]]]]) -> bytes:
    """Build a valid multi-sheet `.xlsx` workbook using escaped `inlineStr` and numeric `t=\"n\"`."""
    if not sheets:
        raise ValueError('At least one sheet is required')
    buf, used, ovs, wbs, rels = io.BytesIO(), set(), [], [], []
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        for i, (raw_name, headers, rows) in enumerate(sheets, start=1):
            base = (_BAD_SHEET_CHARS_RE.sub('_', str(raw_name or f'Sheet{i}')).strip() or f'Sheet{i}')[:28]
            name = f'{base[:25]}_{i}' if base in used else base
            used.add(name)
            zf.writestr(f'xl/worksheets/sheet{i}.xml', _sheet_xml(headers, rows))
            ovs.append(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')
            wbs.append(f'<sheet name="{xml_escape(name)}" sheetId="{i}" r:id="rId{i}"/>')
            rels.append(f'<Relationship Id="rId{i}" Type="{_NS_DOC_REL}/worksheet" Target="worksheets/sheet{i}.xml"/>')
        zf.writestr('[Content_Types].xml', f'{_XML_HDR}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>{"".join(ovs)}</Types>'.encode('utf-8'))
        zf.writestr('_rels/.rels', f'{_XML_HDR}<Relationships xmlns="{_NS_REL}"><Relationship Id="rId1" Type="{_NS_DOC_REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>'.encode('utf-8'))
        zf.writestr('xl/workbook.xml', f'{_XML_HDR}<workbook xmlns="{_NS_MAIN}" xmlns:r="{_NS_DOC_REL}"><sheets>{"".join(wbs)}</sheets></workbook>'.encode('utf-8'))
        zf.writestr('xl/_rels/workbook.xml.rels', f'{_XML_HDR}<Relationships xmlns="{_NS_REL}">{"".join(rels)}</Relationships>'.encode('utf-8'))
    return buf.getvalue()
