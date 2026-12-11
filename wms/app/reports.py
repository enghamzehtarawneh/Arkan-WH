# -*- coding: utf-8 -*-
"""التقارير: مصاريف الآلية، مقارنة الآليات، الأرصدة، حد الطلب، الصرف، الاستلام، الفواتير، الراكد، الإنجازات، السجل"""
import datetime

from .core import (EPS, PR_STATUS, VTYPES, WO_STATUS, AppError, add_days, int_or, int_or_none, like, text, today,
                   valid_date)
from .db import all_rows, one, scalar

SIGNED_QTY = "CASE WHEN v.type='RET' THEN -vl.qty ELSE vl.qty END"
SIGNED_TOTAL = "CASE WHEN v.type='RET' THEN -vl.total ELSE vl.total END"


def _period(q):
    return (valid_date(q.get('from'), 'من تاريخ', allow_empty=True),
            valid_date(q.get('to'), 'إلى تاريخ', allow_empty=True))


def _dc(col, f, t, params):
    c = ''
    if f:
        c += ' AND %s >= ?' % col
        params.append(f)
    if t:
        c += ' AND %s <= ?' % col
        params.append(t)
    return c


def _days_between(a, b):
    return (datetime.date.fromisoformat(b) - datetime.date.fromisoformat(a)).days


# ---------------------------------------------------------------- تقرير مصاريف آلية
ROW_CAP = 20000   # أقصى عدد أسطر يُعرض في التقرير — المجاميع تُحسب دائماً على الفترة كاملة


def _cap(rows):
    """يقص الأسطر عند ROW_CAP (يُجلب سطر زائد لمعرفة هل قُصّت) — ويعيد (الأسطر، قُصّت؟)"""
    return (rows[:ROW_CAP], True) if len(rows) > ROW_CAP else (rows, False)


def _sum_by(rows, key):
    g = {}
    for r in rows:
        k = r.get(key) or 'غير محدد'
        g[k] = g.get(k, 0) + (r.get('total') or 0)
    return g


def machine_cost(conn, q):
    mid = int_or_none(q.get('machine_id'))
    m = one(conn, 'SELECT * FROM machines WHERE id=?', (mid,)) if mid else None
    if not m:
        raise AppError('اختر الآلية')
    f, t = _period(q)
    params = [mid]
    dc = _dc('v.date', f, t, params)
    lines = all_rows(conn, "SELECT v.id AS voucher_id, v.no, v.type, v.date, v.time, v.receiver_name, v.reason, v.hour_meter, "
                           "v.notes AS voucher_notes, v.site, u.full_name AS issued_by, w.no AS wo_no, i.id AS item_id, i.part_no, "
                           "i.name AS item_name, i.unit, COALESCE(c.name,'بدون فئة') AS category, "
                           "%s AS qty, vl.unit_cost, %s AS total "
                           "FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id JOIN items i ON i.id=vl.item_id "
                           "LEFT JOIN categories c ON c.id=i.category_id LEFT JOIN users u ON u.id=v.created_by "
                           "LEFT JOIN work_orders w ON w.id=v.wo_id "
                           "WHERE v.machine_id=? AND v.status='posted' AND v.type IN ('OUT','RET') %s "
                           "ORDER BY v.date, v.time, v.id, vl.id" % (SIGNED_QTY, SIGNED_TOTAL, dc), params)
    issued = sum(l['total'] for l in lines if l['type'] == 'OUT')
    returned = -sum(l['total'] for l in lines if l['type'] == 'RET')
    net = issued - returned

    # إنجازات العمل (طلبات إصلاح القطع والورش) في الفترة — الكلفة من فواتيرها؛
    # المرتبطة بإرسال قطعة تُحمَّل كلفتها عند تركيب القطعة (ضمن «قطع مستعملة/مصلّحة»)، فلا تُحسب هنا مرتين
    xparams = [mid]
    xdc = _dc('w.date', f, t, xparams)
    wcs = all_rows(conn, "SELECT w.id, w.no, w.date, w.title, w.kind, w.cost, w.invoice_no, w.repair_event_id, "
                         "COALESCE(s.name, w.vendor_name) AS vendor FROM work_completions w LEFT JOIN suppliers s ON s.id=w.supplier_id "
                         "WHERE w.machine_id=? AND w.status='active' %s ORDER BY w.date, w.id" % xdc, xparams)
    external = sum(w['cost'] or 0 for w in wcs if not w['repair_event_id'])

    by_cat, by_month, by_item = {}, {}, {}
    for l in lines:
        by_cat[l['category']] = by_cat.get(l['category'], 0) + l['total']
        k = l['date'][:7]
        by_month[k] = by_month.get(k, 0) + l['total']
        it = by_item.setdefault(l['item_id'], {'part_no': l['part_no'], 'name': l['item_name'], 'unit': l['unit'],
                                               'qty': 0, 'total': 0, 'times': 0})
        it['qty'] += l['qty']
        it['total'] += l['total']
        if l['type'] == 'OUT':
            it['times'] += 1
    from .units import machine_charges
    unit_charges = machine_charges(conn, mid, f, t)
    units_cost = sum(c['cost'] or 0 for c in unit_charges)
    from .oils import machine_oils
    oil_rows = machine_oils(conn, mid, f, t)
    lube = sum(r['cost'] or 0 for r in oil_rows)
    readings = [l['hour_meter'] for l in lines if l['hour_meter']] + \
        [c['hour_meter'] for c in unit_charges if c['hour_meter']]
    hours = (max(readings) - min(readings)) if len(readings) >= 2 else 0
    grand = net + external + units_cost + lube
    return {
        'machine': m, 'from': f, 'to': t,
        'summary': {
            'issued': issued, 'returned': returned, 'net_parts': net, 'external': external, 'lube': lube,
            'repaired_units': units_cost, 'meter_unit': m.get('meter_unit') or 'hours',
            'grand_total': grand, 'vouchers': len(set(l['voucher_id'] for l in lines)),
            'items': len(by_item), 'work_completions': len(wcs),
            'hours': hours, 'cost_per_hour': (grand / hours) if hours > 0 else None,
            'first_reading': min(readings) if readings else None, 'last_reading': max(readings) if readings else None,
        },
        'by_category': sorted([{'category': k, 'total': v} for k, v in by_cat.items()], key=lambda x: -x['total']),
        'by_month': [{'month': k, 'total': by_month[k]} for k in sorted(by_month)],
        'top_items': sorted(by_item.values(), key=lambda x: -x['total'])[:15],
        'lines': lines,
        'by_site': sorted([{'site': k, 'total': v} for k, v in _sum_by(lines, 'site').items()], key=lambda x: -x['total']),
        'work_completions': wcs,
        'oils': oil_rows,
        'unit_charges': unit_charges,
    }


# ---------------------------------------------------------------- مقارنة تكاليف الآليات
def machines_cost(conn, q):
    f, t = _period(q)
    mtype = text(q.get('type'), 60)
    params = []
    dc = _dc('v.date', f, t, params)
    tcond = ''
    if mtype:
        tcond = ' AND m.type=?'
        params.append(mtype)
    fleet = text(q.get('fleet'))
    if fleet in ('heavy', 'support', 'cost_center'):
        tcond += ' AND m.fleet=?'
        params.append(fleet)
    site = text(q.get('site'), 100)
    if site:
        dc += ' AND v.site=?'
        params.insert(len(params) - (1 if mtype else 0) - (1 if fleet in ('heavy', 'support', 'cost_center') else 0), site)
    rows = all_rows(conn, "SELECT m.id, m.code, m.type, m.model, m.site, m.status, m.hour_meter, m.plate_no, m.fleet, m.meter_unit, m.make, "
                          "COALESCE(SUM(CASE WHEN v.type='OUT' THEN v.total WHEN v.type='RET' THEN -v.total ELSE 0 END),0) AS parts, "
                          "COUNT(DISTINCT CASE WHEN v.type='OUT' THEN v.id END) AS vouchers "
                          "FROM machines m LEFT JOIN vouchers v ON v.machine_id=m.id AND v.status='posted' "
                          "AND v.type IN ('OUT','RET') %s WHERE m.active=1 %s GROUP BY m.id" % (dc, tcond), params)
    hparams = []
    hdc = _dc('d', f, t, hparams)
    hmap = {r['machine_id']: r for r in all_rows(conn, "SELECT machine_id, MIN(h) AS hmin, MAX(h) AS hmax, COUNT(*) AS n FROM ("
                                                       "SELECT machine_id, hour_meter AS h, date AS d FROM vouchers WHERE status='posted' "
                                                       "AND hour_meter > 0 AND machine_id IS NOT NULL UNION ALL "
                                                       "SELECT machine_id, reading, date FROM meter_readings WHERE reading > 0"
                                                       ") WHERE 1=1 %s GROUP BY machine_id" % hdc, hparams)}
    from .costs import machine_costs, empty
    cmap = machine_costs(conn, f, t, site)        # تعريف كلفة الآلية الموحّد (app/costs.py)
    for r in rows:
        h = hmap.get(r['id'])
        r.update({k: v for k, v in cmap.get(r['id'], empty()).items() if k != 'vouchers'})
        r['hours'] = (h['hmax'] - h['hmin']) if h and h['n'] >= 2 else 0
        r['cost_per_hour'] = r['total'] / r['hours'] if r['hours'] > 0 else None
    rows.sort(key=lambda x: -x['total'])
    total = sum(r['total'] for r in rows)
    for r in rows:
        r['share'] = (r['total'] / total * 100) if total > EPS else 0
    return {'from': f, 'to': t, 'rows': rows,
            'totals': {'parts': sum(r['parts'] for r in rows),
                       'repaired_units': sum(r['repaired_units'] for r in rows),
                       'external': sum(r['external'] for r in rows), 'lube': sum(r['lube'] for r in rows), 'total': total},
            'types': [r['type'] for r in all_rows(conn, "SELECT DISTINCT type FROM machines WHERE type<>'' ORDER BY type")]}


# ---------------------------------------------------------------- أرصدة وقيمة المخزون
def stock(conn, q):
    where, params = ['i.active=1'], []
    cid = int_or_none(q.get('category_id'))
    if cid:
        where.append('i.category_id=?')
        params.append(cid)
    loc = text(q.get('location'), 60)
    if loc:
        where.append('norm(i.location) LIKE ?')
        params.append(like(loc))
    if str(q.get('nonzero')) in ('1', 'true'):
        where.append('i.qty <> 0')
    rows = all_rows(conn, "SELECT i.id, i.part_no, i.name, i.unit, i.location, i.qty, i.avg_cost, i.last_cost, i.min_qty, "
                          "COALESCE(c.name,'بدون فئة') AS category, i.qty*i.avg_cost AS value FROM items i "
                          "LEFT JOIN categories c ON c.id=i.category_id WHERE %s ORDER BY category, i.part_no" % ' AND '.join(where),
                    params)
    cats = {}
    for r in rows:
        c = cats.setdefault(r['category'], {'category': r['category'], 'items': 0, 'value': 0})
        c['items'] += 1
        c['value'] += r['value']
    return {'rows': rows, 'by_category': sorted(cats.values(), key=lambda x: -x['value']),
            'total_value': sum(r['value'] for r in rows), 'count': len(rows)}


# ---------------------------------------------------------------- أصناف تحت حد الطلب
def low_stock(conn, q=None):
    d90 = add_days(today(), -90)
    rows = all_rows(conn, "SELECT i.id, i.part_no, i.name, i.unit, i.location, i.qty, i.min_qty, i.max_qty, i.avg_cost, i.last_cost, "
                          "COALESCE(c.name,'بدون فئة') AS category, i.brand, i.group_key, "
                          "(SELECT COALESCE(SUM(x.qty),0) FROM items x WHERE x.group_key=i.group_key AND x.active=1) AS group_qty, "
                          "(SELECT COALESCE(SUM(pl.qty - pl.received_qty),0) FROM pr_lines pl JOIN purchase_requests p ON p.id=pl.pr_id "
                          " WHERE pl.item_id=i.id AND pl.qty > pl.received_qty AND p.status IN ('pending','approved','ordered','partial')) AS on_order, "
                          "(SELECT COALESCE(SUM(CASE WHEN v.type='OUT' THEN vl.qty ELSE -vl.qty END),0) FROM voucher_lines vl "
                          " JOIN vouchers v ON v.id=vl.voucher_id WHERE vl.item_id=i.id AND v.status='posted' "
                          " AND v.type IN ('OUT','RET') AND v.date >= ?) AS used_90 "
                          "FROM items i LEFT JOIN categories c ON c.id=i.category_id "
                          "WHERE i.active=1 AND i.min_qty > 0 AND i.qty <= i.min_qty ORDER BY (i.qty / i.min_qty), i.part_no", (d90,))
    for r in rows:
        target = r['max_qty'] if r['max_qty'] > r['min_qty'] else r['min_qty'] * 2
        r['suggested'] = max(round(target - r['qty'] - r['on_order'], 3), 0)
        r['monthly_use'] = round((r['used_90'] or 0) / 3.0, 2)
        r['est_cost'] = r['suggested'] * (r['last_cost'] or r['avg_cost'] or 0)
    return {'rows': rows, 'count': len(rows), 'est_total': sum(r['est_cost'] for r in rows)}


# ---------------------------------------------------------------- تقرير الصرف التفصيلي
def issues(conn, q):
    f, t = _period(q)
    where, params = ["v.status='posted'", "v.type IN ('OUT','RET')"], []
    where.append('1=1' + _dc('v.date', f, t, params))
    for key, col in (('machine_id', 'v.machine_id'), ('employee_id', 'v.employee_id'), ('user_id', 'v.created_by'),
                     ('category_id', 'i.category_id'), ('item_id', 'vl.item_id')):
        val = int_or_none(q.get(key))
        if val:
            where.append('%s=?' % col)
            params.append(val)
    mtype = text(q.get('machine_type'), 60)
    if mtype:
        where.append('m.type=?')
        params.append(mtype)
    site = text(q.get('site'), 100)
    if site:
        where.append('v.site=?')
        params.append(site)
    rows = all_rows(conn, "SELECT v.id AS voucher_id, v.no, v.date, v.time, v.type, m.code AS machine, m.type AS machine_type, v.site, "
                          "i.part_no, i.name, i.unit, COALESCE(c.name,'بدون فئة') AS category, %s AS qty, vl.unit_cost, %s AS total, "
                          "v.receiver_name, u.full_name AS issued_by, w.no AS wo_no, v.reason "
                          "FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id JOIN items i ON i.id=vl.item_id "
                          "LEFT JOIN machines m ON m.id=v.machine_id LEFT JOIN categories c ON c.id=i.category_id "
                          "LEFT JOIN users u ON u.id=v.created_by LEFT JOIN work_orders w ON w.id=v.wo_id "
                          "WHERE %s ORDER BY v.date DESC, v.time DESC, v.id DESC, vl.id LIMIT %d"
                    % (SIGNED_QTY, SIGNED_TOTAL, ' AND '.join(where), ROW_CAP + 1), params)
    rows, cut = _cap(rows)
    src = rows
    if cut:   # المجاميع من القاعدة على الفترة كاملة — لا من الأسطر المعروضة فقط
        src = all_rows(conn, "SELECT m.code AS machine, COALESCE(c.name,'بدون فئة') AS category, v.receiver_name, "
                             "u.full_name AS issued_by, v.site, SUM(%s) AS total, COUNT(*) AS n "
                             "FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id JOIN items i ON i.id=vl.item_id "
                             "LEFT JOIN machines m ON m.id=v.machine_id LEFT JOIN categories c ON c.id=i.category_id "
                             "LEFT JOIN users u ON u.id=v.created_by WHERE %s GROUP BY 1, 2, 3, 4, 5"
                       % (SIGNED_TOTAL, ' AND '.join(where)), params)

    def group(key):
        g = {}
        for r in src:
            g[r[key] or '—'] = g.get(r[key] or '—', 0) + r['total']
        return sorted([{'name': k, 'total': v} for k, v in g.items()], key=lambda x: -x['total'])

    return {'from': f, 'to': t, 'rows': rows, 'total': sum(r['total'] for r in src),
            'truncated': cut, 'row_count': sum(r['n'] for r in src) if cut else len(rows),
            'by_machine': group('machine'), 'by_category': group('category'), 'by_receiver': group('receiver_name'),
            'by_user': group('issued_by'), 'by_site': group('site')}


# ---------------------------------------------------------------- استهلاك الأصناف
def consumption(conn, q):
    f, t = _period(q)
    params = []
    dc = _dc('v.date', f, t, params)
    cc = ''
    cid = int_or_none(q.get('category_id'))
    if cid:
        cc = ' AND i.category_id=?'
        params.append(cid)
    rows = all_rows(conn, "SELECT i.id, i.part_no, i.name, i.unit, i.qty AS stock_qty, COALESCE(c.name,'بدون فئة') AS category, "
                          "SUM(%s) AS qty, SUM(%s) AS total, COUNT(DISTINCT v.machine_id) AS machines, "
                          "COUNT(DISTINCT CASE WHEN v.type='OUT' THEN v.id END) AS times "
                          "FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id JOIN items i ON i.id=vl.item_id "
                          "LEFT JOIN categories c ON c.id=i.category_id WHERE v.status='posted' AND v.type IN ('OUT','RET') %s %s "
                          "GROUP BY i.id ORDER BY SUM(%s) DESC LIMIT 500" % (SIGNED_QTY, SIGNED_TOTAL, dc, cc, SIGNED_TOTAL), params)
    return {'from': f, 'to': t, 'rows': rows, 'total': sum(r['total'] or 0 for r in rows)}


# ---------------------------------------------------------------- تقرير الاستلام والمشتريات
def receipts(conn, q):
    f, t = _period(q)
    where, params = ["v.status='posted'", "v.type='IN'"], []
    where.append('1=1' + _dc('v.date', f, t, params))
    sid = int_or_none(q.get('supplier_id'))
    if sid:
        where.append('v.supplier_id=?')
        params.append(sid)
    rows = all_rows(conn, "SELECT v.id AS voucher_id, v.no, v.date, COALESCE(s.name,'—') AS supplier, inv.invoice_no, p.no AS pr_no, "
                          "i.part_no, i.name, i.unit, vl.qty, vl.unit_cost, vl.total, u.full_name AS received_by "
                          "FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id JOIN items i ON i.id=vl.item_id "
                          "LEFT JOIN suppliers s ON s.id=v.supplier_id LEFT JOIN invoices inv ON inv.id=v.invoice_id "
                          "LEFT JOIN purchase_requests p ON p.id=v.pr_id LEFT JOIN users u ON u.id=v.created_by "
                          "WHERE %s ORDER BY v.date DESC, v.id DESC, vl.id LIMIT %d" % (' AND '.join(where), ROW_CAP + 1), params)
    rows, cut = _cap(rows)
    src = rows if not cut else all_rows(conn, "SELECT COALESCE(s.name,'—') AS supplier, SUM(vl.total) AS total, COUNT(*) AS n "
                                              "FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id "
                                              "LEFT JOIN suppliers s ON s.id=v.supplier_id WHERE %s GROUP BY 1" % ' AND '.join(where), params)
    g = {}
    for r in src:
        g[r['supplier']] = g.get(r['supplier'], 0) + r['total']
    return {'from': f, 'to': t, 'rows': rows, 'total': sum(r['total'] for r in src),
            'truncated': cut, 'row_count': sum(r['n'] for r in src) if cut else len(rows),
            'by_supplier': sorted([{'name': k, 'total': v} for k, v in g.items()], key=lambda x: -x['total'])}


# ---------------------------------------------------------------- سجل الفواتير
def invoices(conn, q):
    from .core import list_invoices
    rows = list_invoices(conn, dict(q, limit=5000))
    # سجل فواتير فقط: الاستحقاق والسداد تتابعهما إدارة الشركة
    live = [r for r in rows if r['status'] != 'cancelled']
    return {'rows': rows, 'totals': {'total': sum(r['total'] for r in live), 'received': sum(r['received_value'] or 0 for r in live)}}


# ---------------------------------------------------------------- الأصناف الراكدة
def slow_moving(conn, q):
    days = max(1, int_or(q.get('days'), 180))
    cutoff = add_days(today(), -days)
    rows = all_rows(conn, "SELECT i.id, i.part_no, i.name, i.unit, i.location, i.qty, i.avg_cost, i.qty*i.avg_cost AS value, "
                          "COALESCE(c.name,'بدون فئة') AS category, "
                          "(SELECT MAX(v.date) FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id WHERE vl.item_id=i.id "
                          " AND v.type='OUT' AND v.status='posted') AS last_issue, "
                          "(SELECT MAX(v.date) FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id WHERE vl.item_id=i.id "
                          " AND v.type IN ('IN','OPEN') AND v.status='posted') AS last_receipt "
                          "FROM items i LEFT JOIN categories c ON c.id=i.category_id WHERE i.active=1 AND i.qty > 0")
    t = today()
    out = []
    for r in rows:
        if r['last_issue'] and r['last_issue'] >= cutoff:
            continue
        ref = r['last_issue'] or r['last_receipt']
        r['idle_days'] = _days_between(ref, t) if ref else None
        out.append(r)
    out.sort(key=lambda x: -x['value'])
    return {'days': days, 'rows': out, 'total_value': sum(r['value'] for r in out)}


# ---------------------------------------------------------------- أوامر العمل والإنجازات
def purchase_requests(conn, q):
    from .core import list_prs
    rows = list_prs(conn, dict(q, limit=5000))
    f, t = _period(q)
    if f:
        rows = [r for r in rows if r['date'] >= f]
    if t:
        rows = [r for r in rows if r['date'] <= t]
    by = {}
    for r in rows:
        by[r['status']] = by.get(r['status'], 0) + 1
    return {'rows': rows, 'by_status': [{'status': k, 'label': PR_STATUS.get(k, k), 'count': v} for k, v in by.items()],
            'est_total': sum(r['est_total'] or 0 for r in rows if r['status'] not in ('rejected', 'cancelled'))}


# ---------------------------------------------------------------- سجل العمليات
def audit(conn, q):
    f, t = _period(q)
    params = []
    dc = _dc('substr(a.ts,1,10)', f, t, params)
    uc = ''
    uid = int_or_none(q.get('user_id'))
    if uid:
        uc = ' AND a.user_id=?'
        params.append(uid)
    return {'rows': all_rows(conn, 'SELECT a.*, u.full_name AS user_name FROM audit_log a LEFT JOIN users u ON u.id=a.user_id '
                                   'WHERE 1=1 %s %s ORDER BY a.id DESC LIMIT 3000' % (dc, uc), params)}


# ---------------------------------------------------------------- حركة يومية
def daily(conn, q):
    d = valid_date(q.get('date') or today(), 'التاريخ')
    rows = all_rows(conn, "SELECT v.id, v.no, v.type, v.time, v.total, v.status, v.receiver_name, m.code AS machine_code, "
                          "s.name AS supplier, u.full_name AS created_by_name, "
                          "(SELECT COUNT(*) FROM voucher_lines WHERE voucher_id=v.id) AS lines_count FROM vouchers v "
                          "LEFT JOIN machines m ON m.id=v.machine_id LEFT JOIN suppliers s ON s.id=v.supplier_id "
                          "LEFT JOIN users u ON u.id=v.created_by WHERE v.date=? ORDER BY v.time, v.id", (d,))
    sums = {}
    for r in rows:
        if r['status'] == 'posted':
            sums[r['type']] = sums.get(r['type'], 0) + r['total']
    return {'date': d, 'rows': rows, 'sums': [{'type': k, 'label': VTYPES[k], 'total': v} for k, v in sums.items()]}


# ---------------------------------------------------------------- أقسام المستودع (فلاتر، زيوت، إطارات...)
def section(conn, q):
    from .core import SECTIONS, list_items
    key = text(q.get('section'))
    if key not in SECTIONS:
        raise AppError('القسم غير موجود', 404)
    f, t = _period(q)
    if not f and not t:
        f = add_days(today(), -89)
    items = list_items(conn, {'section': key, 'limit': 2000, 'sort': 'part_no'})['rows']
    params = [key]
    dc = _dc('v.date', f, t, params)
    base = ("FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id JOIN items i ON i.id=vl.item_id "
            "JOIN categories c ON c.id=i.category_id LEFT JOIN machines m ON m.id=v.machine_id "
            "WHERE c.section=? AND v.status='posted' AND v.type IN ('OUT','RET') %s" % dc)
    by_machine = all_rows(conn, "SELECT m.id, m.code, m.type, m.plate_no, SUM(%s) AS qty, SUM(%s) AS total %s GROUP BY m.id ORDER BY SUM(%s) DESC"
                          % (SIGNED_QTY, SIGNED_TOTAL, base, SIGNED_TOTAL), params)
    by_item = all_rows(conn, "SELECT i.id, i.part_no, i.name, i.unit, i.brand, SUM(%s) AS qty, SUM(%s) AS total %s GROUP BY i.id ORDER BY SUM(%s) DESC"
                       % (SIGNED_QTY, SIGNED_TOTAL, base, SIGNED_QTY), params)
    by_mi = all_rows(conn, "SELECT m.code, i.part_no, i.name, i.unit, SUM(%s) AS qty, SUM(%s) AS total %s GROUP BY m.id, i.id ORDER BY m.code, i.part_no"
                     % (SIGNED_QTY, SIGNED_TOTAL, base), params)
    recent = all_rows(conn, "SELECT v.id AS voucher_id, v.no, v.date, v.time, v.type, m.code AS machine, m.plate_no, i.part_no, i.name, i.unit, "
                            "%s AS qty, %s AS total, v.receiver_name, vl.notes %s ORDER BY v.date DESC, v.time DESC, v.id DESC LIMIT 60"
                      % (SIGNED_QTY, SIGNED_TOTAL, base), params)
    groups = {}
    for it in items:
        g = groups.setdefault(it['group_key'], {'key': it['group_key'], 'ref': it['oem_ref'] or it['part_no'], 'name': it['name'],
                                                'unit': it['unit'], 'qty': 0, 'value': 0, 'members': [], 'min_qty': 0})
        g['members'].append({'id': it['id'], 'part_no': it['part_no'], 'brand': it['brand'], 'qty': it['qty'], 'location': it['location'],
                             'avg_cost': it['avg_cost']})
        g['qty'] += it['qty'] if it['active'] else 0
        g['value'] += it['value'] or 0
        g['min_qty'] = max(g['min_qty'], it['min_qty'] or 0)
        if not it['oem_ref']:
            g['name'] = it['name']
    out = {'section': key, 'label': SECTIONS[key], 'from': f, 'to': t, 'items': items,
           'groups': sorted(groups.values(), key=lambda g: g['ref']),
           'kpis': {'count': len(items), 'qty': sum(i['qty'] for i in items), 'value': sum(i['value'] or 0 for i in items),
                    'low': sum(1 for i in items if i['min_qty'] and i['qty'] <= i['min_qty']),
                    'used_qty': sum(r['qty'] or 0 for r in by_item), 'used_value': sum(r['total'] or 0 for r in by_item)},
           'by_machine': by_machine, 'by_item': by_item, 'by_machine_item': by_mi, 'recent': recent}
    if key == 'tires':
        from . import units
        out['tires'] = units.tire_life(conn, {})
        out['units_summary'] = units.summary(conn)['tires']
    return out


# ---------------------------------------------------------------- بطاقة حركة مادة
def item_card(conn, q):
    """بطاقة حركة صنف برقمه: رصيد أول المدة + كل الحركات بالتاريخ والوقت + الرصيد الجاري + رصيد آخر المدة"""
    from .core import find_item_by_code
    iid = int_or_none(q.get('item_id'))
    it = one(conn, 'SELECT * FROM items WHERE id=?', (iid,)) if iid else find_item_by_code(conn, q.get('part_no'))
    if not it:
        raise AppError('لا يوجد صنف بهذا الرقم')
    f, t = _period(q)
    item = one(conn, "SELECT i.*, COALESCE(c.name,'') AS category, i.qty*i.avg_cost AS value FROM items i "
                     "LEFT JOIN categories c ON c.id=i.category_id WHERE i.id=?", (it['id'],))
    opening = 0.0
    if f:
        opening = scalar(conn, 'SELECT COALESCE(SUM(qty_in-qty_out),0) FROM stock_ledger WHERE item_id=? AND substr(ts,1,10) < ?',
                         (it['id'], f)) or 0
    params = [it['id']]
    dc = _dc('substr(l.ts,1,10)', f, t, params)
    rows = all_rows(conn, "SELECT l.id, l.ts, l.qty_in, l.qty_out, l.unit_cost, l.avg_cost, l.note, v.id AS voucher_id, v.no, v.type, "
                          "v.status, v.receiver_name, v.reason, COALESCE(m.code,'') AS machine, COALESCE(s.name,'') AS supplier, "
                          "COALESCE(u.full_name,'') AS user_name, COALESCE(w.no,'') AS wo_no "
                          "FROM stock_ledger l LEFT JOIN vouchers v ON v.id=l.voucher_id LEFT JOIN machines m ON m.id=v.machine_id "
                          "LEFT JOIN suppliers s ON s.id=v.supplier_id LEFT JOIN users u ON u.id=l.user_id "
                          "LEFT JOIN work_orders w ON w.id=v.wo_id WHERE l.item_id=? %s ORDER BY l.ts, l.id" % dc, params)
    bal = opening
    tin = tout = 0.0
    for r in rows:
        bal += (r['qty_in'] or 0) - (r['qty_out'] or 0)
        tin += r['qty_in'] or 0
        tout += r['qty_out'] or 0
        r['balance'] = round(bal, 6)
        r['date'], r['time'] = r['ts'][:10], r['ts'][11:16]
        lbl = VTYPES.get(r['type'], r['type'] or '')
        r['kind'] = ('إلغاء ' + lbl) if (r['note'] or '').startswith('إلغاء') else lbl
        r['party'] = r['machine'] or r['supplier'] or ''
        r['move_value'] = ((r['qty_in'] or 0) + (r['qty_out'] or 0)) * (r['unit_cost'] or 0)
    return {'item': item, 'from': f, 'to': t, 'opening': opening, 'total_in': tin, 'total_out': tout, 'closing': round(bal, 6),
            'rows': rows, 'count': len(rows)}


# ---------------------------------------------------------------- الصرف لجهات خارجية
def external(conn, q):
    from .core import PARTY_KINDS
    f, t = _period(q)
    where, params = ["v.type='EXT'", "v.status='posted'"], []
    where.append('1=1' + _dc('v.date', f, t, params))
    pk = text(q.get('party_kind'))
    if pk in PARTY_KINDS:
        where.append('v.party_kind=?')
        params.append(pk)
    party = text(q.get('party'), 200)
    if party:
        where.append('v.party_name=?')
        params.append(party)
    rows = all_rows(conn, "SELECT v.id AS voucher_id, v.no, v.date, v.time, v.party_kind, v.party_name, v.party_ref, v.ext_machine, "
                          "v.receiver_name, v.recoverable, v.settled, v.settle_note, u.full_name AS issued_by, i.part_no, i.name, i.unit, "
                          "vl.qty, vl.unit_cost, vl.total FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id "
                          "JOIN items i ON i.id=vl.item_id LEFT JOIN users u ON u.id=v.created_by WHERE %s "
                          "ORDER BY v.date DESC, v.id DESC LIMIT %d" % (' AND '.join(where), ROW_CAP + 1), params)
    rows, cut = _cap(rows)
    parties = {}
    if cut:   # المجاميع من القاعدة على الفترة كاملة
        for r in all_rows(conn, "SELECT v.party_name, MIN(v.party_kind) AS party_kind, SUM(vl.total) AS total, "
                                "COUNT(DISTINCT v.id) AS vouchers, COUNT(*) AS n FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id "
                                "WHERE %s GROUP BY v.party_name" % ' AND '.join(where), params):
            parties[r['party_name']] = {'name': r['party_name'], 'kind': r['party_kind'], 'total': r['total'], 'vouchers': r['vouchers'], 'n': r['n']}
    else:
        for r in rows:
            p = parties.setdefault(r['party_name'], {'name': r['party_name'], 'kind': r['party_kind'], 'total': 0, 'vouchers': set()})
            p['total'] += r['total']
            p['vouchers'].add(r['voucher_id'])
        for p in parties.values():
            p['vouchers'] = len(p['vouchers'])
    n_all = sum(p.pop('n', 0) for p in parties.values()) if cut else len(rows)
    names = [r['party_name'] for r in all_rows(conn, "SELECT DISTINCT party_name FROM vouchers WHERE type='EXT' AND status='posted' "
                                                     "AND party_name<>'' ORDER BY party_name")]
    # الكشف الدوري لإدارة الشركة: المواد وتاريخها وسنداتها وقيمتها — الخصم من مستخلص الجهة تتولاه الإدارة
    return {'from': f, 'to': t, 'rows': rows, 'total': sum(p['total'] for p in parties.values()) if cut else sum(r['total'] for r in rows), 'parties': names,
            'truncated': cut, 'row_count': n_all,
            'by_party': sorted(parties.values(), key=lambda x: -x['total'])}



# ---------------------------------------------------------------- التكاليف حسب الخام / موقع العمل
def site_cost(conn, q):
    f, t = _period(q)
    S = "COALESCE(NULLIF(%s,''),'غير محدد')"
    params = []
    dc = _dc('v.date', f, t, params)
    parts = all_rows(conn, "SELECT " + (S % 'v.site') + " AS site, SUM(CASE WHEN v.type='OUT' THEN v.total ELSE -v.total END) AS parts, "
                           "COUNT(DISTINCT CASE WHEN v.type='OUT' THEN v.id END) AS vouchers, COUNT(DISTINCT v.machine_id) AS machines "
                           "FROM vouchers v WHERE v.status='posted' AND v.type IN ('OUT','RET') AND v.lube_point_id IS NULL %s GROUP BY 1" % dc, params)
    lparams = []
    ldc = _dc('e.date', f, t, lparams)
    lube = all_rows(conn, "SELECT " + (S % "COALESCE(NULLIF(m.site,''), pt.site)") + " AS site, SUM(e.cost) AS c FROM lube_entries e JOIN machines m ON m.id=e.machine_id "
                          "LEFT JOIN lube_points pt ON pt.id=e.point_id WHERE e.status='active' %s GROUP BY 1" % ldc, lparams)
    gparams = []
    gdc = _dc('v.date', f, t, gparams)
    lube += all_rows(conn, "SELECT " + (S % 'pt.site') + " AS site, SUM(vl.total) AS c FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id "
                           "JOIN lube_points pt ON pt.id=v.lube_point_id JOIN fluids fl ON fl.item_id=vl.item_id AND fl.track_liters=0 "
                           "WHERE v.status='posted' AND v.type='OUT' %s GROUP BY 1" % gdc, gparams)
    wparams = []
    wdc = _dc('w.date', f, t, wparams)
    wos = all_rows(conn, "SELECT " + (S % 'm.site') + " AS site, SUM(w.cost) AS external, COUNT(*) AS wcs FROM work_completions w "
                         "LEFT JOIN machines m ON m.id=w.machine_id WHERE w.status='active' AND w.repair_event_id IS NULL AND w.cost>0 %s "
                         "GROUP BY 1" % wdc, wparams)
    uparams = []
    udc = _dc('e.date', f, t, uparams)
    units_c = all_rows(conn, "SELECT " + (S % 'e.site') + " AS site, SUM(e.cost) AS cost FROM unit_events e "
                             "WHERE e.type='mount' AND e.voucher_id IS NULL %s GROUP BY 1" % udc, uparams)
    rows = {}
    for r in parts:
        rows.setdefault(r['site'], {'site': r['site']}).update(parts=r['parts'] or 0, vouchers=r['vouchers'], machines=r['machines'])
    for r in wos:
        rows.setdefault(r['site'], {'site': r['site']}).update(external=r['external'] or 0, wcs=r['wcs'])
    for r in units_c:
        rows.setdefault(r['site'], {'site': r['site']}).update(repaired_units=r['cost'] or 0)
    for r in lube:
        x = rows.setdefault(r['site'], {'site': r['site']})
        x['lube'] = (x.get('lube') or 0) + (r['c'] or 0)
    out = []
    for r in rows.values():
        for k in ('parts', 'external', 'repaired_units', 'lube'):
            r[k] = r.get(k) or 0
        for k in ('vouchers', 'machines', 'wcs'):
            r[k] = r.get(k) or 0
        r['total'] = r['parts'] + r['external'] + r['repaired_units'] + r['lube']
        out.append(r)
    grand = sum(r['total'] for r in out)
    for r in out:
        r['share'] = (r['total'] / grand * 100) if grand else None
    out.sort(key=lambda x: -x['total'])
    p2 = []
    dc2 = _dc('v.date', f, t, p2)
    by_machine = all_rows(conn, "SELECT " + (S % 'v.site') + " AS site, m.id, m.code, m.type, m.plate_no, "
                                "SUM(CASE WHEN v.type='OUT' THEN v.total ELSE -v.total END) AS total "
                                "FROM vouchers v JOIN machines m ON m.id=v.machine_id WHERE v.status='posted' AND v.type IN ('OUT','RET') %s "
                                "GROUP BY 1, m.id ORDER BY 1, total DESC" % dc2, p2)
    p3 = []
    dc3 = _dc('v.date', f, t, p3)
    by_category = all_rows(conn, "SELECT " + (S % 'v.site') + " AS site, COALESCE(c.name,'بدون فئة') AS category, "
                                 "SUM(CASE WHEN v.type='OUT' THEN vl.total ELSE -vl.total END) AS total "
                                 "FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id JOIN items i ON i.id=vl.item_id "
                                 "LEFT JOIN categories c ON c.id=i.category_id WHERE v.status='posted' AND v.type IN ('OUT','RET') %s "
                                 "GROUP BY 1, 2 ORDER BY 1, total DESC" % dc3, p3)
    p4 = []
    dc4 = _dc('v.date', f, t, p4)
    by_month = all_rows(conn, "SELECT substr(v.date,1,7) AS month, " + (S % 'v.site') + " AS site, "
                              "SUM(CASE WHEN v.type='OUT' THEN v.total ELSE -v.total END) AS total FROM vouchers v "
                              "WHERE v.status='posted' AND v.type IN ('OUT','RET') %s GROUP BY 1, 2 ORDER BY 1" % dc4, p4)
    totals = {k: sum(r[k] for r in out) for k in ('parts', 'external', 'repaired_units', 'lube', 'total')}
    return {'from': f, 'to': t, 'rows': out, 'totals': totals, 'by_machine': by_machine, 'by_category': by_category, 'by_month': by_month}

# ================================================================ مركز الكلف: كل الكلف في سجل واحد ثم تجميعها حسب تصنيف أو تصنيفين
SECTION_AR = {'filters': 'الفلاتر', 'oils': 'الزيوت والشحوم', 'tires': 'الإطارات', 'parts': 'قطع الغيار', 'consumables': 'المواد الاستهلاكية', 'tools': 'العِدد والأدوات'}
COST_KINDS = {'parts': 'مواد مصروفة', 'lube': 'زيوت وسوائل (نقاط التزويد)', 'services': 'خدمات خارجية (إنجازات عمل)', 'units': 'وحدات مُصلحة مركّبة',
              'ext': 'صرف لجهات خارجية', 'received': 'مواد مستلمة من الموردين', 'repairs': 'إصلاحات لدى الموردين'}
COST_DIMS = {'ops': ('machine', 'mtype', 'site', 'section', 'category', 'month', 'kind'),
             'purchases': ('supplier', 'month', 'section', 'category', 'kind')}


def _cost_ledger(conn, f, t, mode):
    """One row per cost entry: {date, kind, machine_id, machine, mtype, site, section, category(+_en), supplier_id, supplier, amount}."""
    out = []
    unk = 'غير محدد'

    def add(r, **kw):
        row = {'date': r.get('date') or '', 'machine_id': None, 'machine': None, 'mtype': None, 'site': None, 'section': None,
               'category': None, 'category_en': None, 'supplier_id': None, 'supplier': None}
        row.update(kw)
        out.append(row)
    if mode == 'ops':
        p = []
        dc = _dc('v.date', f, t, p)
        for r in all_rows(conn, "SELECT v.date, v.type, v.machine_id, m.code, m.type AS mtype, COALESCE(NULLIF(v.site,''), m.site) AS site, "
                                "v.party_name, c.name AS category, c.name_en AS category_en, c.section, SUM(vl.total) AS total "
                                "FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id JOIN items i ON i.id=vl.item_id "
                                "LEFT JOIN categories c ON c.id=i.category_id LEFT JOIN machines m ON m.id=v.machine_id "
                                "WHERE v.status='posted' AND v.type IN ('OUT','RET','EXT') AND v.lube_point_id IS NULL %s GROUP BY v.id, c.id" % dc, p):
            ext = r['type'] == 'EXT' or (r['type'] == 'RET' and not r['machine_id'] and r['party_name'])
            amount = (r['total'] or 0) * (-1 if r['type'] == 'RET' else 1)
            if ext:
                add(r, kind='ext', machine='جهة خارجية: %s' % (r['party_name'] or unk), site=r['site'], section=r['section'],
                    category=r['category'], category_en=r['category_en'], amount=amount)
            else:
                add(r, kind='parts', machine_id=r['machine_id'], machine=r['code'] or 'بدون آلية (مصروف عام)', mtype=r['mtype'],
                    site=r['site'], section=r['section'], category=r['category'], category_en=r['category_en'], amount=amount)
        # الزيوت والسوائل: باللتر على الآليات من نقاط التزويد، والشحم (يُتابع بالبرميل) على النقطة نفسها
        p = []
        dc = _dc('e.date', f, t, p)
        for r in all_rows(conn, "SELECT e.date, e.machine_id, m.code, m.type AS mtype, COALESCE(NULLIF(m.site,''), pt.site) AS site, SUM(e.cost) AS c "
                                "FROM lube_entries e JOIN machines m ON m.id=e.machine_id LEFT JOIN lube_points pt ON pt.id=e.point_id "
                                "WHERE e.status='active' AND e.cost>0 %s GROUP BY e.date, e.machine_id" % dc, p):
            add(r, kind='lube', machine_id=r['machine_id'], machine=r['code'], mtype=r['mtype'], site=r['site'], section='oils', amount=r['c'])
        p = []
        dc = _dc('v.date', f, t, p)
        for r in all_rows(conn, "SELECT v.date, pt.name AS point, pt.site, SUM(vl.total) AS c FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id "
                                "JOIN lube_points pt ON pt.id=v.lube_point_id JOIN fluids fl ON fl.item_id=vl.item_id AND fl.track_liters=0 "
                                "WHERE v.status='posted' AND v.type='OUT' %s GROUP BY v.id" % dc, p):
            add(r, kind='lube', machine='نقطة تزويد: %s' % r['point'], site=r['site'], section='oils', amount=r['c'])
        p = []
        dc = _dc('w.date', f, t, p)
        for r in all_rows(conn, "SELECT w.date, w.machine_id, m.code, m.type AS mtype, m.site, w.cost FROM work_completions w "
                                "LEFT JOIN machines m ON m.id=w.machine_id WHERE w.status='active' AND w.repair_event_id IS NULL AND w.cost>0 %s" % dc, p):
            add(r, kind='services', amount=r['cost'], machine_id=r['machine_id'], machine=r['code'] or 'بدون آلية (مصروف عام)',
                mtype=r['mtype'], site=r['site'])
        p = []
        dc = _dc('e.date', f, t, p)
        for r in all_rows(conn, "SELECT e.date, e.machine_id, m.code, m.type AS mtype, COALESCE(NULLIF(e.site,''), m.site) AS site, e.cost, "
                                "c.name AS category, c.name_en AS category_en, c.section FROM unit_events e JOIN units u ON u.id=e.unit_id "
                                "LEFT JOIN machines m ON m.id=e.machine_id LEFT JOIN items i ON i.id=u.item_id "
                                "LEFT JOIN categories c ON c.id=i.category_id "
                                "WHERE e.type='mount' AND e.voucher_id IS NULL AND e.cost>0 %s" % dc, p):
            add(r, kind='units', machine_id=r['machine_id'], machine=r['code'] or 'بدون آلية (مصروف عام)', mtype=r['mtype'], site=r['site'],
                section=r['section'] or ('tires' if r['category'] is None else None), category=r['category'], category_en=r['category_en'],
                amount=r['cost'])
    else:
        p = []
        dc = _dc('v.date', f, t, p)
        for r in all_rows(conn, "SELECT v.date, v.supplier_id, s.name AS supplier, c.name AS category, c.name_en AS category_en, c.section, "
                                "SUM(vl.total) AS total FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id JOIN items i ON i.id=vl.item_id "
                                "LEFT JOIN categories c ON c.id=i.category_id LEFT JOIN suppliers s ON s.id=v.supplier_id "
                                "WHERE v.status='posted' AND v.type='IN' %s GROUP BY v.id, c.id" % dc, p):
            add(r, kind='received', supplier_id=r['supplier_id'], supplier=r['supplier'] or unk, section=r['section'],
                category=r['category'], category_en=r['category_en'], amount=r['total'] or 0)
        p = []
        dc = _dc('e.date', f, t, p)
        for r in all_rows(conn, "SELECT e.date, e.supplier_id, COALESCE(s.name, NULLIF(e.vendor_name,'')) AS supplier, e.cost, "
                                "c.name AS category, c.name_en AS category_en, c.section FROM unit_events e JOIN units u ON u.id=e.unit_id "
                                "LEFT JOIN suppliers s ON s.id=e.supplier_id LEFT JOIN items i ON i.id=u.item_id "
                                "LEFT JOIN categories c ON c.id=i.category_id WHERE e.type='repair_return' AND e.cost>0 %s" % dc, p):
            add(r, kind='repairs', supplier_id=r['supplier_id'], supplier=r['supplier'] or unk, section=r['section'],
                category=r['category'], category_en=r['category_en'], amount=r['cost'])
    return out


def _dim(r, d):
    """(key, label, extra) of a ledger row on one dimension."""
    if d == 'machine':
        return (str(r['machine_id']) if r['machine_id'] else 'x:' + (r['machine'] or ''), r['machine'] or 'غير محدد',
                {'machine_id': r['machine_id']})
    if d == 'mtype':
        v = r['mtype'] or ('جهات خارجية' if r['kind'] == 'ext' else 'غير محدد')
        return v, v, {}
    if d == 'site':
        v = r['site'] or 'غير محدد'
        return v, v, {}
    if d == 'section':
        return (r['section'] or '-', SECTION_AR.get(r['section'], 'بدون قسم (عمالة وخدمات)' if not r['section'] else r['section']), {})
    if d == 'category':
        return r['category'] or '-', r['category'] or 'بدون فئة (عمالة وخدمات)', {'label_en': r['category_en']}
    if d == 'month':
        return r['date'][:7], r['date'][:7], {}
    if d == 'kind':
        return r['kind'], COST_KINDS[r['kind']], {}
    if d == 'supplier':
        return (str(r['supplier_id']) if r['supplier_id'] else 's:' + (r['supplier'] or ''), r['supplier'] or 'غير محدد', {})
    raise AppError('تصنيف غير معروف')


def cost_center(conn, q):
    f, t = _period(q)
    mode = q.get('mode') if q.get('mode') in COST_DIMS else 'ops'
    dims = COST_DIMS[mode]
    by = q.get('by') if q.get('by') in dims else dims[0]
    by2 = q.get('by2') if q.get('by2') in dims and q.get('by2') != by else ''
    rows = _cost_ledger(conn, f, t, mode)
    flt = {k: q.get(k) for k in ('machine', 'mtype', 'site', 'section', 'category', 'kind', 'supplier') if q.get(k) not in (None, '')}
    if flt:
        rows = [r for r in rows if all(_dim(r, k)[0] == str(v) for k, v in flt.items())]
    groups, cols, kinds = {}, {}, {}
    for r in rows:
        k1, l1, x1 = _dim(r, by)
        g = groups.get(k1)
        if not g:
            g = groups[k1] = dict({'key': k1, 'label': l1, 'total': 0.0, 'cells': {}}, **x1)
        g['total'] += r['amount']
        kinds[r['kind']] = kinds.get(r['kind'], 0.0) + r['amount']
        if by2:
            k2, l2, x2 = _dim(r, by2)
            c = cols.get(k2)
            if not c:
                c = cols[k2] = dict({'key': k2, 'label': l2, 'total': 0.0}, **x2)
            c['total'] += r['amount']
            g['cells'][k2] = g['cells'].get(k2, 0.0) + r['amount']
    out = list(groups.values())
    out.sort(key=(lambda x: x['key']) if by == 'month' else (lambda x: -x['total']))
    columns = list(cols.values())
    if by2 == 'month':
        columns.sort(key=lambda x: x['key'])
    else:
        columns.sort(key=lambda x: -x['total'])
        if len(columns) > 12:                     # keep the table readable: the 11 largest + "others"
            keep = {c['key'] for c in columns[:11]}
            other = {'key': '__other', 'label': 'أخرى', 'total': sum(c['total'] for c in columns[11:])}
            for g in out:
                g['cells']['__other'] = sum(v for k, v in g['cells'].items() if k not in keep)
                g['cells'] = {k: v for k, v in g['cells'].items() if k in keep or k == '__other'}
            columns = columns[:11] + [other]
    grand = sum(g['total'] for g in out)
    for g in out:
        g['share'] = (g['total'] / grand * 100) if grand else None
    return {'from': f, 'to': t, 'mode': mode, 'by': by, 'by2': by2, 'dims': list(dims), 'rows': out, 'columns': columns,
            'total': grand, 'entries': len(rows),
            'kinds': [{'key': k, 'label': COST_KINDS[k], 'total': v} for k, v in sorted(kinds.items(), key=lambda x: -x[1])]}


REPORTS = {
    'site-cost': site_cost, 'cost-center': cost_center,
    'machine-cost': machine_cost, 'machines-cost': machines_cost, 'stock': stock, 'low-stock': low_stock,
    'issues': issues, 'consumption': consumption, 'receipts': receipts, 'invoices': invoices,
    'slow-moving': slow_moving, 'purchase-requests': purchase_requests,
    'audit': audit, 'daily': daily, 'item-card': item_card, 'section': section, 'external': external,
}
