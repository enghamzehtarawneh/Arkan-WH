# -*- coding: utf-8 -*-
"""تصدير شيت «Mining Fleet Maintenance Management» نفسه (القالب الأصلي في assets/) معبّأً ببيانات النظام،
مع بقاء معادلاته وتنسيقه الشرطي وقوائمه كما هي. الصفوف تُولَّد من صف النمط (الصف 5، ولوحة Dashboard الصف 9)
فتمتد المعادلات والنطاقات تلقائياً مهما زاد عدد الأسطر. بلا مكتبات خارجية: zipfile + re فقط."""
import datetime
import io
import os
import re
import zipfile
from xml.sax.saxutils import escape

TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'fleet_template.xlsx')
FIRST = 5
# المفتاح ← (ملف الورقة، اسمها، آخر صف في القالب)
SHEETS = {'register': ('xl/worksheets/sheet2.xml', 'Equipment Register', 254),
          'daily': ('xl/worksheets/sheet3.xml', 'Daily Operations', 504),
          'parts': ('xl/worksheets/sheet4.xml', 'Major Parts', 304),
          'pm': ('xl/worksheets/sheet5.xml', 'Planned Maintenance', 404),
          'wo': ('xl/worksheets/sheet6.xml', 'Unplanned Maintenance', 404)}
DASH = 'xl/worksheets/sheet1.xml'
DASH_FIRST, DASH_LAST = 9, 28
_BAD = re.compile('[\x00-\x08\x0b\x0c\x0e-\x1f]')
_ROW = re.compile(r'<row r="(\d+)"([^>]*?)(?:/>|>(.*?)</row>)', re.S)
_CELL = re.compile(r'<c r="([A-Z]+)(\d+)"([^>]*?)(?:/>|>(.*?)</c>)', re.S)
_REF = re.compile(r"(?<![A-Za-z0-9_$.])(\$?)([A-Z]{1,3})(\$?)(\d+)(?![\d(A-Za-z_!])")
_EPOCH = datetime.datetime(1899, 12, 30)


def _colnum(c):
    n = 0
    for ch in c:
        n = n * 26 + ord(ch) - 64
    return n


def shift_formula(f, delta):
    """إزاحة المراجع النسبية في المعادلة بعدد صفوف (المراجع المطلقة $5 والنصوص بين علامتي تنصيص لا تتغير)"""
    if not delta:
        return f
    parts = re.split(r'("(?:[^"]|"")*")', f)
    for i in range(0, len(parts), 2):
        parts[i] = _REF.sub(lambda m: m.group(0) if m.group(3) else '%s%s%s%d' % (m.group(1), m.group(2), m.group(3), int(m.group(4)) + delta), parts[i])
    return ''.join(parts)


def _serial(v):
    if isinstance(v, datetime.datetime):
        return (v - _EPOCH).total_seconds() / 86400.0
    return float((datetime.datetime(v.year, v.month, v.day) - _EPOCH).days)


def _value_cell(ref, style, v):
    s = ' s="%s"' % style if style else ''
    if v is None or v == '':
        return '<c r="%s"%s/>' % (ref, s) if style else ''
    if isinstance(v, (datetime.date, datetime.datetime)):
        return '<c r="%s"%s><v>%r</v></c>' % (ref, s, _serial(v))
    if isinstance(v, bool):
        v = 'Yes' if v else 'No'
    if isinstance(v, (int, float)):
        return '<c r="%s"%s><v>%s</v></c>' % (ref, s, repr(float(v)) if isinstance(v, float) else v)
    return '<c r="%s"%s t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (ref, s, escape(_BAD.sub('', str(v))))


def _pattern(row_xml, row_no):
    """{العمود: (النمط، المعادلة أو None، سمات المعادلة)} من صف النمط"""
    out = {}
    for m in _CELL.finditer(row_xml or ''):
        col, attrs, inner = m.group(1), m.group(3), m.group(4) or ''
        st = re.search(r'\bs="(\d+)"', attrs)
        fm = re.search(r'<f([^>]*)>(.*?)</f>', inner, re.S)
        ca = ' ca="1"' if fm and 'ca="1"' in fm.group(1) else ''
        out[col] = (st.group(1) if st else '', fm.group(2) if fm else None, ca, 't="str"' in attrs)
    return out


def _gen_rows(pattern, row_attrs, first, last, data, keep=None):
    """يولّد الصفوف first..last: قيمة من البيانات إن وُجدت، وإلا معادلة النمط مُزاحة، وإلا خلية فارغة بتنسيقها"""
    cols = sorted(set(pattern) | {c for r in data for c in r}, key=_colnum)
    out = []
    for i, r in enumerate(range(first, last + 1)):
        d = data[i] if i < len(data) else {}
        cells = []
        kept = (keep or {}).get(r, {})
        for c in sorted(set(cols) | set(kept), key=_colnum):
            ref = '%s%d' % (c, r)
            if c in kept:
                cells.append(kept[c])
                continue
            st, f, ca, isstr = pattern.get(c, ('', None, '', False))
            if c in d:
                cells.append(_value_cell(ref, st, d[c]))
            elif f is not None:
                cells.append('<c r="%s"%s%s><f%s>%s</f></c>' % (ref, ' s="%s"' % st if st else '', ' t="str"' if isstr else '', ca, shift_formula(f, r - first)))
            elif st:
                cells.append('<c r="%s" s="%s"/>' % (ref, st))
        out.append('<row r="%d"%s>%s</row>' % (r, row_attrs, ''.join(cells)))
    return ''.join(out)


def _rebuild(xml, first, last, data, pattern_row=None, keep_extra=False):
    sd = re.search(r'<sheetData>(.*?)</sheetData>|<sheetData/>', xml, re.S)
    body = sd.group(1) or ''
    rows = {int(m.group(1)): m for m in _ROW.finditer(body)}
    pr = pattern_row or first
    pm = rows.get(pr)
    pattern = _pattern(pm.group(3) if pm else '', pr)
    attrs = re.sub(r'\s*spans="[^"]*"', '', pm.group(2)) if pm else ''
    keep = {}
    if keep_extra:   # لوحة Dashboard: خلايا روابط التنقل والتعريفات في أعمدة غير أعمدة المعادلات
        for rn, m in rows.items():
            if first <= rn:
                for c in _CELL.finditer(m.group(3) or ''):
                    if c.group(1) not in pattern:
                        keep.setdefault(rn, {})[c.group(1)] = c.group(0)
        last = max(last, max(keep) if keep else last)
    head = ''.join(m.group(0) for rn, m in sorted(rows.items()) if rn < first)
    tail = ''.join(m.group(0) for rn, m in sorted(rows.items()) if rn > last and not keep_extra)
    new = '<sheetData>' + head + _gen_rows(pattern, attrs, first, last, data, keep) + tail + '</sheetData>'
    return xml[:sd.start()] + new + xml[sd.end():], last


def _widen(xml, ends, own=None):
    """تمديد النطاقات 'الورقة'!$A$5:$A$504 إلى آخر صف جديد، ونطاقات الورقة نفسها بلا اسم"""
    for name, (old, new) in ends.items():
        if new == old:
            continue
        q = re.escape("'%s'!" % name)
        xml = re.sub(r"(%s\$?[A-Z]{1,3}\$?\d+:\$?[A-Z]{1,3}\$?)%d(?!\d)" % (q.replace("'", "(?:'|&apos;)"), old), lambda m: m.group(1) + str(new), xml)
    if own and own[1] != own[0]:
        old, new = own
        xml = re.sub(r'(?<![!\w$\'])(\$?[A-Z]{1,3}\$?\d+:\$?[A-Z]{1,3}\$?)%d(?!\d)' % old, lambda m: m.group(1) + str(new), xml)
        if new > 1000:
            xml = re.sub(r'(?<![!\w$\'])([A-Z]{1,3}5:[A-Z]{1,3})1000(?!\d)', lambda m: m.group(1) + str(new), xml)
    return xml


def build(data, n_dash=0):
    """data: {register|daily|parts|pm|wo: [{'A': قيمة, 'B': …}, …]} ← bytes لملف xlsx"""
    zi = zipfile.ZipFile(TEMPLATE)
    files = {n: zi.read(n) for n in zi.namelist()}
    infos = {n: zi.getinfo(n) for n in zi.namelist()}
    ends = {}
    for k, (path, name, old) in SHEETS.items():
        rows = data.get(k) or []
        ends[name] = (old, max(old, FIRST - 1 + len(rows) + 20))
    out = {}
    for k, (path, name, old) in SHEETS.items():
        xml = files[path].decode('utf-8')
        new_last = ends[name][1]
        xml, _ = _rebuild(xml, FIRST, new_last, data.get(k) or [])
        xml = re.sub(r'<dimension ref="A1:([A-Z]+)\d+"/>', lambda m: '<dimension ref="A1:%s%d"/>' % (m.group(1), new_last), xml)
        xml = re.sub(r'(<autoFilter ref="A4:[A-Z]+)\d+"', lambda m: '%s%d"' % (m.group(1), new_last), xml)
        out[path] = _widen(xml, ends, (old, new_last))
    # لوحة Dashboard: صف لكل آلية (القالب فيه 20 صفاً)
    dx = files[DASH].decode('utf-8')
    last = max(DASH_LAST, DASH_FIRST - 1 + n_dash)
    dx, last = _rebuild(dx, DASH_FIRST, last, [], keep_extra=True)
    dx = re.sub(r'<dimension ref="A1:([A-Z]+)\d+"/>', lambda m: '<dimension ref="A1:%s%d"/>' % (m.group(1), last), dx)
    out[DASH] = _widen(dx, ends)
    wb = files['xl/workbook.xml'].decode('utf-8')
    wb = _widen(wb, ends)
    wb = re.sub(r'<calcPr[^>]*/>', '<calcPr calcId="191029" fullCalcOnLoad="1"/>', wb)
    out['xl/workbook.xml'] = wb
    # تُحذف سلسلة الحساب القديمة فيعيد Excel بناءها ويحسب كل المعادلات عند الفتح
    files.pop('xl/calcChain.xml', None)
    out['xl/_rels/workbook.xml.rels'] = re.sub(r'<Relationship [^>]*calcChain[^>]*/>', '', files['xl/_rels/workbook.xml.rels'].decode('utf-8'))
    out['[Content_Types].xml'] = re.sub(r'<Override [^>]*calcChain[^>]*/>', '', files['[Content_Types].xml'].decode('utf-8'))
    for n in list(out):   # لا قيم محفوظة مسبقاً للمعادلات: كل برنامج (Excel أو LibreOffice) يحسبها من جديد عند الفتح
        if n.startswith('xl/worksheets/'):
            out[n] = re.sub(r'(<f[^>]*>.*?</f>|<f[^>]*/>)(?:<v>[^<]*</v>|<v/>)', r'\1', out[n])
    buf = io.BytesIO()
    zo = zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED)
    for n in zi.namelist():
        if n not in files:
            continue
        b = out[n].encode('utf-8') if n in out else files[n]
        zi2 = zipfile.ZipInfo(n, date_time=infos[n].date_time)
        zi2.compress_type = zipfile.ZIP_DEFLATED
        zo.writestr(zi2, b)
    zo.close()
    return buf.getvalue()


# ================================================================ تعبئة البيانات من النظام
STATUS_EN = {'عاملة': 'Operating', 'متوقفة للصيانة': 'Under Maintenance', 'معطلة': 'Under Maintenance', 'خارج الخدمة': 'Retired'}
CRIT_EN = {'critical': 'Critical', 'high': 'High', 'medium': 'Medium', 'low': 'Low'}
CAT_EN = {'engine': 'Engine', 'transmission': 'Transmission', 'hydraulic': 'Hydraulic', 'electrical': 'Electrical', 'brakes': 'Brakes',
          'tyres': 'Tyres / Undercarriage', 'cooling': 'Cooling', 'structure': 'Structure', 'other': 'Other'}
WO_EN = {'open': 'In Progress', 'in_progress': 'In Progress', 'on_hold': 'On Hold', 'done': 'Completed', 'cancelled': 'Cancelled'}
COMP_EN = {'good': 'Good', 'monitor': 'Monitor', 'due': 'Due for Replacement', 'failed': 'Failed'}


def _d(s):
    try:
        return datetime.date.fromisoformat(s[:10]) if s else None
    except ValueError:
        return None


def _dt(s):
    try:
        return datetime.datetime.fromisoformat(s.replace('T', ' ')[:16]) if s else None
    except ValueError:
        return None


def export(conn, q, costs=True):
    from . import fleet, pm
    from .db import all_rows, one
    f, t = fleet._period(q)
    site = (q.get('site') or '').strip()
    reg = fleet.register(conn, {'site': site})
    data = {'register': [], 'daily': [], 'parts': [], 'pm': [], 'wo': []}
    for m in reg:
        data['register'].append({'A': m['code'], 'B': m['type'], 'C': m['make'], 'D': m['model'], 'E': m['serial_no'], 'F': m['site'], 'G': m['owner'],
                                 'H': _d(m['commission_date']), 'I': m['hour_meter'], 'J': _d(m['meter_date']), 'K': m['sched_day'],
                                 'L': CRIT_EN.get(m['criticality'], ''), 'M': STATUS_EN.get(m['status'], 'Available'), 'N': m['notes']})
    p = [f, t]
    w = 'o.date>=? AND o.date<=?'
    if site:
        w += ' AND o.site=?'
        p.append(site)
    users = {u['id']: u['full_name'] or u['username'] for u in all_rows(conn, 'SELECT id, username, full_name FROM users')}
    for o in all_rows(conn, 'SELECT o.*, m.code FROM fleet_ops o JOIN machines m ON m.id=o.machine_id WHERE %s ORDER BY o.date, o.shift, m.code' % w, p):
        cfg = fleet.site_config(conn, o['site'])
        sh = next((s for s in cfg['shifts'] if s['no'] == o['shift']), None)
        note = o['reason'] or ''
        if o['pm_hours']:
            note = ('PM %gh' % o['pm_hours']) + (' | ' + note if note else '')
        if o['down_kind'] and o['down_hours']:
            note = '[%s] %s' % (fleet.DOWN_KINDS.get(o['down_kind'], o['down_kind']), note)
        data['daily'].append({'A': _d(o['date']), 'B': o['code'], 'D': 'Shift %d%s' % (o['shift'], ' (%s)' % sh['span'] if sh else ''),
                              'E': o['open_meter'], 'F': o['close_meter'], 'H': round(max(0.0, o['sched_hours'] - o['pm_hours']), 4),
                              'I': o['down_hours'], 'M': note, 'N': users.get(o['user_id'], '')})
    for c in fleet.components(conn, {'site': site}):
        if c['installed_hm'] is None and not c['life_hours']:
            continue
        data['parts'].append({'A': c['code'], 'C': c['name'], 'E': c['part_serial'], 'G': c['installed_hm'], 'H': c['hour_meter'],
                              'J': c['life_hours'], 'L': COMP_EN.get(c['state'], ''), 'M': _d(c['last_date']), 'N': c['supplier'],
                              'O': c['last_cost'] if c['last_cost'] and costs else None})
    mids = [m['id'] for m in reg]
    for m in reg:
        mm = one(conn, 'SELECT id, code, type, model, plate_no, hour_meter FROM machines WHERE id=?', (m['id'],))
        d = pm.machine_due(conn, mm)
        oil = one(conn, "SELECT SUM(CASE WHEN kind='topup' THEN liters ELSE 0 END) AS added, SUM(CASE WHEN kind<>'topup' THEN liters ELSE 0 END) AS changed "
                        "FROM lube_entries WHERE status='active' AND machine_id=? AND date>=? AND date<=?", (m['id'], f, t)) or {}
        grades = '، '.join(r['name'] for r in all_rows(conn, "SELECT DISTINCT fl.name FROM lube_entries e JOIN fluids fl ON fl.id=e.fluid_id "
                                                             "WHERE e.status='active' AND e.machine_id=? AND e.date>=? AND e.date<=? AND e.kind<>'topup'", (m['id'], f, t)))
        smp = one(conn, 'SELECT date, lab_no, status, compartment FROM oil_samples WHERE machine_id=? ORDER BY date DESC, id DESC LIMIT 1', (m['id'],))
        for s in all_rows(conn, "SELECT * FROM pm_services WHERE machine_id=? AND status='active' AND date>=? AND date<=? ORDER BY date", (m['id'], f, t)):
            data['pm'].append({'A': s['no'], 'B': m['code'], 'D': 'Preventive', 'E': 'PM %dh' % s['level'], 'G': s['hour_meter'],
                               'K': _d(s['date']), 'L': s['hour_meter'], 'U': s['technician'], 'V': 'Completed', 'W': _d(s['date']), 'X': s['notes']})
        if not d:
            continue
        months = [p2['months'] for p2 in all_rows(conn, 'SELECT months FROM pm_plans WHERE machine_id=? AND active=1 AND months>0', (m['id'],))]
        data['pm'].append({'A': 'PM-%s-%d' % (m['code'], d['next_level']), 'B': m['code'], 'D': 'Preventive', 'E': 'PM %dh' % d['next_level'] + (' / %d months' % min(months) if months else ''),
                           'F': _d(d.get('due_date')), 'G': d['due_at'], 'J': min(d['intervals']), 'K': _d(d['last_date']), 'L': d['last_hm'],
                           'O': oil.get('added') or None, 'P': oil.get('changed') or None, 'Q': grades,
                           'R': _d(smp['date']) if smp else None, 'S': smp['lab_no'] if smp else '', 'T': ('%s — %s' % (smp['compartment'], smp['status'])) if smp else ''})
    del mids
    for x in fleet.list_wo(conn, {'from': f, 'to': t, 'site': site}):
        if x['status'] == 'cancelled':
            continue
        data['wo'].append({'A': x['no'], 'B': _d(x['date_open']), 'C': x['code'], 'E': x['hour_meter'], 'F': 'Shift %d' % x['shift'] if x['shift'] else '',
                           'G': x['description'], 'H': CAT_EN.get(x['category'], x['category']), 'I': CRIT_EN.get(x['severity'], x['severity']),
                           'J': 'Yes' if x['is_down'] else 'No', 'K': _dt(x['down_start']), 'L': _dt(x['down_end']), 'N': x['technician'],
                           'O': x['root_cause'], 'P': x['done_notes'], 'Q': x['parts_text'], 'R': 'Yes' if x['followup'] else 'No',
                           'S': _d(x['followup_date']), 'T': (x['total_cost'] or None) if costs else None, 'U': WO_EN.get(x['status'], ''), 'V': _d(x['date_done']), 'W': x['remarks']})
    name = 'Mining_Fleet_Maintenance_%s%s_%s_%s.xlsx' % (site.replace(' ', '-') + '_' if site else '', 'all' if not site else '', f, t)
    return build(data, len(reg)), name.replace('__', '_')
