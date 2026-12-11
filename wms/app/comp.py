"""المكونات الرئيسية (Major Components): أجزاء كل آلية، وسجل أحداث كل جزء (عطل، فك، تركيب، إصلاح، أوفرهول، نقل…)
بعداد الآلية وساعات الجزء ومكان الإصلاح — مع استيراد شيت «Major Component Last Change» وتعليقاته."""
import re

from .core import AppError, audit, int_or_none, need, now_ts, num, r6, req_text, text, today, valid_date
from .db import all_rows, one, scalar

CLASSES = {'dump_truck': 'القلابات', 'wheel_loader': 'اللودرات', 'grader': 'الجريدرات', 'dozer': 'البلدوزرات', 'drill': 'الدريلات',
           'excavator': 'الحفارات', 'generator': 'المولدات', 'other': 'أخرى'}
CLASS_TYPE = {'dump_truck': 'شاحنة قلاب', 'wheel_loader': 'لودر', 'grader': 'جريدر', 'dozer': 'بلدوزر', 'drill': 'دريل',
              'excavator': 'حفار', 'generator': 'مولد', 'other': 'آلية'}
KINDS = {'failure': 'عطل', 'removal': 'فك', 'install': 'تركيب', 'repair': 'إصلاح', 'overhaul': 'أوفرهول', 'midlife': 'أوفرهول نصف عمر',
         'replace': 'استبدال', 'transfer': 'نقل', 'purchase': 'شراء جديد', 'inspection': 'فحص', 'last_change': 'آخر تغيير', 'note': 'ملاحظة'}
CHANGE_KINDS = ('install', 'replace', 'overhaul', 'midlife', 'repair', 'transfer', 'purchase', 'last_change')
VENDORS = [r'الحاي?ا?ك', r'الجرارات(?: الاردنية)?', r'ابو مالك', r'الانطاكي', r'انس شرف', r'Anas Sharaf', r'\bBCM\b', r'\bbcm\b',
           r'خام\s*(?:8|الابيض|36|14|46)', r'عمان', r'زيد القشاش', r'ابو عفيع', r'Hatem Qwasmy', r'حاتم', r'local market', r'السوق المحلي',
           r'From CAT', r'\bCAT\b', r'babel', r'بابل', r'ABO ISSA', r'ابو عيسى', r'مشاغلنا', r'مشغل الافرهول', r'الورشة', r'سائد محمود ذيب',
           r'هاني الحايك', r'Amman', r'Ore\s*8', r'المخرطه', r'الحرة']


def _class_of_sheet(name):
    n = (name or '').lower()
    for k, keys in (('dump_truck', ('dump', 'truck', 'قلاب', 'دنبر')), ('wheel_loader', ('loader', 'لودر')), ('grader', ('grader', 'جريدر')),
                    ('dozer', ('dozer', 'بلدوزر')), ('drill', ('drill', 'دريل')), ('excavator', ('excavat', 'حفار')), ('generator', ('generat', 'مولد'))):
        if any(x in n for x in keys):
            return k
    return 'other'


def guess_class(m):
    t = '%s %s' % (m.get('type') or '', m.get('model') or '')
    for k, keys in (('dump_truck', ('قلاب', '777', '775', '773', '771', '769', '770')), ('wheel_loader', ('لودر', '992', '966', '988', '980')),
                    ('grader', ('جريدر', '16M', '16H', '140H', '14M')), ('dozer', ('بلدوزر', 'D9', 'D10', 'D8')), ('drill', ('دريل', 'DM45', 'MD6200')),
                    ('excavator', ('حفار', '6030', '390', '349')), ('generator', ('مولد',))):
        if any(x in t for x in keys):
            return k
    return ''


# ================================================================ الأجزاء
def _machine(conn, mid):
    m = one(conn, 'SELECT * FROM machines WHERE id=?', (mid,))
    if not m:
        raise AppError('الآلية غير موجودة', 404)
    return m


def ensure_components(conn, mid, cls):
    """تجهيز أجزاء الآلية من قائمة فئتها إذا لم تكن مجهّزة"""
    if scalar(conn, 'SELECT COUNT(*) FROM machine_components WHERE machine_id=?', (mid,)):
        return
    for t in all_rows(conn, 'SELECT name, sort FROM comp_templates WHERE equip_class=? ORDER BY sort, id', (cls,)):
        conn.execute('INSERT INTO machine_components(machine_id, name, sort, serial_no, hidden) VALUES (?,?,?,?,0)', (mid, t['name'], t['sort'], ''))


def set_class(conn, user, mid, cls):
    need(user, 'machines_manage')
    if cls not in CLASSES:
        raise AppError('فئة الآلية غير صحيحة')
    _machine(conn, mid)
    conn.execute('UPDATE machines SET equip_class=? WHERE id=?', (cls, mid))
    ensure_components(conn, mid, cls)
    return {'id': mid}


def templates(conn, cls):
    return all_rows(conn, 'SELECT id, name, sort FROM comp_templates WHERE equip_class=? ORDER BY sort, id', (cls,))


def add_part(conn, user, cls, name, machine_id=None):
    """إضافة جزء: لكل آليات الفئة (ولقائمتها) أو لآلية واحدة فقط"""
    need(user, 'machines_manage')
    name = req_text(name, 'اسم الجزء', 80)
    if machine_id:
        _machine(conn, machine_id)
        if one(conn, 'SELECT id FROM machine_components WHERE machine_id=? AND name=? AND hidden=0', (machine_id, name)):
            raise AppError('الجزء "%s" موجود في هذه الآلية' % name)
        hid = one(conn, 'SELECT id FROM machine_components WHERE machine_id=? AND name=?', (machine_id, name))
        if hid:
            conn.execute('UPDATE machine_components SET hidden=0 WHERE id=?', (hid['id'],))
        else:
            srt = (scalar(conn, 'SELECT MAX(sort) FROM machine_components WHERE machine_id=?', (machine_id,)) or 0) + 1
            conn.execute('INSERT INTO machine_components(machine_id, name, sort, serial_no, hidden) VALUES (?,?,?,?,0)', (machine_id, name, srt, ''))
        audit(conn, user, 'create', 'component', machine_id, name)
        return {'ok': True}
    if cls not in CLASSES:
        raise AppError('فئة الآلية غير صحيحة')
    if one(conn, 'SELECT id FROM comp_templates WHERE equip_class=? AND name=?', (cls, name)):
        raise AppError('الجزء "%s" موجود في قائمة %s' % (name, CLASSES[cls]))
    srt = (scalar(conn, 'SELECT MAX(sort) FROM comp_templates WHERE equip_class=?', (cls,)) or 0) + 1
    conn.execute('INSERT INTO comp_templates(equip_class, name, sort) VALUES (?,?,?)', (cls, name, srt))
    for m in all_rows(conn, 'SELECT id FROM machines WHERE equip_class=?', (cls,)):
        hid = one(conn, 'SELECT id FROM machine_components WHERE machine_id=? AND name=?', (m['id'], name))
        if hid:
            conn.execute('UPDATE machine_components SET hidden=0 WHERE id=?', (hid['id'],))
        else:
            conn.execute('INSERT INTO machine_components(machine_id, name, sort, serial_no, hidden) VALUES (?,?,?,?,0)', (m['id'], name, srt, ''))
    audit(conn, user, 'create', 'comp_template', None, '%s: %s' % (CLASSES[cls], name))
    return {'ok': True}


def remove_part(conn, user, cls, name, machine_id=None):
    """حذف جزء من الفئة أو من آلية: الأجزاء التي لها سجل تُخفى ولا يضيع تاريخها"""
    need(user, 'machines_manage')
    name = req_text(name, 'اسم الجزء', 80)
    where = 'machine_id=?' if machine_id else 'machine_id IN (SELECT id FROM machines WHERE equip_class=?)'
    arg = machine_id if machine_id else cls
    for c in all_rows(conn, 'SELECT id FROM machine_components WHERE %s AND name=?' % where, (arg, name)):
        if scalar(conn, 'SELECT COUNT(*) FROM comp_events WHERE component_id=?', (c['id'],)):
            conn.execute('UPDATE machine_components SET hidden=1 WHERE id=?', (c['id'],))
        else:
            conn.execute('DELETE FROM machine_components WHERE id=?', (c['id'],))
    if not machine_id:
        conn.execute('DELETE FROM comp_templates WHERE equip_class=? AND name=?', (cls, name))
    audit(conn, user, 'delete', 'component', machine_id, name)
    return {'ok': True}


def rename_part(conn, user, cls, old, new):
    need(user, 'machines_manage')
    old, new = req_text(old, 'الاسم الحالي', 80), req_text(new, 'الاسم الجديد', 80)
    conn.execute('UPDATE comp_templates SET name=? WHERE equip_class=? AND name=?', (new, cls, old))
    conn.execute('UPDATE machine_components SET name=? WHERE name=? AND machine_id IN (SELECT id FROM machines WHERE equip_class=?)', (new, old, cls))
    audit(conn, user, 'update', 'comp_template', None, '%s → %s' % (old, new))
    return {'ok': True}


# ================================================================ المصفوفة (نفس شكل الشيت)
def matrix(conn, cls):
    if cls not in CLASSES:
        raise AppError('فئة الآلية غير صحيحة')
    machines = all_rows(conn, 'SELECT id, code, type, model, serial_no, engine_serial, year, hour_meter, meter_replaced, site FROM machines '
                              'WHERE equip_class=? AND active=1 ORDER BY code', (cls,))
    names = [t['name'] for t in templates(conn, cls)]
    comps = all_rows(conn, 'SELECT c.*, (SELECT COUNT(*) FROM comp_events e WHERE e.component_id=c.id) AS events FROM machine_components c '
                           'JOIN machines m ON m.id=c.machine_id WHERE m.equip_class=? AND m.active=1 AND c.hidden=0', (cls,))
    last = {}
    for e in all_rows(conn, 'SELECT e.* FROM comp_events e JOIN machine_components c ON c.id=e.component_id JOIN machines m ON m.id=c.machine_id '
                            "WHERE m.equip_class=? AND e.kind NOT IN ('note', 'inspection') ORDER BY e.component_id, COALESCE(NULLIF(e.date,''),'0000'), e.machine_hm, e.id", (cls,)):
        last[e['component_id']] = e
    for n in sorted({c['name'] for c in comps} - set(names)):
        names.append(n)
    cells = {}
    for c in comps:
        e = last.get(c['id'])
        cells['%d|%s' % (c['machine_id'], c['name'])] = {'id': c['id'], 'events': c['events'], 'serial_no': c['serial_no'],
                                                          'hm': e['machine_hm'] if e else None, 'date': e['date'] if e else '',
                                                          'kind': e['kind'] if e else '', 'vendor': e['vendor'] if e else '',
                                                          'meter_note': e['meter_note'] if e else ''}
    return {'class': cls, 'machines': machines, 'part_names': names, 'cells': cells}


def classes_summary(conn):
    rows = {r['equip_class'] or '': r['n'] for r in all_rows(conn, 'SELECT equip_class, COUNT(*) AS n FROM machines WHERE active=1 GROUP BY equip_class')}
    out = [{'key': k, 'label': v, 'machines': rows.get(k, 0)} for k, v in CLASSES.items()]
    unc = all_rows(conn, "SELECT id, code, type, model FROM machines WHERE active=1 AND COALESCE(equip_class,'')='' ORDER BY code")
    for m in unc:
        m['guess'] = guess_class(m)
    return {'classes': out, 'unclassified': unc}


# ================================================================ سجل الجزء
def component(conn, cid):
    c = one(conn, 'SELECT c.*, m.code, m.type, m.model, m.hour_meter, m.meter_replaced, m.equip_class FROM machine_components c '
                  'JOIN machines m ON m.id=c.machine_id WHERE c.id=?', (cid,))
    if not c:
        raise AppError('الجزء غير موجود', 404)
    ev = all_rows(conn, 'SELECT e.*, u.full_name AS created_by_name, s.name AS supplier FROM comp_events e LEFT JOIN users u ON u.id=e.created_by '
                        "LEFT JOIN suppliers s ON s.id=e.supplier_id WHERE e.component_id=? ORDER BY COALESCE(NULLIF(e.date,''),'0000'), e.machine_hm, e.id", (cid,))
    prev = last_change = None
    for e in ev:
        e['kind_label'] = KINDS.get(e['kind'], e['kind'])
        e['hours_since_prev'] = r6(e['machine_hm'] - prev) if prev is not None and e['machine_hm'] is not None and e['machine_hm'] >= prev else None
        if e['machine_hm'] is not None:
            prev = e['machine_hm']
            if e['kind'] in CHANGE_KINDS:
                last_change = e['machine_hm']
    c['events'] = list(reversed(ev))
    c['hours_since_change'] = r6(c['hour_meter'] - last_change) if last_change is not None and (c['hour_meter'] or 0) >= last_change and not c['meter_replaced'] else None
    c['class_label'] = CLASSES.get(c['equip_class'] or 'other', '')
    return c


def _event_payload(conn, data):
    kind = text(data.get('kind')) or 'repair'
    if kind not in KINDS:
        raise AppError('نوع الحدث غير صحيح')
    sid = int_or_none(data.get('supplier_id'))
    vendor = text(data.get('vendor'), 120)
    if sid:
        s = one(conn, 'SELECT name FROM suppliers WHERE id=?', (sid,))
        if not s:
            raise AppError('جهة الإصلاح غير موجودة')
        vendor = vendor or s['name']
    desc = text(data.get('description'), 3000)
    if not desc and kind not in ('install', 'removal', 'last_change'):
        raise AppError('اكتب وصف ما تم')
    return {'date': valid_date(data.get('date'), 'التاريخ', allow_empty=True) or '', 'machine_hm': num(data.get('machine_hm'), 'عداد الآلية', allow_none=True, min_value=0),
            'kind': kind, 'description': desc, 'cause': text(data.get('cause'), 300), 'vendor': vendor, 'supplier_id': sid,
            'from_to': text(data.get('from_to'), 150), 'cost': r6(num(data.get('cost') or 0, 'الكلفة', min_value=0)),
            'downtime_hours': num(data.get('downtime_hours'), 'ساعات التوقف', allow_none=True, min_value=0), 'invoice_no': text(data.get('invoice_no'), 60),
            'meter_note': text(data.get('meter_note'), 80), 'status': text(data.get('status'), 60), 'part_serial': text(data.get('part_serial'), 60)}


def add_event(conn, user, cid, data):
    need(user, 'machines_manage', 'wo_manage', 'units_manage')
    c = one(conn, 'SELECT * FROM machine_components WHERE id=?', (cid,))
    if not c:
        raise AppError('الجزء غير موجود', 404)
    p = _event_payload(conn, data)
    cur = conn.execute('INSERT INTO comp_events(component_id, machine_id, date, machine_hm, kind, description, cause, vendor, supplier_id, from_to, cost, '
                       'downtime_hours, invoice_no, meter_note, status, part_serial, source, raw, created_by, created_at) '
                       "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'manual','',?,?)",
                       (cid, c['machine_id'], p['date'], p['machine_hm'], p['kind'], p['description'], p['cause'], p['vendor'], p['supplier_id'],
                        p['from_to'], p['cost'], p['downtime_hours'], p['invoice_no'], p['meter_note'], p['status'], p['part_serial'], user['id'], now_ts()))
    if p['part_serial'] and p['kind'] in ('install', 'replace', 'purchase', 'transfer'):
        conn.execute('UPDATE machine_components SET serial_no=? WHERE id=?', (p['part_serial'], cid))
    if p['machine_hm']:
        conn.execute('UPDATE machines SET hour_meter=? WHERE id=? AND hour_meter < ? AND meter_replaced=0', (p['machine_hm'], c['machine_id'], p['machine_hm']))
    audit(conn, user, 'create', 'comp_event', cur.lastrowid, '%s — %s' % (c['name'], KINDS[p['kind']]))
    return {'id': cur.lastrowid}


def update_event(conn, user, eid, data):
    need(user, 'machines_manage', 'wo_manage', 'units_manage')
    e = one(conn, 'SELECT * FROM comp_events WHERE id=?', (eid,))
    if not e:
        raise AppError('الحدث غير موجود', 404)
    p = _event_payload(conn, data)
    conn.execute('UPDATE comp_events SET date=?, machine_hm=?, kind=?, description=?, cause=?, vendor=?, supplier_id=?, from_to=?, cost=?, downtime_hours=?, '
                 'invoice_no=?, meter_note=?, status=?, part_serial=? WHERE id=?',
                 (p['date'], p['machine_hm'], p['kind'], p['description'], p['cause'], p['vendor'], p['supplier_id'], p['from_to'], p['cost'],
                  p['downtime_hours'], p['invoice_no'], p['meter_note'], p['status'], p['part_serial'], eid))
    audit(conn, user, 'update', 'comp_event', eid, KINDS[p['kind']])
    return {'id': eid}


def delete_event(conn, user, eid):
    need(user, 'machines_manage')
    if not one(conn, 'SELECT id FROM comp_events WHERE id=?', (eid,)):
        raise AppError('الحدث غير موجود', 404)
    conn.execute('DELETE FROM comp_events WHERE id=?', (eid,))
    audit(conn, user, 'delete', 'comp_event', eid, '')
    return {'id': eid}


def set_serial(conn, user, cid, serial):
    need(user, 'machines_manage', 'wo_manage', 'units_manage')
    conn.execute('UPDATE machine_components SET serial_no=? WHERE id=?', (text(serial, 60), cid))
    return {'id': cid}


def analysis(conn, cls):
    """لكل جزء في الفئة: عدد الأحداث، الأعطال، متوسط الساعات بين التغييرات، والجهات الأكثر تنفيذاً"""
    out = {}
    rows = all_rows(conn, 'SELECT c.id, c.name, e.kind, e.machine_hm, e.vendor, e.cost, e.date FROM machine_components c JOIN machines m ON m.id=c.machine_id '
                          "JOIN comp_events e ON e.component_id=c.id WHERE m.equip_class=? ORDER BY c.id, COALESCE(NULLIF(e.date,''),'0000'), e.machine_hm, e.id", (cls,))
    last_hm = {}
    for r in rows:
        a = out.setdefault(r['name'], {'name': r['name'], 'events': 0, 'failures': 0, 'overhauls': 0, 'cost': 0.0, 'gaps': [], 'vendors': {}})
        a['events'] += 1
        a['failures'] += r['kind'] == 'failure'
        a['overhauls'] += r['kind'] in ('overhaul', 'midlife')
        a['cost'] += r['cost'] or 0
        if r['vendor']:
            a['vendors'][r['vendor']] = a['vendors'].get(r['vendor'], 0) + 1
        if r['kind'] in CHANGE_KINDS and r['machine_hm'] is not None:
            p = last_hm.get(r['id'])
            if p is not None and r['machine_hm'] - p > 50:
                a['gaps'].append(r['machine_hm'] - p)
            last_hm[r['id']] = r['machine_hm']
    res = []
    for a in out.values():
        a['avg_hours_between'] = round(sum(a['gaps']) / len(a['gaps'])) if a['gaps'] else None
        a['samples'] = len(a['gaps'])
        a['top_vendors'] = '، '.join('%s (%d)' % kv for kv in sorted(a['vendors'].items(), key=lambda kv: -kv[1])[:3])
        a['cost'] = r6(a['cost'])
        del a['gaps'], a['vendors']
        res.append(a)
    res.sort(key=lambda a: -a['events'])
    return res


# ================================================================ استيراد الشيت
DATE_RX = re.compile(r'(\d{1,2})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(\d{4})')
HM_RX = [re.compile(r'عداد\s*(?:ساعة\s*)?(\d{2,6})'), re.compile(r'(\d{2,6})\s*عداد'), re.compile(r'على عداد\s*(\d{2,6})')]
AUTHOR_RX = re.compile(r'^\s*(arkan|mahir|skc|ARKAN|MAHIR|SKC)\s*:?\s*$', re.I)
SEP_RX = re.compile(r'^\s*[-–_=]{3,}\s*$')


def _num(v):
    """قيمة خلية: رقم، أو رقم بنجمة (عداد مستبدل)"""
    if isinstance(v, (int, float)):
        return float(v), False
    s = str(v or '').strip().replace('’', '').replace(',', '')
    m = re.match(r'^(\d+(?:\.\d+)?)\s*(\*)?$', s)
    if not m:
        return None, False
    return float(m.group(1)), bool(m.group(2))


def _kind_of(t):
    s = t.replace('ة', 'ه')
    if any(x in s for x in ('بحاجه', 'توقف', 'NEED REPAIR', 'need repair', 'عطل')):
        return 'failure'
    for k, keys in (('midlife', ('midlife', 'نصف عمر')), ('overhaul', ('افرهول', 'أوفرهول', 'اوفرهول', 'overhaul')),
                    ('failure', ('رايش', 'تنفيخ', 'ضعف', 'اهتراء', 'كسر', 'هبوط')),
                    ('transfer', ('نقل', 'من دنبر', 'TO W.L', 'From W.L', 'FROM W.L', 'To W.L', 'من الحره')),
                    ('removal', ('فك', 'تنزيل', 'تنزل', 'ارسال', 'Send', 'send')),
                    ('replace', ('تبديل', 'استبدال', 'ابدال', 'غيار')), ('repair', ('اصلاح', 'تصليح', 'مصلح', 'صيانه')),
                    ('purchase', ('شراء', 'جديد')), ('install', ('تركيب', 'تلاكيب', 'ترطيب', 'تم احضار', 'احضار'))):
        if any(x in s for x in keys):
            return k
    return 'note'


def _vendor_of(t):
    for rx in VENDORS:
        m = re.search(rx, t, re.I)
        if m:
            return m.group(0).strip()
    return ''


def _from_to(t):
    m = re.search(r'((?:من|الى|إلى|TO|To|FROM|From)\s+(?:دنبر|W\.?\s*L|خام|ال?حر[ةه]|bcm|BCM|Ore)\s*[\w\-.]*(?:\s*[\w\-]+)?)', t)
    return m.group(1).strip() if m else ''


def parse_comment(txt):
    """تعليق Excel ← أحداث: يُقسم عند الخطوط الفاصلة وأسماء الكُتّاب، ويُستخرج من كل جزء التاريخ والعداد والنوع والجهة"""
    lines = [ln.strip() for ln in (txt or '').replace('\r', '').split('\n')]
    segs, cur = [], []
    for ln in lines:
        if SEP_RX.match(ln) or AUTHOR_RX.match(ln):
            if cur:
                segs.append(cur)
            cur = []
            continue
        if ln:
            cur.append(ln)
    if cur:
        segs.append(cur)
    out = []
    for seg in segs:
        # حدث جديد عند كل سطر فيه تاريخ إذا كان للحدث الحالي تاريخ؛ السطر الذي فيه «بتاريخ» بلا تاريخ يُكمل بالسطر التالي
        groups, cur, has_date = [], [], False
        for ln in seg:
            d = bool(DATE_RX.search(ln))
            if d and has_date and cur and not cur[-1].rstrip().endswith(('بتاريخ', 'تاريخ')):
                groups.append(cur)
                cur, has_date = [], False
            cur.append(ln)
            has_date = has_date or d
        if cur:
            groups.append(cur)
        chunks = [' '.join(g).strip(' /') for g in groups]
        for ch in chunks:
            if not ch or len(ch) < 3:
                continue
            ch = ch.strip(' /')
            dm = DATE_RX.search(ch)
            date = ''
            if dm:
                d, mo, y = int(dm.group(1)), int(dm.group(2)), int(dm.group(3))
                if 1 <= mo <= 12 and 1 <= d <= 31 and 1980 <= y <= 2100:
                    date = '%04d-%02d-%02d' % (y, mo, d)
            hm = None
            for rx in HM_RX:
                mm = rx.search(ch)
                if mm:
                    hm = float(mm.group(1))
                    break
            if hm is None:
                alone = [float(x) for x in re.findall(r'(?<![\d/\-.])(\d{3,6})(?![\d/\-.])', ch) if not (1980 <= int(x) <= 2100)]
                if len(alone) == 1 and len(ch) < 60:
                    hm = alone[0]
            sm = re.search(r'(?<![A-Za-z0-9])([0-9A-Z]{3}\d{5})(?![A-Za-z0-9])', ch)
            out.append({'date': date, 'machine_hm': hm, 'kind': _kind_of(ch), 'vendor': _vendor_of(ch), 'from_to': _from_to(ch), 'part_serial': sm.group(1) if sm else '',
                        'description': ch[:3000], 'meter_note': 'عداد متعطل' if 'متعطل' in ch else ('عداد جديد' if 'عداد جديد' in ch else '')})
    return out


FLEET_RX = re.compile(r'^[A-Za-z]{1,4}\s*-?\s*\d{1,4}$')


def parse_workbook(sheets):
    """أوراق الشيت ← آليات وأجزاء وأحداث (بدون حفظ)"""
    result = []
    for sh in sheets:
        rows, comments = sh['rows'], sh['comments']
        cls = _class_of_sheet(sh['name'])
        lab = lambda r: str(rows[r][0] if rows[r] else '').strip().rstrip(':').strip().lower()
        idx = {}
        for r in range(min(len(rows), 15)):
            l = lab(r)
            for key, names in (('model', ('model',)), ('id', ('id no.', 'id no')), ('sn', ('s/n.', 's/n')), ('se', ('s/e.', 's/e')),
                               ('year', ('manufacturing year',)), ('smu', ('sum', 'smu'))):
                if l in names and key not in idx:
                    idx[key] = r
        if 'model' not in idx or 'smu' not in idx:
            continue
        first_part = idx['smu'] + 1
        width = max(len(r) for r in rows) if rows else 0
        get = lambda r, c: rows[r][c] if r is not None and r < len(rows) and c < len(rows[r]) else ''
        mcols = [c for c in range(1, width) if str(get(idx['model'], c)).strip()]
        parts = []
        for r in range(first_part, len(rows)):
            name = re.sub(r'\s+', ' ', str(get(r, 0)).strip())
            if name and not name.startswith('*'):
                parts.append((r, name))
        machines = []
        for i, c in enumerate(mcols):
            nxt = mcols[i + 1] if i + 1 < len(mcols) else width
            note_col = c + 1 if c + 1 < nxt else None
            idv, snv = str(get(idx.get('id'), c)).strip(), str(get(idx.get('sn'), c)).strip()
            if FLEET_RX.match(idv) and not FLEET_RX.match(snv):
                code, serial = idv, snv
            elif FLEET_RX.match(snv) and not FLEET_RX.match(idv):
                code, serial = snv, idv
            else:
                code, serial = idv or snv, snv if idv else ''
            model = str(get(idx['model'], c)).strip()
            if cls == 'generator':
                code, serial = ('GEN-' + (snv or model)).replace(' ', ''), snv
            code = re.sub(r'\s+', '', code.upper())
            smu, star = _num(get(idx['smu'], c))
            yr, _ = _num(get(idx.get('year'), c))
            m = {'code': code, 'model': model, 'serial_no': serial.upper(), 'engine_serial': str(get(idx.get('se'), c)).strip().replace('\n', ' / '),
                 'year': int(yr) if yr else None, 'hour_meter': smu, 'meter_replaced': star, 'class': cls, 'parts': []}
            for r, name in parts:
                v, vstar = _num(get(r, c))
                note = str(get(r, note_col)).strip() if note_col is not None else ''
                raw_v = str(get(r, c)).strip()
                cm = comments.get((r, c)) or ''
                if note_col is not None and comments.get((r, note_col)):
                    cm = (cm + '\n----\n' + comments[(r, note_col)]).strip()
                events = parse_comment(cm) if cm else []
                if v is not None or note:
                    if not any(e['machine_hm'] == v for e in events if v is not None) or note:
                        k = _kind_of(note) if note else 'last_change'
                        events.append({'date': '', 'machine_hm': v, 'kind': k if k != 'note' else 'last_change', 'vendor': _vendor_of(note) or (note if k == 'note' else ''),
                                       'from_to': _from_to(note), 'status': 'يحتاج إصلاح' if 'need repair' in note.lower() else '',
                                       'description': ('آخر تغيير حسب الشيت' + (': ' + note if note else '')), 'meter_note': 'عداد مستبدل' if vstar else ''})
                elif raw_v and v is None:
                    events.append({'date': '', 'machine_hm': None, 'kind': 'note', 'vendor': '', 'from_to': '', 'description': raw_v, 'meter_note': ''})
                m['parts'].append({'name': name, 'events': events, 'raw': cm})
            machines.append(m)
        result.append({'sheet': sh['name'].strip(), 'class': cls, 'parts': [n for _, n in parts], 'machines': machines})
    # أرقام أسطول مكررة: تُميَّز بالموديل
    seen = {}
    for s in result:
        for m in s['machines']:
            seen.setdefault(m['code'], []).append(m)
    for code, ms in seen.items():
        if len(ms) > 1:
            for m in ms[1:]:
                m['code'] = '%s-%s' % (code, re.sub(r'\s+', '', m['model'] or 'B'))
                m['renamed_from'] = code
    return result


def import_preview(conn, sheets):
    res = parse_workbook(sheets)
    summ = []
    for s in res:
        new = upd = ev = 0
        seen = set()
        for m in s['machines']:
            ex = _find_machine(conn, m)
            if ex and ex['id'] in seen:
                ex = None
            if ex:
                seen.add(ex['id'])
            new += not ex
            upd += bool(ex)
            ev += sum(len(p['events']) for p in m['parts'])
        summ.append({'sheet': s['sheet'], 'class': s['class'], 'class_label': CLASSES[s['class']], 'parts': len(s['parts']), 'machines': len(s['machines']),
                     'new': new, 'existing': upd, 'events': ev, 'renamed': [m['renamed_from'] + ' ← ' + m['code'] for m in s['machines'] if m.get('renamed_from')],
                     'star': [m['code'] for m in s['machines'] if m['meter_replaced']],
                     'dup_serials': sorted({'%s: %s' % (m['serial_no'], '، '.join(x['code'] for x in s['machines'] if x['serial_no'] == m['serial_no']))
                                            for m in s['machines'] if m['serial_no'] and sum(1 for x in s['machines'] if x['serial_no'] == m['serial_no']) > 1})})
    return {'sheets': summ, 'events': sum(x['events'] for x in summ), 'machines': sum(x['machines'] for x in summ)}


def _find_machine(conn, m):
    if m['serial_no']:
        ex = one(conn, 'SELECT * FROM machines WHERE UPPER(serial_no)=?', (m['serial_no'],))
        if ex:
            return ex
    return one(conn, 'SELECT * FROM machines WHERE code=?', (m['code'],))


def import_commit(conn, user, sheets, replace_events=True):
    need(user, 'machines_manage')
    res = parse_workbook(sheets)
    stats = {'machines_new': 0, 'machines_updated': 0, 'parts': 0, 'events': 0}
    used = set()
    for s in res:
        cls = s['class']
        for i, name in enumerate(s['parts']):
            if not one(conn, 'SELECT id FROM comp_templates WHERE equip_class=? AND name=?', (cls, name)):
                conn.execute('INSERT INTO comp_templates(equip_class, name, sort) VALUES (?,?,?)', (cls, name, i + 1))
        for m in s['machines']:
            ex = _find_machine(conn, m)
            if ex and ex['id'] in used:      # رقم تسلسلي مكرر داخل الشيت: آلية مستقلة
                ex = one(conn, 'SELECT * FROM machines WHERE code=? AND id NOT IN (%s)' % ','.join(str(i) for i in used), (m['code'],))
            if ex:
                mid = ex['id']
                conn.execute("UPDATE machines SET equip_class=?, engine_serial=CASE WHEN engine_serial='' THEN ? ELSE engine_serial END, "
                             'year=COALESCE(year, ?), meter_replaced=CASE WHEN ? THEN 1 ELSE meter_replaced END, '
                             "hour_meter=CASE WHEN ? IS NOT NULL AND (? > hour_meter OR ?) THEN ? ELSE hour_meter END, "
                             "serial_no=CASE WHEN serial_no='' THEN ? ELSE serial_no END WHERE id=?",
                             (cls, m['engine_serial'], m['year'], 1 if m['meter_replaced'] else 0, m['hour_meter'], m['hour_meter'] or 0,
                              1 if m['meter_replaced'] else 0, m['hour_meter'], m['serial_no'], mid))
                stats['machines_updated'] += 1
            else:
                mid = conn.execute("INSERT INTO machines(code, type, model, serial_no, engine_serial, year, hour_meter, status, notes, active, created_at, "
                                   "equip_class, meter_replaced, fleet) VALUES (?,?,?,?,?,?,?,'عاملة',?,1,?,?,?,'heavy')",
                                   (m['code'], CLASS_TYPE[cls], m['model'], m['serial_no'], m['engine_serial'], m['year'], m['hour_meter'] or 0,
                                    'مستوردة من شيت المكونات الرئيسية' + (' — رقم الأسطول الأصلي ' + m['renamed_from'] if m.get('renamed_from') else ''),
                                    now_ts(), cls, 1 if m['meter_replaced'] else 0)).lastrowid
                stats['machines_new'] += 1
            used.add(mid)
            for j, p in enumerate(m['parts']):
                c = one(conn, 'SELECT id FROM machine_components WHERE machine_id=? AND name=?', (mid, p['name']))
                cid = c['id'] if c else conn.execute('INSERT INTO machine_components(machine_id, name, sort, serial_no, hidden) VALUES (?,?,?,?,0)',
                                                     (mid, p['name'], j + 1, '')).lastrowid
                stats['parts'] += not c
                if replace_events:
                    conn.execute("DELETE FROM comp_events WHERE component_id=? AND source='import'", (cid,))
                for e in p['events']:
                    conn.execute('INSERT INTO comp_events(component_id, machine_id, date, machine_hm, kind, description, cause, vendor, supplier_id, from_to, cost, '
                                 "downtime_hours, invoice_no, meter_note, status, part_serial, source, raw, created_by, created_at) VALUES (?,?,?,?,?,?,'',?,NULL,?,0,NULL,'',?,?,?,'import',?,?,?)",
                                 (cid, mid, e['date'], e['machine_hm'], e['kind'], e['description'], e['vendor'], e['from_to'], e.get('meter_note', ''),
                                  e.get('status', ''), e.get('part_serial', ''), p['raw'][:4000], user['id'], now_ts()))
                    stats['events'] += 1
                sers = [e['part_serial'] for e in p['events'] if e.get('part_serial') and e['kind'] in ('install', 'replace', 'purchase', 'transfer', 'overhaul')]
                if sers:
                    conn.execute("UPDATE machine_components SET serial_no=? WHERE id=? AND serial_no=''", (sers[-1], cid))
    audit(conn, user, 'import', 'components', None, 'استيراد المكونات الرئيسية: %(machines_new)d آلية جديدة، %(machines_updated)d محدّثة، %(events)d حدث' % stats)
    return stats
