# -*- coding: utf-8 -*-
"""قراءة وكتابة ملفات Excel (xlsx) بدون أي مكتبات خارجية"""
import csv
import datetime
import io
import re
import zipfile
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

NS_MAIN = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
NS_REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
_BAD_XML = re.compile('[\x00-\x08\x0b\x0c\x0e-\x1f]')


def _col(n):
    s = ''
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _cell(ref, value, style=0):
    if value is None or value == '':
        return '<c r="%s" s="%d"/>' % (ref, style) if style else ''
    if isinstance(value, bool):
        value = 'نعم' if value else 'لا'
    if isinstance(value, (int, float)):
        if value != value:
            return ''
        return '<c r="%s" s="%d"><v>%s</v></c>' % (ref, style, repr(float(value)) if isinstance(value, float) else value)
    t = escape(_BAD_XML.sub('', str(value)))
    return '<c r="%s" t="inlineStr" s="%d"><is><t xml:space="preserve">%s</t></is></c>' % (ref, style, t)


STYLES = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<numFmts count="2"><numFmt numFmtId="164" formatCode="#,##0.000"/><numFmt numFmtId="165" formatCode="#,##0.###"/></numFmts>
<fonts count="3"><font><sz val="11"/><name val="Arial"/></font><font><b/><sz val="11"/><name val="Arial"/></font><font><b/><sz val="14"/><name val="Arial"/></font></fonts>
<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FFFFD34D"/><bgColor indexed="64"/></patternFill></fill></fills>
<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border><border><left style="thin"><color rgb="FFBFBFBF"/></left><right style="thin"><color rgb="FFBFBFBF"/></right><top style="thin"><color rgb="FFBFBFBF"/></top><bottom style="thin"><color rgb="FFBFBFBF"/></bottom><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="8">
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1"/>
<xf numFmtId="164" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1"/>
<xf numFmtId="165" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1"/>
<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1"/>
<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/>
<xf numFmtId="164" fontId="1" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1"/>
<xf numFmtId="0" fontId="1" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1"/>
</cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>'''

TYPE_STYLE = {'money': 2, 'number': 3, 'qty': 3, 'text': 4}


def _sheet_name(name, used):
    n = re.sub(r'[\[\]\:\*\?\/\\]', ' ', name or 'Sheet')[:31].strip() or 'Sheet'
    base, i = n, 2
    while n in used:
        n = ('%s %d' % (base[:28], i))
        i += 1
    used.add(n)
    return n


def build(sheets):
    """
    sheets: [{name, title, subtitle, columns:[{label, type, width}], rows:[[...]], footer:[...]}]
    """
    buf = io.BytesIO()
    z = zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED)
    used = set()
    names = []
    for idx, sh in enumerate(sheets, 1):
        cols = sh.get('columns') or []
        rows_xml = []
        r = 1
        if sh.get('title'):
            rows_xml.append('<row r="%d">%s</row>' % (r, _cell('A%d' % r, sh['title'], 5)))
            r += 1
        for sub in ([sh['subtitle']] if isinstance(sh.get('subtitle'), str) else (sh.get('subtitle') or [])):
            if sub:
                rows_xml.append('<row r="%d">%s</row>' % (r, _cell('A%d' % r, sub, 0)))
                r += 1
        if r > 1:
            r += 1
        header_row = r
        rows_xml.append('<row r="%d">%s</row>' % (r, ''.join(_cell('%s%d' % (_col(i), r), c.get('label', ''), 1)
                                                            for i, c in enumerate(cols))))
        r += 1
        for row in sh.get('rows') or []:
            cells = []
            for i, v in enumerate(row):
                ctype = cols[i].get('type', 'text') if i < len(cols) else 'text'
                if ctype in ('money', 'number', 'qty') and isinstance(v, str):
                    try:
                        v = float(v.replace(',', '')) if v.strip() else ''
                    except ValueError:
                        pass
                style = TYPE_STYLE.get(ctype, 4) if isinstance(v, (int, float)) and not isinstance(v, bool) else 4
                cells.append(_cell('%s%d' % (_col(i), r), v, style))
            rows_xml.append('<row r="%d">%s</row>' % (r, ''.join(cells)))
            r += 1
        if sh.get('footer'):
            cells = []
            for i, v in enumerate(sh['footer']):
                style = 6 if isinstance(v, (int, float)) and not isinstance(v, bool) else 7
                cells.append(_cell('%s%d' % (_col(i), r), v, style))
            rows_xml.append('<row r="%d">%s</row>' % (r, ''.join(cells)))
        widths = []
        for i, c in enumerate(cols):
            w = c.get('width')
            if not w:
                sample = [len(str(c.get('label', '')))] + [len(str(rw[i])) for rw in (sh.get('rows') or [])[:200]
                                                           if i < len(rw) and rw[i] is not None]
                w = min(max(max(sample) + 3, 9), 60)
            widths.append('<col min="%d" max="%d" width="%s" customWidth="1"/>' % (i + 1, i + 1, w))
        pane = '<pane ySplit="%d" topLeftCell="A%d" activePane="bottomLeft" state="frozen"/>' % (header_row, header_row + 1)
        xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
               '<worksheet xmlns="%s" xmlns:r="%s"><sheetViews><sheetView workbookViewId="0" rightToLeft="1">%s</sheetView>'
               '</sheetViews>%s<sheetData>%s</sheetData></worksheet>'
               % (NS_MAIN, NS_REL, pane, ('<cols>%s</cols>' % ''.join(widths)) if widths else '', ''.join(rows_xml)))
        z.writestr('xl/worksheets/sheet%d.xml' % idx, xml)
        names.append(_sheet_name(sh.get('name') or 'Sheet%d' % idx, used))
    z.writestr('[Content_Types].xml',
               '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
               '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
               '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
               '<Default Extension="xml" ContentType="application/xml"/>'
               '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
               '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
               + ''.join('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' % i
                         for i in range(1, len(sheets) + 1)) + '</Types>')
    z.writestr('_rels/.rels',
               '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
               '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
               '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
               '</Relationships>')
    z.writestr('xl/workbook.xml',
               '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
               '<workbook xmlns="%s" xmlns:r="%s"><bookViews><workbookView/></bookViews><sheets>%s</sheets></workbook>'
               % (NS_MAIN, NS_REL, ''.join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (escape(n, {'"': '&quot;'}), i, i)
                                           for i, n in enumerate(names, 1))))
    z.writestr('xl/_rels/workbook.xml.rels',
               '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
               '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
               + ''.join('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet%d.xml"/>' % (i, i)
                         for i in range(1, len(sheets) + 1))
               + '<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>' % (len(sheets) + 1)
               + '</Relationships>')
    z.writestr('xl/styles.xml', STYLES)
    z.close()
    return buf.getvalue()


# ---------------------------------------------------------------- القراءة
def _col_index(ref):
    m = re.match(r'([A-Z]+)', ref or '')
    if not m:
        return None
    n = 0
    for ch in m.group(1):
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def _excel_date(v):
    try:
        return (datetime.date(1899, 12, 30) + datetime.timedelta(days=float(v))).isoformat()
    except Exception:
        return v


def read_xlsx(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    total = sum(i.file_size for i in z.infolist())
    if total > 200 * 1024 * 1024:
        raise ValueError('الملف كبير جداً')
    q = lambda tag: '{%s}%s' % (NS_MAIN, tag)
    strings = []
    if 'xl/sharedStrings.xml' in z.namelist():
        root = ET.fromstring(z.read('xl/sharedStrings.xml'))
        for si in root.findall(q('si')):
            strings.append(''.join(t.text or '' for t in si.iter(q('t'))))
    wb = ET.fromstring(z.read('xl/workbook.xml'))
    sheet = wb.find('%s/%s' % (q('sheets'), q('sheet')))
    rid = sheet.get('{%s}id' % NS_REL) if sheet is not None else None
    target = 'worksheets/sheet1.xml'
    if rid and 'xl/_rels/workbook.xml.rels' in z.namelist():
        rels = ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
        for rel in rels:
            if rel.get('Id') == rid:
                target = rel.get('Target')
    path = target.lstrip('/') if target.startswith('/') else 'xl/' + target
    path = path.replace('xl/../', '')
    root = ET.fromstring(z.read(path))
    rows = []
    for row in root.iter(q('row')):
        vals = {}
        auto = 0
        for c in row.findall(q('c')):
            idx = _col_index(c.get('r'))
            if idx is None:
                idx = auto
            auto = idx + 1
            t = c.get('t')
            v = c.find(q('v'))
            if t == 's':
                val = strings[int(v.text)] if v is not None and v.text is not None else ''
            elif t == 'inlineStr':
                val = ''.join(x.text or '' for x in c.iter(q('t')))
            elif t == 'b':
                val = (v.text == '1') if v is not None else ''
            elif t in ('str', 'e'):
                val = v.text if v is not None and v.text is not None else ''
            else:
                if v is None or v.text is None:
                    val = ''
                else:
                    try:
                        f = float(v.text)
                        val = int(f) if f.is_integer() else f
                    except ValueError:
                        val = v.text
            vals[idx] = val
        if vals:
            rows.append([vals.get(i, '') for i in range(max(vals) + 1)])
    return rows


def read_csv(data):
    for enc in ('utf-8-sig', 'cp1256', 'latin-1'):
        try:
            txt = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    sample = txt[:4000]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=',;\t')
        delim = dialect.delimiter
    except csv.Error:
        delim = ','
    return [row for row in csv.reader(io.StringIO(txt), delimiter=delim)]


def read_table(filename, data):
    name = (filename or '').lower()
    if name.endswith('.xlsx') or name.endswith('.xlsm') or data[:2] == b'PK':
        return read_xlsx(data)
    if name.endswith('.xls'):
        raise ValueError('صيغة xls القديمة غير مدعومة. احفظ الملف بصيغة xlsx أو CSV من Excel ثم أعد المحاولة.')
    return read_csv(data)


def read_xlsx_all(data):
    """كل أوراق الملف مع تعليقات الخلايا: [{name, rows, comments: {(row, col): text}}] — الصف والعمود من الصفر"""
    z = zipfile.ZipFile(io.BytesIO(data))
    if sum(i.file_size for i in z.infolist()) > 200 * 1024 * 1024:
        raise ValueError('الملف كبير جداً')
    q = lambda tag: '{%s}%s' % (NS_MAIN, tag)
    names = z.namelist()
    strings = []
    if 'xl/sharedStrings.xml' in names:
        for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall(q('si')):
            strings.append(''.join(t.text or '' for t in si.iter(q('t'))))
    rels = {}
    if 'xl/_rels/workbook.xml.rels' in names:
        for rel in ET.fromstring(z.read('xl/_rels/workbook.xml.rels')):
            rels[rel.get('Id')] = rel.get('Target')
    norm = lambda t: (t.lstrip('/') if t.startswith('/') else 'xl/' + t).replace('xl/../', '')
    out = []
    wb = ET.fromstring(z.read('xl/workbook.xml'))
    for sh in wb.find(q('sheets')).findall(q('sheet')):
        path = norm(rels.get(sh.get('{%s}id' % NS_REL), 'worksheets/sheet1.xml'))
        if path not in names:
            continue
        root = ET.fromstring(z.read(path))
        rows = {}
        for row in root.iter(q('row')):
            r = int(row.get('r')) - 1
            vals = {}
            for c in row.findall(q('c')):
                idx = _col_index(c.get('r'))
                t, v = c.get('t'), c.find(q('v'))
                if t == 's':
                    val = strings[int(v.text)] if v is not None and v.text is not None else ''
                elif t == 'inlineStr':
                    val = ''.join(x.text or '' for x in c.iter(q('t')))
                elif t in ('str', 'e', 'b'):
                    val = v.text if v is not None and v.text is not None else ''
                else:
                    if v is None or v.text is None:
                        val = ''
                    else:
                        try:
                            f = float(v.text)
                            val = int(f) if f.is_integer() else f
                        except ValueError:
                            val = v.text
                if idx is not None:
                    vals[idx] = val
            rows[r] = vals
        n = max(rows) + 1 if rows else 0
        width = max((max(v) + 1 for v in rows.values() if v), default=0)
        grid = [[rows.get(r, {}).get(c, '') for c in range(width)] for r in range(n)]
        comments = {}
        rel_path = path.rsplit('/', 1)[0] + '/_rels/' + path.rsplit('/', 1)[1] + '.rels'
        if rel_path in names:
            for rel in ET.fromstring(z.read(rel_path)):
                if rel.get('Type', '').endswith('/comments'):
                    cp = norm(rel.get('Target').replace('../', ''))
                    if cp not in names:
                        continue
                    croot = ET.fromstring(z.read(cp))
                    for cm in croot.iter(q('comment')):
                        ref = cm.get('ref')
                        m = re.match(r'([A-Z]+)(\d+)', ref or '')
                        if not m:
                            continue
                        txt = '\n'.join(''.join(t.text or '' for t in rr.iter(q('t'))) for rr in cm.iter(q('text')))
                        comments[(int(m.group(2)) - 1, _col_index(ref))] = txt
        out.append({'name': sh.get('name'), 'rows': grid, 'comments': comments})
    return out
