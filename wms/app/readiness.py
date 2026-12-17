# -*- coding: utf-8 -*-
"""جاهزية البيانات (قراءة فقط): ثغرات في بيانات الأصناف والآليات تُضعف التكلفة والتنبيهات والتخطيط.
- لا يغيّر أي بيانات. التصحيح من شاشة الصنف أو الآلية نفسها.
- «تجاهل» سطر يُحفظ في مفتاح إعدادات واحد (readiness_ignored) بصيغة JSON، بلا جدول جديد.
- كل ما يُرجعه للواجهة مفاتيح وأرقام، والنصوص تكتبها الواجهة (حتى تُترجم)."""
import json

from . import pm
from .core import EPS, AppError, audit, get_settings, has, int_or_none, set_setting, text
from .db import all_rows, one

SETTING = 'readiness_ignored'
# ترتيب البنود في الصفحة. kind: item أو machine (ما يفتحه السطر)
CHECKS = (('unpriced', 'item'), ('no_min', 'item'), ('no_plan', 'machine'), ('no_model_rate', 'machine'), ('no_loc', 'item'))
KIND = dict(CHECKS)
MAX_ROWS = 1000         # سقف الأسطر المعروضة لكل بند (العدد الكامل يبقى صحيحاً)
# آليات «مركز كلفة» ليست معدات: لا خطة صيانة ولا موديل ولا عداد لها
MACHINE_WHERE = "m.active=1 AND COALESCE(m.fleet,'heavy')<>'cost_center'"


def allowed(user):
    """الصفحة والتجاهل: من يدير الأصناف أو الآليات (نفس صلاحية شاشة استيراد البيانات)"""
    return has(user, 'items_manage', 'machines_manage')


def card_for(user):
    """بطاقة «مهام اليوم»: مدير الصيانة ومن يملك إدارة الأصناف"""
    return has(user, 'items_manage') or user.get('role') == 'maint_manager'


def need_allowed(user):
    if not allowed(user):
        raise AppError('ليست لديك صلاحية: إدارة الأصناف أو إدارة الآليات', 403)


def ignored(conn):
    raw = get_settings(conn).get(SETTING) or ''
    try:
        d = json.loads(raw) if raw else {}
    except ValueError:
        d = {}
    out = {}
    for k, _ in CHECKS:
        ids = d.get(k) if isinstance(d, dict) else None
        out[k] = {int(x) for x in (ids or []) if isinstance(x, int) or (isinstance(x, str) and x.isdigit())}
    return out


def _item_rows(conn, where):
    return all_rows(conn, "SELECT i.id, i.part_no, i.name, i.name_en, i.qty, i.unit, i.location, i.min_qty FROM items i "
                          "WHERE i.active=1 AND %s ORDER BY i.part_no" % where)


def _raw(conn):
    """كل بند ← أسطره (قبل التجاهل)"""
    out = {
        'unpriced': _item_rows(conn, 'i.qty>%g AND i.avg_cost<=%g' % (EPS, EPS)),
        'no_min': _item_rows(conn, 'i.min_qty<=0'),
        'no_loc': _item_rows(conn, "TRIM(i.location)=''"),
    }
    machines = all_rows(conn, "SELECT m.id, m.code, m.type, m.model, m.hour_meter, "
                              "EXISTS (SELECT 1 FROM pm_plans p WHERE p.machine_id=m.id AND p.active=1) AS has_plan "
                              "FROM machines m WHERE %s ORDER BY m.code" % MACHINE_WHERE)
    out['no_plan'] = [dict(m, has_plan=None) for m in machines if not m['has_plan']]
    mr = []
    for m in machines:
        no_model = not (m['model'] or '').strip()
        no_rate = not pm.usage_rate(conn, m['id'])
        if no_model or no_rate:
            mr.append(dict(m, has_plan=None, no_model=no_model, no_rate=no_rate))
    out['no_model_rate'] = mr
    for k in out:
        for r in out[k]:
            r.pop('has_plan', None)
    return out


def report(conn, show_ignored=False):
    ign = ignored(conn)
    raw = _raw(conn)
    sections, total = [], 0
    for k, kind in CHECKS:
        rows = raw[k]
        open_rows = [r for r in rows if r['id'] not in ign[k]]
        ign_rows = [r for r in rows if r['id'] in ign[k]]
        shown = (open_rows + [dict(r, ignored=True) for r in ign_rows]) if show_ignored else open_rows
        total += len(open_rows)
        sections.append({'key': k, 'kind': kind, 'count': len(open_rows), 'ignored_count': len(ign_rows),
                         'rows': shown[:MAX_ROWS], 'truncated': len(shown) > MAX_ROWS})
    return {'total': total, 'sections': sections}


def open_count(conn):
    """عدد الثغرات غير المتجاهلة (لبطاقة «مهام اليوم»)"""
    ign = ignored(conn)
    return sum(sum(1 for r in rows if r['id'] not in ign[k]) for k, rows in _raw(conn).items())


def set_ignored(conn, user, data):
    need_allowed(user)
    check = text(data.get('check'), 40)
    if check not in KIND:
        raise AppError('البند غير معروف')
    rid = int_or_none(data.get('id'))
    if not rid:
        raise AppError('السطر غير محدد')
    on = str(data.get('ignored', '1')) not in ('0', 'false', 'False', '')
    table = 'items' if KIND[check] == 'item' else 'machines'
    rec = one(conn, 'SELECT * FROM %s WHERE id=?' % table, (rid,))
    if not rec:
        raise AppError('السجل غير موجود', 404)
    ign = ignored(conn)
    if on:
        ign[check].add(rid)
    else:
        ign[check].discard(rid)
    # نُبقي فقط ما زال ثغرة فعلاً: ما صُحّح يخرج من قائمة التجاهل، فإن عاد ثغرة لاحقاً يظهر من جديد
    live = {k: {r['id'] for r in rows} for k, rows in _raw(conn).items()}
    clean = {k: sorted(ids & live[k]) for k, ids in ign.items() if ids & live[k]}
    set_setting(conn, SETTING, json.dumps(clean, separators=(',', ':')))
    label = rec['part_no'] if table == 'items' else rec['code']
    audit(conn, user, 'update', 'readiness', rid, '%s %s — %s' % ('تجاهل' if on else 'إلغاء تجاهل', check, label))
    return {'ok': True, 'check': check, 'id': rid, 'ignored': on}
