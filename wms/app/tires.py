# -*- coding: utf-8 -*-
"""متابعة الإطارات — خريطة الأسطول ومواقع الإطارات حسب نوع الآلية، قراءات عمق المداس، معدل التآكل والعمر المتوقع،
والاحتياج حسب المقاس مقابل رصيد المستودع، واستيراد شيت الإطارات (TIERS_FOR_ALL_MACHINES)."""
import base64
import re

from . import units as U
from .core import AppError, audit, int_or_none, need, next_no, now_ts, num, r6, text, today, valid_date
from .db import all_rows, norm, one, scalar
from .xlsx import read_xlsx_all

# مواقع الإطارات حسب فئة الآلية مع إحداثيات الرسم (منظر علوي، المقدمة للأعلى، اليمين = يمين السائق)
LAYOUTS = {
    'dump_truck': [('أمامي يمين', 3, 0), ('أمامي يسار', 0, 0), ('خلفي يمين داخلي', 2, 2), ('خلفي يمين خارجي', 3, 2),
                   ('خلفي يسار داخلي', 1, 2), ('خلفي يسار خارجي', 0, 2)],
    'wheel_loader': [('أمامي يمين', 3, 0), ('أمامي يسار', 0, 0), ('خلفي يمين', 3, 2), ('خلفي يسار', 0, 2)],
    'grader': [('أمامي يمين', 3, 0), ('أمامي يسار', 0, 0), ('خلفي يمين أمامي', 3, 1.6), ('خلفي يمين خلفي', 3, 2.6),
               ('خلفي يسار أمامي', 0, 1.6), ('خلفي يسار خلفي', 0, 2.6)],
}
CLASS_LABEL = {'dump_truck': 'القلابات', 'wheel_loader': 'اللوادر', 'grader': 'الجريدرات'}
TYPE_CLASS = {'شاحنة قلاب': 'dump_truck', 'قلاب': 'dump_truck', 'لودر عجلات': 'wheel_loader', 'لودر': 'wheel_loader', 'جريدر': 'grader'}
NEAR_MM = 5          # «قريب»: ضمن 5 ملم من عمق الاستبدال
DEFAULT_MIN = 10.0   # عمق الاستبدال الافتراضي — يُعدَّل لكل مقاس من الإعدادات
BRANDS = {'G.Y': 'Goodyear', 'GY': 'Goodyear', 'GOOD YEAR': 'Goodyear', 'TIANLI TIRES': 'Tianli', 'KAL TIRE': 'Kal Tire', 'EARTH MAX': 'Earthmax'}
SHEET_POS = {'FRONT (RH)': 'أمامي يمين', 'FRONT(RH)': 'أمامي يمين', 'FRONT (LH)': 'أمامي يسار', 'FRONT(LH)': 'أمامي يسار',
             'REAR RH (INNER)': 'خلفي يمين داخلي', 'REAR RH (OUTER)': 'خلفي يمين خارجي', 'REAR LH (INNER)': 'خلفي يسار داخلي',
             'REAR LH (OUTER)': 'خلفي يسار خارجي', 'REAR (RH)': 'خلفي يمين', 'REAR (LH)': 'خلفي يسار',
             'REAR (LH-FRONT)': 'خلفي يسار أمامي', 'REAR (LH-REAR)': 'خلفي يسار خلفي', 'REAR (RH-FRONT)': 'خلفي يمين أمامي', 'REAR (RH-REAR)': 'خلفي يمين خلفي'}
READ = ('units_view', 'units_manage', 'items_view', 'machines_view')
ALL_POSITIONS = []
for _c in LAYOUTS.values():
    for _p in _c:
        if _p[0] not in ALL_POSITIONS:
            ALL_POSITIONS.append(_p[0])
ALL_POSITIONS.append('احتياط')


def class_of(m):
    c = m.get('equip_class') or ''
    if c in LAYOUTS:
        return c
    return TYPE_CLASS.get((m.get('type') or '').strip(), '')


def positions_for(m):
    c = class_of(m) or 'dump_truck'
    return [p[0] for p in LAYOUTS[c]] + ['احتياط']


def size_key(s):
    """توحيد كتابة المقاس للمقارنة: 27.00R49 = 2700R49 = 27.00 R 49"""
    return re.sub(r'[\s.\-]', '', (s or '').upper())


def specs(conn):
    rows = {r['size_key']: r for r in all_rows(conn, 'SELECT * FROM tire_specs')}
    return rows


def _spec_for(sp, size, observed_max=None):
    r = sp.get(size_key(size))
    new = r['new_depth'] if r and r['new_depth'] else observed_max
    mn = r['min_depth'] if r and r['min_depth'] is not None else DEFAULT_MIN
    return new, mn


def save_specs(conn, user, rows):
    need(user, 'units_manage')
    for r in rows or []:
        sz = text(r.get('size'), 40).upper()
        if not sz:
            continue
        nd = num(r.get('new_depth'), 'عمق المداس الجديد', allow_none=True, min_value=0)
        md = num(r.get('min_depth'), 'عمق الاستبدال', allow_none=True, min_value=0)
        if nd is not None and md is not None and md >= nd:
            raise AppError('عمق الاستبدال للمقاس %s يجب أن يكون أقل من عمق المداس الجديد' % sz)
        conn.execute('INSERT INTO tire_specs(size_key, size, new_depth, min_depth, updated_at) VALUES (?,?,?,?,?) '
                     'ON CONFLICT(size_key) DO UPDATE SET size=excluded.size, new_depth=excluded.new_depth, min_depth=excluded.min_depth, updated_at=excluded.updated_at',
                     (size_key(sz), sz, nd, md, now_ts()))
    audit(conn, user, 'update', 'tire_specs', None, '%d' % len(rows or []))
    return {'ok': True}


def _depth_rows(conn, unit_ids):
    out = {}
    if not unit_ids:
        return out
    for i in range(0, len(unit_ids), 500):
        ch = unit_ids[i:i + 500]
        for r in all_rows(conn, 'SELECT * FROM tire_depths WHERE unit_id IN (%s) ORDER BY date, id' % ','.join('?' * len(ch)), ch):
            out.setdefault(r['unit_id'], []).append(r)
    return out


def _wear(u, reads, new_depth, min_depth, machine_hm):
    """معدل التآكل (ملم / 100 ساعة) والساعات المتبقية المتوقعة."""
    pts = [(r['hour_meter'], r['depth']) for r in reads if r['hour_meter'] is not None and r['depth'] is not None]
    if u.get('mount_hour_meter') is not None and u.get('fitted_new') and new_depth:
        pts = [(u['mount_hour_meter'], new_depth)] + pts
    rate = None
    if len(pts) >= 2:
        (h0, d0), (h1, d1) = pts[0], pts[-1]
        if h1 > h0 and d0 >= d1:
            rate = (d0 - d1) / (h1 - h0) * 100
    last = reads[-1] if reads else None
    depth = last['depth'] if last else None
    rem = None
    if rate and rate > 0 and depth is not None:
        since = (machine_hm - last['hour_meter']) if (machine_hm and last and last['hour_meter'] is not None and machine_hm > last['hour_meter']) else 0
        rem = max(0, (depth - min_depth) / rate * 100 - since)
    return rate, rem


def _status(depth, min_depth, pct=None):
    if depth is None:
        return 'unknown'
    if depth <= min_depth:
        return 'due'
    if depth <= min_depth + NEAR_MM or (pct is not None and pct <= 15):
        return 'near'
    return 'ok'


def _enrich(conn, rows):
    sp = specs(conn)
    reads = _depth_rows(conn, [r['id'] for r in rows])
    obs = {}
    for r in rows:
        for x in reads.get(r['id'], []):
            k = size_key(r['size'])
            obs[k] = max(obs.get(k, 0), x['depth'] or 0)
    for r in rows:
        rd = reads.get(r['id'], [])
        new, mn = _spec_for(sp, r['size'], obs.get(size_key(r['size'])))
        if r.get('new_depth'):
            new = r['new_depth']
        last = rd[-1] if rd else None
        r['depth'] = last['depth'] if last else None
        r['depth_date'] = last['date'] if last else None
        r['new_depth_ref'] = new
        r['min_depth'] = mn
        r['pct'] = round(100 * max(0, (r['depth'] - mn)) / (new - mn)) if (r['depth'] is not None and new and new > mn) else None
        r['state'] = _status(r['depth'], mn, r['pct'])
        cur = [x for x in rd if x['machine_id'] == r.get('machine_id') and (not r.get('mount_date') or x['date'] >= r['mount_date'])]
        rate, rem = _wear(r, cur, new, mn, r.get('machine_hm'))
        r['wear_rate'] = round(rate, 2) if rate else None
        r['remaining_hours'] = round(rem) if rem is not None else None
        r['running_hours'] = (r['machine_hm'] - r['mount_hour_meter']) if (r.get('machine_hm') and r.get('mount_hour_meter') is not None and r['machine_hm'] >= r['mount_hour_meter']) else None
        r['readings'] = len(rd)
    return rows


def _mounted(conn, where='', args=()):
    rows = all_rows(conn, "SELECT u.*, m.code AS machine_code, m.type AS machine_type, m.model AS machine_model, m.hour_meter AS machine_hm, m.equip_class, "
                          "(SELECT e.voucher_id IS NOT NULL OR u.origin='new' FROM unit_events e WHERE e.unit_id=u.id AND e.type='mount' ORDER BY e.id DESC LIMIT 1) AS fitted_new "
                          "FROM units u JOIN machines m ON m.id=u.machine_id WHERE u.kind='tire' AND u.status='mounted' " + where, args)
    return _enrich(conn, rows)


def fleet_map(conn, q):
    cls = q.get('class') or ''
    machines = all_rows(conn, "SELECT id, code, type, model, site, hour_meter, equip_class, active FROM machines WHERE active=1 ORDER BY code")
    tires = _mounted(conn)
    by_m = {}
    for t in tires:
        by_m.setdefault(t['machine_id'], []).append(t)
    out, counts = [], {}
    for m in machines:
        c = class_of(m)
        if not c:
            continue
        has = by_m.get(m['id'], [])
        counts[c] = counts.get(c, 0) + 1
        if cls and c != cls:
            continue
        lay = LAYOUTS[c]
        pos = {p: None for p, _, _ in lay}
        extra = []
        for t in has:
            if t['position'] in pos and pos[t['position']] is None:
                pos[t['position']] = t
            else:
                extra.append(t)
        worst = min([t['pct'] for t in has if t['pct'] is not None] or [None]) if has else None
        states = [t['state'] for t in has]
        out.append({'id': m['id'], 'code': m['code'], 'type': m['type'], 'model': m['model'], 'site': m['site'], 'hour_meter': m['hour_meter'], 'class': c,
                    'layout': [{'position': p, 'x': x, 'y': y, 'tire': pos[p]} for p, x, y in lay], 'extra': extra,
                    'empty': sum(1 for p in pos.values() if p is None), 'due': states.count('due'), 'near': states.count('near'), 'worst_pct': worst})
    out.sort(key=lambda m: (-(m['due'] * 10 + m['near']), m['code']))
    return {'machines': out, 'classes': [{'key': k, 'label': CLASS_LABEL[k], 'count': counts.get(k, 0)} for k in LAYOUTS], 'near_mm': NEAR_MM}


def add_depths(conn, user, data):
    need(user, 'units_manage', 'machines_manage', 'wo_manage')
    mid = int_or_none(data.get('machine_id'))
    m = one(conn, 'SELECT * FROM machines WHERE id=?', (mid,)) if mid else None
    date = valid_date(data.get('date') or today(), 'التاريخ')
    if date > today():
        raise AppError('التاريخ في المستقبل')
    hm = num(data.get('hour_meter'), 'عداد الآلية عند القراءة', min_value=0)   # إلزامي: التآكل يُحسب بالساعات
    n = 0
    for r in data.get('readings') or []:
        d = num(r.get('depth'), 'عمق المداس', allow_none=True, min_value=0)
        if d is None:
            continue
        if d > 250:
            raise AppError('عمق المداس %s ملم غير منطقي' % d)
        u = one(conn, "SELECT * FROM units WHERE id=? AND kind='tire'", (int_or_none(r.get('unit_id')),))
        if not u:
            raise AppError('الإطار غير موجود', 404)
        conn.execute('INSERT INTO tire_depths(unit_id, date, depth, machine_id, position, hour_meter, notes, user_id, created_at) VALUES (?,?,?,?,?,?,?,?,?)',
                     (u['id'], date, d, u['machine_id'], u['position'], hm, text(r.get('notes') or data.get('notes'), 200), user['id'], now_ts()))
        n += 1
    if not n:
        raise AppError('أدخل عمق إطار واحد على الأقل')
    if m and hm:
        U._bump_meter(conn, m['id'], hm)
        if scalar(conn, 'SELECT 1 FROM sqlite_master WHERE name=?', ('meter_readings',)):
            conn.execute("INSERT INTO meter_readings(machine_id, date, reading, source, user_id, created_at) VALUES (?,?,?,?,?,?)",
                         (m['id'], date, hm, 'tires', user['id'], now_ts()))
    audit(conn, user, 'create', 'tire_depths', mid, '%d قراءة' % n)
    return {'count': n}


def unit_depths(conn, unit_id):
    u = one(conn, "SELECT u.*, m.hour_meter AS machine_hm, m.code AS machine_code FROM units u LEFT JOIN machines m ON m.id=u.machine_id WHERE u.id=?", (unit_id,))
    if not u:
        raise AppError('السجل غير موجود', 404)
    u['fitted_new'] = scalar(conn, "SELECT e.voucher_id IS NOT NULL OR ?='new' FROM unit_events e WHERE e.unit_id=? AND e.type='mount' ORDER BY e.id DESC LIMIT 1",
                             (u['origin'], unit_id))
    _enrich(conn, [u])
    rows = all_rows(conn, 'SELECT d.*, m.code AS machine_code, us.full_name AS user_name FROM tire_depths d LEFT JOIN machines m ON m.id=d.machine_id '
                          'LEFT JOIN users us ON us.id=d.user_id WHERE d.unit_id=? ORDER BY d.date DESC, d.id DESC', (unit_id,))
    return {'rows': rows, 'depth': u['depth'], 'pct': u['pct'], 'state': u['state'], 'wear_rate': u['wear_rate'], 'remaining_hours': u['remaining_hours'],
            'new_depth': u['new_depth_ref'], 'min_depth': u['min_depth']}


def delete_depth(conn, user, did):
    need(user, 'units_manage')
    conn.execute('DELETE FROM tire_depths WHERE id=?', (did,))
    return {'ok': True}


def _stock_by_size(conn):
    st = {}
    for r in all_rows(conn, "SELECT size FROM units WHERE kind='tire' AND status='in_stock' AND condition IN ('new','good')"):
        k = size_key(r['size'])
        st[k] = st.get(k, 0) + 1
    # أصناف إطارات بالمستودع غير مسجلة بأرقام تسلسلية (المقاس من اسم الصنف أو رقمه)
    for it in all_rows(conn, "SELECT i.id, i.part_no, i.name, i.qty FROM items i JOIN categories c ON c.id=i.category_id WHERE c.section='tires' AND i.active=1 AND i.qty > 0"):
        tagged = scalar(conn, "SELECT COUNT(*) FROM units WHERE item_id=? AND status='in_stock' AND never_mounted=1", (it['id'],)) or 0
        free = max(0, (it['qty'] or 0) - tagged)
        if not free:
            continue
        hay = size_key(it['name'] + ' ' + it['part_no'])
        for k in list(set(list(st.keys()) + [size_key(x['size']) for x in all_rows(conn, "SELECT DISTINCT size FROM units WHERE kind='tire'")])):
            if k and k in hay:
                st[k] = st.get(k, 0) + free
                break
    return st


def needs(conn, q):
    horizon = int_or_none(q.get('hours')) or 500
    tires = _mounted(conn)
    stock = _stock_by_size(conn)
    sp = specs(conn)
    g = {}
    for t in tires:
        k = size_key(t['size']) or '—'
        a = g.setdefault(k, {'size': t['size'] or '—', 'size_key': k, 'mounted': 0, 'due': 0, 'near': 0, 'soon': 0, 'unknown': 0, 'machines': set()})
        a['mounted'] += 1
        a['machines'].add(t['machine_code'])
        if t['state'] == 'due':
            a['due'] += 1
        elif t['state'] == 'near':
            a['near'] += 1
        elif t['remaining_hours'] is not None and t['remaining_hours'] <= horizon:
            a['soon'] += 1
        if t['state'] == 'unknown':
            a['unknown'] += 1
    rows = []
    for k, a in g.items():
        new, mn = _spec_for(sp, a['size'], max([t['depth'] or 0 for t in tires if size_key(t['size']) == k] or [0]) or None)
        a['machines'] = len(a['machines'])
        a['stock'] = stock.get(k, 0)
        a['required'] = a['due'] + a['near'] + a['soon']
        a['to_buy'] = max(0, a['required'] - a['stock'])
        a['new_depth'] = (sp.get(k) or {}).get('new_depth') if sp.get(k) else None
        a['new_depth_obs'] = new
        a['min_depth'] = mn
        a['spec_set'] = bool(sp.get(k))
        rows.append(a)
    rows.sort(key=lambda a: (-a['to_buy'], -a['required'], a['size']))
    return {'rows': rows, 'hours': horizon, 'near_mm': NEAR_MM, 'default_min': DEFAULT_MIN,
            'summary': {k: sum(r[k] for r in rows) for k in ('mounted', 'due', 'near', 'soon', 'stock', 'required', 'to_buy')}}


# ------------------------------------------------------------------ الاستيراد من شيت الإطارات
def _clean(v):
    if v is None:
        return ''
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def _code_key(s):
    s = (s or '').upper().replace('WL', '').replace('W.L', '').replace('D.T', '').replace('DT', '')
    return re.sub(r'[\s\-_.]', '', s)


def parse_workbook(data):
    sheets = read_xlsx_all(data)
    out = []
    for sh in sheets:
        rows = sh['rows']
        hdr = None
        for i, r in enumerate(rows):
            vals = [_clean(c).upper() for c in r]
            if vals.count('SN') >= 2 and any(v.startswith('DEPTH') for v in vals):
                hdr = i
                break
        if hdr is None:
            continue
        hrow = [_clean(c).upper() for c in rows[hdr]]
        prow = [_clean(c).upper() for c in rows[hdr - 1]] if hdr else []
        groups = []
        for j, v in enumerate(hrow):
            if v == 'SN':
                label = ''
                for k in range(j, -1, -1):
                    if k < len(prow) and prow[k]:
                        label = prow[k]
                        break
                label = re.sub(r'\s+', ' ', label).strip()
                pos = SHEET_POS.get(label) or SHEET_POS.get(label.replace(' (', '(')) or label
                cols = {'sn': j}
                for k in range(j + 1, min(j + 6, len(hrow))):
                    h = hrow[k]
                    if h.startswith('TYPE'):
                        cols['brand'] = k
                    elif 'HOUR' in h:
                        cols['hours'] = k
                    elif h.startswith('DEPTH'):
                        cols['depth'] = k
                    elif h.startswith('SIZE'):
                        cols['size'] = k
                    elif h == 'SN':
                        break
                groups.append((pos, cols))
        first = groups[0][1]['sn'] if groups else 0
        title = sh['name'].upper().replace(' ', '')
        cls = 'grader' if title.startswith('G') else 'wheel_loader' if title.startswith('W') else 'dump_truck'
        for r in rows[hdr + 1:]:
            code = ''
            for k in range(0, first):
                if k < len(r) and _clean(r[k]):
                    code = _clean(r[k])
            if not code or code.startswith('احتياج') or code.upper().startswith('SIZE') or code in ('-', '***'):
                break
            tires = []
            for pos, c in groups:
                g = lambda key: _clean(r[c[key]]) if key in c and c[key] < len(r) else ''
                sn, brand, hours, depth, size = g('sn'), g('brand'), g('hours'), g('depth'), g('size')
                if not (sn or brand or depth):
                    continue
                tires.append({'position': pos, 'serial': sn, 'brand': BRANDS.get(brand.upper(), brand), 'brand_raw': brand, 'hours': hours, 'depth': depth, 'size': size.upper()})
            if tires:
                out.append({'sheet': sh['name'], 'code': code, 'class': cls, 'tires': tires})
    return out


def import_preview(conn, data):
    try:
        b = base64.b64decode(data.get('data') or '')
        rows = parse_workbook(b)
    except AppError:
        raise
    except Exception:
        raise AppError('تعذّرت قراءة ملف Excel (xlsx)')
    if not rows:
        raise AppError('لم أجد جدول إطارات في الملف (أعمدة SN و TYPE و W.HOURS و DEPTH و SIZE)')
    machines = all_rows(conn, 'SELECT id, code, type, model, hour_meter, equip_class FROM machines WHERE active=1')
    mk = {}
    for m in machines:
        mk.setdefault(_code_key(m['code']), m)
    sn_count = {}
    for r in rows:
        for t in r['tires']:
            if t['serial'] and t['serial'] != '***':
                sn_count[t['serial'].upper()] = sn_count.get(t['serial'].upper(), 0) + 1
    issues = []
    for r in rows:
        m = mk.get(_code_key(r['code']))
        r['match'] = {'id': m['id'], 'code': m['code'], 'hour_meter': m['hour_meter']} if m else None
        mm = re.match(r'(?:WL\s*)?([0-9]{3}[A-Z]?(?:\s*II)?)', r['code'].upper().replace('GRADER', '').strip())
        r['model'] = mm.group(1).replace(' ', '') if mm else ''
        if r['class'] == 'grader' and not r['model']:
            r['model'] = re.sub(r'GRADER\s*', '', r['code'].upper())
        sizes = {}
        for t in r['tires']:
            t['issues'] = []
            if not t['serial'] or t['serial'] == '***':
                t['issues'].append('بلا رقم تسلسلي')
            elif sn_count.get(t['serial'].upper(), 0) > 1:
                t['issues'].append('رقم تسلسلي مكرر')
            h = t['hours']
            t['mount_hm'] = None
            if h and h not in ('-', '—'):
                try:
                    hv = float(h)
                    if hv > 150000:
                        t['issues'].append('عداد غير منطقي')
                    else:
                        t['mount_hm'] = hv
                except ValueError:
                    t['issues'].append('عداد غير مقروء')
            try:
                t['depth_v'] = float(t['depth']) if t['depth'] not in ('', '-') else None
            except ValueError:
                t['depth_v'] = None
            if not t['size']:
                t['issues'].append('بلا مقاس')
            if not t['brand']:
                t['issues'].append('بلا ماركة')
            sizes[t['size']] = sizes.get(t['size'], 0) + 1
            if t['serial'] and t['serial'] != '***':
                ex = one(conn, "SELECT u.no, u.status, m.code FROM units u LEFT JOIN machines m ON m.id=u.machine_id WHERE u.kind='tire' AND norm(u.serial_no)=? AND u.status<>'scrapped'", (norm(t['serial']),))
                t['existing'] = ex
        main = max(sizes, key=sizes.get) if sizes else ''
        for t in r['tires']:
            if t['size'] and main and size_key(t['size']) != size_key(main):
                t['issues'].append('مقاس مختلف عن باقي إطارات الآلية (%s)' % main)
        for t in r['tires']:
            for i in t['issues']:
                issues.append({'code': r['code'], 'position': t['position'], 'serial': t['serial'], 'issue': i})
    return {'rows': rows, 'issues': issues, 'machines': len(rows), 'tires': sum(len(r['tires']) for r in rows),
            'matched': sum(1 for r in rows if r['match']), 'classes': CLASS_LABEL}


def import_commit(conn, user, data):
    need(user, 'units_manage')
    pv = import_preview(conn, data)
    mapping = data.get('mapping') or {}
    date = valid_date(data.get('date') or today(), 'تاريخ القراءة')
    made_m, made_t, updated, skipped, reads = 0, 0, 0, [], 0
    seen = {}
    for r in pv['rows']:
        mp = mapping.get(r['code'])
        mid = int_or_none(mp) if mp not in (None, '', 'new') else (r['match']['id'] if (r['match'] and mp != 'new') else None)
        if mp == 'skip':
            continue
        if not mid:
            code = r['code'].replace(' - ', '-').replace(' ', '')
            typ = {'dump_truck': 'شاحنة قلاب', 'wheel_loader': 'لودر عجلات', 'grader': 'جريدر'}[r['class']]
            ex = one(conn, 'SELECT id FROM machines WHERE norm(code)=?', (norm(code),))
            if ex:
                mid = ex['id']
            else:
                mid = conn.execute("INSERT INTO machines(code, type, model, make, site, active, hour_meter, equip_class, notes, created_at) VALUES (?,?,?,?,?,1,0,?,?,?)",
                                   (code, typ, r['model'], 'Caterpillar', '', r['class'], 'أُنشئت من شيت الإطارات', now_ts())).lastrowid
                made_m += 1
        m = one(conn, 'SELECT * FROM machines WHERE id=?', (mid,))
        if not m['equip_class']:
            conn.execute('UPDATE machines SET equip_class=? WHERE id=?', (r['class'], mid))
        for t in r['tires']:
            sn = (t['serial'] or '').upper()
            if not sn or sn == '***':
                sn = 'NOSN-%s-%s' % (re.sub(r'\s+', '', m['code']), t['position'].replace(' ', '_'))
            n = seen.get(sn, 0)
            seen[sn] = n + 1
            if n:
                sn = '%s-%d' % (sn, n + 1)
            ex = one(conn, "SELECT * FROM units WHERE kind='tire' AND norm(serial_no)=? AND status<>'scrapped'", (norm(sn),))
            uid = None
            if ex:
                if ex['status'] == 'mounted' and ex['machine_id'] == mid:
                    uid = ex['id']
                    updated += 1
                else:
                    skipped.append({'code': r['code'], 'position': t['position'], 'serial': sn, 'reason': 'مسجل مسبقاً على %s' % (ex['no'])})
                    continue
            else:
                busy = one(conn, "SELECT id, serial_no FROM units WHERE machine_id=? AND status='mounted' AND kind='tire' AND position=?", (mid, t['position']))
                if busy:
                    skipped.append({'code': r['code'], 'position': t['position'], 'serial': sn, 'reason': 'الموقع مشغول بالإطار %s' % busy['serial_no']})
                    continue
                no = next_no(conn, 'TYR', int(date[:4]))
                ts = now_ts()
                uid = conn.execute("INSERT INTO units(no, kind, part_no, description, serial_no, size, brand, origin, status, condition, machine_id, position, "
                                   "mount_date, mount_hour_meter, cost, never_mounted, notes, created_by, created_at, updated_at) "
                                   "VALUES (?,?,?,?,?,?,?,'other','mounted','good',?,?,?,?,0,0,?,?,?,?)",
                                   (no, 'tire', '', 'إطار %s' % t['size'], sn, t['size'], t['brand'], mid, t['position'], date if t['mount_hm'] is not None else '',
                                    t['mount_hm'], 'مستورد من شيت الإطارات' + ('' if t['mount_hm'] is not None else ' — راكب منذ توريده للمشروع (عداد التركيب غير معروف)'),
                                    user['id'], ts, ts)).lastrowid
                U._event(conn, user, uid, 'register', date, machine_id=mid, notes='استيراد من شيت الإطارات')
                U._event(conn, user, uid, 'mount', date, machine_id=mid, position=t['position'], hour_meter=t['mount_hm'], notes='عداد التركيب من الشيت' if t['mount_hm'] is not None else 'عداد التركيب غير معروف')
                made_t += 1
            if t['depth_v'] is not None and uid:
                dup = one(conn, 'SELECT id FROM tire_depths WHERE unit_id=? AND date=? AND depth=?', (uid, date, t['depth_v']))
                if not dup:
                    conn.execute('INSERT INTO tire_depths(unit_id, date, depth, machine_id, position, hour_meter, notes, user_id, created_at) VALUES (?,?,?,?,?,?,?,?,?)',
                                 (uid, date, t['depth_v'], mid, t['position'], m['hour_meter'] or None, 'من شيت الإطارات', user['id'], now_ts()))
                    reads += 1
    audit(conn, user, 'import', 'tires', None, 'استيراد شيت الإطارات: %d آلية جديدة، %d إطار، %d قراءة' % (made_m, made_t, reads))
    return {'machines_created': made_m, 'tires_created': made_t, 'tires_updated': updated, 'readings': reads, 'skipped': skipped}
