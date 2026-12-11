"""أدوات القطع الأرضية (GET): أظافر اللوادر والحفارات، بتات الحفر، شفرات البلدوزر والجريدر وقرونها.
كل تركيب يُسجَّل بعداد الآلية ونوعه ومورده وكلفته، ويُغلق تلقائياً عند تركيب طقم كامل جديد من نفس النوع،
فيُحسب عمره بالساعات (وبالأمتار المحفورة للبتات) وكلفته لكل ساعة."""
import re

from .core import AppError, audit, int_or_none, need, now_ts, num, r6, text, today, valid_date
from .db import all_rows, one, scalar

KINDS = {'teeth': 'أظافر (أسنان القادوس)', 'bit': 'بتات الحفر', 'dozer_edge': 'شفرات البلدوزر',
         'grader_edge': 'شفرات الجريدر', 'end_bit': 'القرون (End Bits)'}
KIND_SHORT = {'teeth': 'أظافر', 'bit': 'بت حفر', 'dozer_edge': 'شفرة بلدوزر', 'grader_edge': 'شفرة جريدر', 'end_bit': 'قرن'}
REASONS = ['تآكل طبيعي', 'كسر', 'سقوط / فقدان', 'استبدال بطقم جديد', 'تلف القاعدة (Adapter)', 'نقل لآلية أخرى', 'أخرى']
READ = ('items_view', 'machines_view', 'wo_view', 'units_view')
WRITE = ('issue_create', 'wo_manage', 'machines_manage', 'units_manage')
HARDWARE = re.compile(r'مسمار|مشبك|برغي|براغي|وردة|صامولة|pin|retainer|bolt|washer|nut|lock', re.I)


def kind_of(name, part_no='', machine_type=''):
    s = '%s %s' % (name or '', part_no or '')
    if HARDWARE.search(name or ''):
        return None
    if re.search(r'end\s*bit|قرن|زاوية شفرة', s, re.I):
        return 'end_bit'
    if re.search(r'سن |سن$|ظفر|أظافر|اظافر|tip|tooth|teeth', s, re.I):
        return 'teeth'
    if re.search(r'\bbit\b|بت |بت$|بتات|tricone|ثلاثي المخاريط|button', s, re.I):
        return 'bit'
    if re.search(r'شفرة|cutting edge|blade', s, re.I):
        if 'جريدر' in s or re.search(r'grader', s, re.I) or 'جريدر' in (machine_type or ''):
            return 'grader_edge'
        return 'dozer_edge'
    return None


def _machine(conn, mid):
    m = one(conn, 'SELECT id, code, type, model, site, hour_meter FROM machines WHERE id=?', (mid,))
    if not m:
        raise AppError('الآلية غير موجودة', 404)
    return m


def _supplier_of(conn, item_id):
    if not item_id:
        return ''
    return scalar(conn, "SELECT s.name FROM voucher_lines l JOIN vouchers v ON v.id=l.voucher_id JOIN suppliers s ON s.id=v.supplier_id "
                        "WHERE l.item_id=? AND v.type='IN' AND v.status='posted' ORDER BY v.date DESC, v.id DESC LIMIT 1", (item_id,)) or ''


def _active_full(conn, mid, kind):
    return one(conn, "SELECT * FROM get_sets WHERE machine_id=? AND kind=? AND full_set=1 AND status='installed' ORDER BY install_hm DESC, id DESC LIMIT 1", (mid, kind))


def _close(conn, s, date, hm, reason, meters=None, notes=''):
    life = None if hm is None or s['install_hm'] is None else r6(hm - s['install_hm'])
    if life is not None and life < 0:
        raise AppError('عداد الفك (%s) أقل من عداد التركيب (%s)' % (hm, s['install_hm']))
    conn.execute("UPDATE get_sets SET status='removed', remove_date=?, remove_hm=?, life_hours=?, remove_reason=?, meters=COALESCE(?, meters), "
                 "remove_notes=? WHERE id=?", (date, hm, life, reason, meters, notes, s['id']))
    # الاستبدالات الجزئية داخل الطقم تنتهي معه
    conn.execute("UPDATE get_sets SET status='removed', remove_date=?, remove_hm=? WHERE parent_id=? AND status='installed'", (date, hm, s['id']))


def install(conn, user, data):
    need(user, *WRITE)
    mid = int_or_none(data.get('machine_id'))
    if not mid:
        raise AppError('اختر الآلية')
    m = _machine(conn, mid)
    kind = text(data.get('kind'))
    if kind not in KINDS:
        raise AppError('نوع الأداة غير صحيح')
    date = valid_date(data.get('date'), 'التاريخ', allow_empty=True) or today()
    hm = num(data.get('hour_meter'), 'عداد الآلية', allow_none=True, min_value=0)
    if hm is None:
        raise AppError('أدخل عداد الآلية عند التركيب')
    qty = num(data.get('qty') or 1, 'الكمية', min_value=0.001)
    full = 1 if data.get('full_set') in (1, True, '1', 'true', 'on') else 0
    item_id = int_or_none(data.get('item_id'))
    it = one(conn, 'SELECT id, part_no, name, brand FROM items WHERE id=?', (item_id,)) if item_id else None
    part_no = text(data.get('part_no'), 60) or (it['part_no'] if it else '')
    desc = text(data.get('description'), 200) or (it['name'] if it else '')
    brand = text(data.get('brand'), 80) or (it['brand'] if it else '')
    supplier = text(data.get('supplier'), 120) or _supplier_of(conn, item_id)
    cost = r6(num(data.get('cost') or 0, 'الكلفة', min_value=0))
    parent = None
    if full:
        prev = _active_full(conn, mid, kind)
        if prev:
            if prev['install_hm'] is not None and hm < prev['install_hm']:
                raise AppError('عداد التركيب (%s) أقل من عداد تركيب الطقم الحالي (%s)' % (hm, prev['install_hm']))
            _close(conn, prev, date, hm, 'استبدال بطقم جديد')
    else:
        prev = _active_full(conn, mid, kind)
        parent = prev['id'] if prev else None
    cur = conn.execute('INSERT INTO get_sets(machine_id, kind, item_id, part_no, description, brand, supplier, qty, full_set, parent_id, site, '
                       "install_date, install_hm, cost, voucher_id, status, flips, notes, created_by, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'installed',0,?,?,?)",
                       (mid, kind, item_id, part_no, desc, brand, supplier, qty, full, parent, m['site'] or '', date, hm, cost,
                        int_or_none(data.get('voucher_id')), text(data.get('notes'), 300), user['id'], now_ts()))
    conn.execute('UPDATE machines SET hour_meter=? WHERE id=? AND hour_meter < ? AND meter_replaced=0', (hm, mid, hm))
    audit(conn, user, 'create', 'get_set', cur.lastrowid, '%s — %s %s' % (m['code'], KIND_SHORT[kind], part_no))
    return {'id': cur.lastrowid}


def remove(conn, user, sid, data):
    need(user, *WRITE)
    s = one(conn, 'SELECT * FROM get_sets WHERE id=?', (sid,))
    if not s or s['status'] != 'installed':
        raise AppError('الطقم غير موجود أو ليس مركّباً', 404)
    hm = num(data.get('hour_meter'), 'عداد الفك', allow_none=True, min_value=0)
    if hm is None:
        raise AppError('أدخل عداد الآلية عند الفك')
    meters = num(data.get('meters'), 'الأمتار المحفورة', allow_none=True, min_value=0)
    _close(conn, s, valid_date(data.get('date'), 'التاريخ', allow_empty=True) or today(), hm,
           text(data.get('reason'), 80) or 'تآكل طبيعي', meters, text(data.get('notes'), 300))
    audit(conn, user, 'update', 'get_set', sid, 'فك عند %s' % hm)
    return {'id': sid}


def flip(conn, user, sid, data):
    need(user, *WRITE)
    s = one(conn, 'SELECT * FROM get_sets WHERE id=?', (sid,))
    if not s or s['status'] != 'installed':
        raise AppError('الطقم غير موجود أو ليس مركّباً', 404)
    if s['kind'] not in ('dozer_edge', 'grader_edge', 'end_bit'):
        raise AppError('القلب للشفرات والقرون فقط')
    hm = num(data.get('hour_meter'), 'عداد القلب', min_value=0)
    if s['install_hm'] is not None and hm < s['install_hm']:
        raise AppError('عداد القلب أقل من عداد التركيب')
    conn.execute('INSERT INTO get_events(set_id, kind, date, hm, notes, created_by, created_at) VALUES (?,?,?,?,?,?,?)',
                 (sid, 'flip', valid_date(data.get('date'), 'التاريخ', allow_empty=True) or today(), hm, text(data.get('notes'), 200), user['id'], now_ts()))
    conn.execute('UPDATE get_sets SET flips=flips+1 WHERE id=?', (sid,))
    audit(conn, user, 'update', 'get_set', sid, 'قلب عند %s' % hm)
    return {'id': sid}


def update(conn, user, sid, data):
    need(user, *WRITE)
    s = one(conn, 'SELECT * FROM get_sets WHERE id=?', (sid,))
    if not s:
        raise AppError('الطقم غير موجود', 404)
    ih = num(data.get('install_hm'), 'عداد التركيب', min_value=0)
    rh = num(data.get('remove_hm'), 'عداد الفك', allow_none=True, min_value=0) if s['status'] == 'removed' else None
    if rh is not None and rh < ih:
        raise AppError('عداد الفك أقل من عداد التركيب')
    conn.execute('UPDATE get_sets SET install_date=?, install_hm=?, brand=?, supplier=?, qty=?, cost=?, notes=?, meters=?, remove_reason=COALESCE(?, remove_reason), '
                 'remove_hm=CASE WHEN status=\'removed\' THEN ? ELSE remove_hm END, life_hours=CASE WHEN status=\'removed\' AND ? IS NOT NULL THEN ? - ? ELSE life_hours END WHERE id=?',
                 (valid_date(data.get('install_date'), 'تاريخ التركيب', allow_empty=True) or s['install_date'], ih, text(data.get('brand'), 80), text(data.get('supplier'), 120),
                  num(data.get('qty') or s['qty'], 'الكمية', min_value=0.001), r6(num(data.get('cost') or 0, 'الكلفة', min_value=0)), text(data.get('notes'), 300),
                  num(data.get('meters'), 'الأمتار المحفورة', allow_none=True, min_value=0), text(data.get('remove_reason'), 80) or None, rh, rh, rh, ih, sid))
    audit(conn, user, 'update', 'get_set', sid, '')
    return {'id': sid}


def cancel(conn, user, sid):
    need(user, 'machines_manage', 'wo_manage')
    s = one(conn, 'SELECT * FROM get_sets WHERE id=?', (sid,))
    if not s:
        raise AppError('الطقم غير موجود', 404)
    conn.execute("UPDATE get_sets SET status='cancelled' WHERE id=? OR parent_id=?", (sid, sid))
    if s['full_set']:   # أعد فتح الطقم السابق الذي أغلقه هذا التركيب
        prev = one(conn, "SELECT * FROM get_sets WHERE machine_id=? AND kind=? AND full_set=1 AND status='removed' AND remove_reason='استبدال بطقم جديد' "
                         "AND remove_hm=? ORDER BY id DESC LIMIT 1", (s['machine_id'], s['kind'], s['install_hm']))
        if prev and not _active_full(conn, s['machine_id'], s['kind']):
            conn.execute("UPDATE get_sets SET status='installed', remove_date=NULL, remove_hm=NULL, life_hours=NULL, remove_reason='' WHERE id=?", (prev['id'],))
    audit(conn, user, 'cancel', 'get_set', sid, '')
    return {'id': sid}


def _rows(conn, where, args):
    rows = all_rows(conn, 'SELECT g.*, m.code, m.type AS machine_type, m.model, m.hour_meter AS machine_hm, v.no AS voucher_no, u.full_name AS created_by_name, '
                          "(SELECT GROUP_CONCAT(hm, '،') FROM get_events e WHERE e.set_id=g.id AND e.kind='flip') AS flip_hms, "
                          "(SELECT COALESCE(SUM(c.cost),0) FROM get_sets c WHERE c.parent_id=g.id AND c.status!='cancelled') AS partial_cost, "
                          "(SELECT COALESCE(SUM(c.qty),0) FROM get_sets c WHERE c.parent_id=g.id AND c.status!='cancelled') AS partial_qty "
                          'FROM get_sets g JOIN machines m ON m.id=g.machine_id LEFT JOIN vouchers v ON v.id=g.voucher_id LEFT JOIN users u ON u.id=g.created_by '
                          'WHERE ' + where + ' ORDER BY g.install_date DESC, g.id DESC', args)
    for r in rows:
        r['kind_label'] = KINDS.get(r['kind'], r['kind'])
        r['total_cost'] = r6((r['cost'] or 0) + (r['partial_cost'] or 0))
        if r['status'] == 'installed':
            r['running'] = None if r['install_hm'] is None or r['machine_hm'] is None else max(0, r6(r['machine_hm'] - r['install_hm']))
        life = r['life_hours'] if r['status'] == 'removed' else r.get('running')
        r['cost_per_hour'] = r6(r['total_cost'] / life) if life else None
        r['cost_per_meter'] = r6(r['total_cost'] / r['meters']) if r['meters'] else None
        r['m_per_hour'] = round(r['meters'] / r['life_hours'], 1) if r['meters'] and r['life_hours'] else None
    return rows


def _avg_life(conn):
    """متوسط عمر الأطقم الكاملة المفكوكة لكل (نوع، موديل) ولكل نوع."""
    out = {}
    for r in all_rows(conn, "SELECT g.kind, m.model, AVG(g.life_hours) AS a, COUNT(*) AS n FROM get_sets g JOIN machines m ON m.id=g.machine_id "
                            "WHERE g.full_set=1 AND g.status='removed' AND g.life_hours > 0 GROUP BY g.kind, m.model"):
        out[(r['kind'], r['model'])] = (r['a'], r['n'])
    for r in all_rows(conn, "SELECT kind, AVG(life_hours) AS a, COUNT(*) AS n FROM get_sets WHERE full_set=1 AND status='removed' AND life_hours > 0 GROUP BY kind"):
        out[(r['kind'], None)] = (r['a'], r['n'])
    return out


def active(conn, q):
    where, args = "g.status='installed' AND g.full_set=1", []
    if q.get('kind') in KINDS:
        where += ' AND g.kind=?'; args.append(q['kind'])
    if int_or_none(q.get('machine')):
        where += ' AND g.machine_id=?'; args.append(int(q['machine']))
    rows = _rows(conn, where, args)
    av = _avg_life(conn)
    for r in rows:
        a = av.get((r['kind'], r['model'])) or av.get((r['kind'], None))
        r['avg_life'] = round(a[0]) if a else None
        r['pct'] = round(100 * r['running'] / a[0]) if a and r.get('running') is not None and a[0] else None
        r['alert'] = r['pct'] is not None and r['pct'] >= 90
    rows.sort(key=lambda r: -(r['pct'] or -1))
    return rows


def history(conn, q):
    where, args = "g.status!='cancelled'", []
    if q.get('kind') in KINDS:
        where += ' AND g.kind=?'; args.append(q['kind'])
    if int_or_none(q.get('machine')):
        where += ' AND g.machine_id=?'; args.append(int(q['machine']))
    if q.get('from'):
        where += ' AND g.install_date >= ?'; args.append(valid_date(q['from'], 'من تاريخ'))
    if q.get('to'):
        where += ' AND g.install_date <= ?'; args.append(valid_date(q['to'], 'إلى تاريخ'))
    if q.get('status') in ('installed', 'removed'):
        where += ' AND g.status=?'; args.append(q['status'])
    return _rows(conn, where, args)


def analysis(conn, q):
    """مقارنة الأعمار والكلف حسب المورد/الماركة، والموديل، والموقع (الخام) — من الأطقم الكاملة المفكوكة."""
    kind = q.get('kind') if q.get('kind') in KINDS else None
    where, args = "g.full_set=1 AND g.status='removed' AND g.life_hours > 0", []
    if kind:
        where += ' AND g.kind=?'; args.append(kind)
    if q.get('from'):
        where += ' AND g.install_date >= ?'; args.append(valid_date(q['from'], 'من تاريخ'))
    if q.get('to'):
        where += ' AND g.install_date <= ?'; args.append(valid_date(q['to'], 'إلى تاريخ'))
    rows = _rows(conn, where, args)
    out = {}
    for key, fn in (('part', lambda r: r['part_no'] or '—'), ('brand', lambda r: r['brand'] or '—'), ('supplier', lambda r: r['supplier'] or '—'),
                    ('model', lambda r: r['model'] or '—'), ('site', lambda r: r['site'] or '—'), ('machine', lambda r: r['code'])):
        g = {}
        for r in rows:
            k = (r['kind'], fn(r))
            a = g.setdefault(k, {'kind': r['kind'], 'kind_label': r['kind_label'], 'key': k[1], 'sets': 0, 'life': 0.0, 'cost': 0.0, 'meters': 0.0, 'm_sets': 0,
                                 'min': None, 'max': None, 'breaks': 0, 'partial_qty': 0.0})
            a['sets'] += 1; a['life'] += r['life_hours']; a['cost'] += r['total_cost']; a['partial_qty'] += r['partial_qty'] or 0
            a['min'] = r['life_hours'] if a['min'] is None else min(a['min'], r['life_hours'])
            a['max'] = r['life_hours'] if a['max'] is None else max(a['max'], r['life_hours'])
            if r['meters']:
                a['meters'] += r['meters']; a['m_sets'] += 1
            if r['remove_reason'] in ('كسر', 'سقوط / فقدان'):
                a['breaks'] += 1
        lst = []
        for a in g.values():
            a['avg_life'] = round(a['life'] / a['sets'])
            a['avg_cost'] = r6(a['cost'] / a['sets'])
            a['cost_per_hour'] = r6(a['cost'] / a['life']) if a['life'] else None
            a['avg_meters'] = round(a['meters'] / a['m_sets']) if a['m_sets'] else None
            a['cost_per_meter'] = r6(a['cost'] / a['meters']) if a['meters'] else None
            lst.append(a)
        lst.sort(key=lambda a: (a['kind'], a['cost_per_hour'] if a['cost_per_hour'] is not None else 1e18))
        out[key] = lst
    tot = {'sets': len(rows), 'cost': r6(sum(r['total_cost'] for r in rows)), 'life': r6(sum(r['life_hours'] for r in rows))}
    tot['cost_per_hour'] = r6(tot['cost'] / tot['life']) if tot['life'] else None
    out['summary'] = tot
    return out


def from_voucher(conn, vid):
    """اقتراح تسجيل التركيب من سند إخراج على آلية: كل صنف GET يصبح سطر تركيب، والبراغي والمسامير تُضاف لكلفته."""
    v = one(conn, "SELECT v.*, m.type AS machine_type, m.code FROM vouchers v LEFT JOIN machines m ON m.id=v.machine_id WHERE v.id=?", (vid,))
    if not v or v['type'] != 'OUT' or not v['machine_id'] or v['status'] != 'posted':
        return {'rows': []}
    if scalar(conn, "SELECT COUNT(*) FROM get_sets WHERE voucher_id=? AND status!='cancelled'", (vid,)):
        return {'rows': [], 'done': True}
    lines = all_rows(conn, 'SELECT l.item_id, l.qty, l.total, i.part_no, i.name, i.brand, c.name AS cat FROM voucher_lines l JOIN items i ON i.id=l.item_id '
                           'LEFT JOIN categories c ON c.id=i.category_id WHERE l.voucher_id=? ORDER BY l.id', (vid,))
    rows, hw = [], 0.0
    for l in lines:
        k = kind_of(l['name'], l['part_no'], v['machine_type'])
        if k:
            if k == 'grader_edge' and 'بلدوزر' in (v['machine_type'] or ''):
                k = 'dozer_edge'
            if k == 'dozer_edge' and 'جريدر' in (v['machine_type'] or ''):
                k = 'grader_edge'
            rows.append({'kind': k, 'kind_label': KINDS[k], 'item_id': l['item_id'], 'part_no': l['part_no'], 'description': l['name'], 'brand': l['brand'] or '',
                         'supplier': _supplier_of(conn, l['item_id']), 'qty': l['qty'], 'cost': r6(l['total'] or 0), 'full_set': 1})
        elif (l['cat'] or '').startswith('أدوات القطع') or HARDWARE.search(l['name'] or ''):
            hw += l['total'] or 0
    if rows and hw:
        rows[0]['cost'] = r6(rows[0]['cost'] + hw)
        rows[0]['hardware_cost'] = r6(hw)
    for r in rows:   # الأظافر: أقل من نصف الطقم الحالي = استبدال جزئي
        if r['kind'] == 'teeth':
            cur = _active_full(conn, v['machine_id'], 'teeth')
            if cur and r['qty'] < cur['qty'] / 2:
                r['full_set'] = 0
    return {'rows': rows, 'machine_id': v['machine_id'], 'code': v['code'], 'date': v['date'], 'hour_meter': v['hour_meter'], 'voucher_id': vid, 'voucher_no': v['no']}


def install_from_voucher(conn, user, vid, rows=None):
    s = from_voucher(conn, vid)
    rows = rows if rows is not None else s.get('rows', [])
    ids = []
    for r in rows:
        r = dict(r)
        r.setdefault('machine_id', s.get('machine_id'))
        r.setdefault('date', s.get('date'))
        if r.get('hour_meter') in (None, ''):
            r['hour_meter'] = s.get('hour_meter')
        r['voucher_id'] = vid
        ids.append(install(conn, user, r)['id'])
    return {'ids': ids}


def meta():
    return {'kinds': KINDS, 'short': KIND_SHORT, 'reasons': REASONS}


def due_alerts(conn):
    return [r for r in active(conn, {}) if r['alert']]
