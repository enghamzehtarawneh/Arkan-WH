# -*- coding: utf-8 -*-
"""كلفة الآلية — تعريف واحد يستخدمه كل من يعرض كلفة آلية (بطاقة الآلية، قائمة الآليات، تقارير الكلفة، عيد).

الكلفة = قطع (صرف − إرجاع) + خدمات خارجية (إنجازات عمل غير مرتبطة بإرسال قطعة) + قطع مصلّحة/مستعملة (عند التركيب) + زيوت وسوائل (باللتر).
بند كلفة جديد يُضاف هنا فقط."""
from .db import all_rows

PARTS = ('parts', 'external', 'repaired_units', 'lube')


def _dc(col, f, t, params):
    c = ''
    if f:
        c += ' AND %s >= ?' % col
        params.append(f)
    if t:
        c += ' AND %s <= ?' % col
        params.append(t)
    return c


def _in(col, mids, params):
    if mids is None:
        return ''
    ids = [int(m) for m in mids] or [0]
    params.extend(ids)
    return ' AND %s IN (%s)' % (col, ','.join('?' * len(ids)))


def machine_costs(conn, f='', t='', site='', mids=None):
    """{machine_id: {parts, vouchers, external, wcs, repaired_units, lube, total}} للفترة [f, t] (فارغ = بلا حد).
    site: موقع الصرف للقطع، وموقع الآلية للخدمات، وموقع التركيب للقطع المصلّحة (كما في تقرير كلفة الآليات)."""
    out = {}

    def slot(mid):
        return out.setdefault(mid, {'parts': 0.0, 'vouchers': 0, 'external': 0.0, 'wcs': 0, 'repaired_units': 0.0, 'lube': 0.0})

    p = []
    sql = ("SELECT v.machine_id AS mid, COALESCE(SUM(CASE WHEN v.type='OUT' THEN v.total ELSE -v.total END),0) AS c, "
           "COUNT(DISTINCT CASE WHEN v.type='OUT' THEN v.id END) AS n FROM vouchers v "
           "WHERE v.status='posted' AND v.type IN ('OUT','RET') AND v.machine_id IS NOT NULL")
    sql += _dc('v.date', f, t, p)
    if site:
        sql += ' AND v.site=?'
        p.append(site)
    sql += _in('v.machine_id', mids, p) + ' GROUP BY v.machine_id'
    for r in all_rows(conn, sql, p):
        s = slot(r['mid'])
        s['parts'], s['vouchers'] = r['c'] or 0, r['n'] or 0

    p = []
    sql = ("SELECT w.machine_id AS mid, SUM(w.cost) AS c, COUNT(*) AS n FROM work_completions w JOIN machines m ON m.id=w.machine_id "
           "WHERE w.status='active' AND w.repair_event_id IS NULL AND w.cost>0")
    sql += _dc('w.date', f, t, p)
    if site:
        sql += ' AND m.site=?'
        p.append(site)
    sql += _in('w.machine_id', mids, p) + ' GROUP BY w.machine_id'
    for r in all_rows(conn, sql, p):
        s = slot(r['mid'])
        s['external'], s['wcs'] = r['c'] or 0, r['n'] or 0

    p = []
    sql = "SELECT e.machine_id AS mid, SUM(e.cost) AS c FROM unit_events e WHERE e.type='mount' AND e.voucher_id IS NULL"
    sql += _dc('e.date', f, t, p)
    if site:
        sql += ' AND e.site=?'
        p.append(site)
    sql += _in('e.machine_id', mids, p) + ' GROUP BY e.machine_id'
    for r in all_rows(conn, sql, p):
        if r['mid'] is not None:
            slot(r['mid'])['repaired_units'] = r['c'] or 0

    p = []
    sql = "SELECT machine_id AS mid, SUM(cost) AS c FROM lube_entries WHERE status='active'"
    sql += _dc('date', f, t, p)
    sql += _in('machine_id', mids, p) + ' GROUP BY machine_id'
    for r in all_rows(conn, sql, p):
        if r['mid'] is not None:
            slot(r['mid'])['lube'] = r['c'] or 0

    for s in out.values():
        s['total'] = sum(s[k] for k in PARTS)
    return out


def empty():
    return {'parts': 0.0, 'vouchers': 0, 'external': 0.0, 'wcs': 0, 'repaired_units': 0.0, 'lube': 0.0, 'total': 0.0}


def machine_total(conn, mid, f='', t=''):
    """إجمالي كلفة آلية واحدة للفترة"""
    return machine_costs(conn, f, t, mids=[mid]).get(mid, empty())['total']
