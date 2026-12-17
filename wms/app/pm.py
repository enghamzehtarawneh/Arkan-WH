"""الصيانة الوقائية: برامج الصيانة لكل آلية، العدادات، الاستحقاق، توفر المواد، التنفيذ، وعينات الزيت S.O.S"""
import datetime
import json
import math

from .core import (AppError, EPS, audit, create_voucher, doc_no, int_or_none, list_attachments, need, now_ts, num, r6,
                   req_text, text, today, valid_date)
from .db import all_rows, one, scalar

INTERVALS = (250, 500, 1000, 2000, 5000, 10000)
COMPARTMENTS = {'engine': 'المحرك', 'transmission': 'ناقل الحركة', 'hydraulic': 'الهيدروليك', 'diff_front': 'الدفرنس الأمامي',
                'diff_rear': 'الدفرنس الخلفي', 'final_drive': 'الدفرنس النهائي (Final Drive)', 'torque_conv': 'محوّل العزم',
                'coolant': 'سائل التبريد', 'other': 'أخرى'}
SOS_STATUS = {'pending': 'بانتظار النتيجة', 'normal': 'طبيعي', 'monitor': 'تحت المراقبة', 'action': 'يتطلب إجراء'}
SOS_LATE_DAYS = 14
# عناصر تقرير S.O.S الشائعة (ppm إلا ما ذُكر) وحدّ الارتفاع الذي يُعتبر لافتاً مقارنة بالعينة السابقة
ELEMENTS = [('fe', 'Fe حديد', 10), ('cu', 'Cu نحاس', 10), ('cr', 'Cr كروم', 3), ('al', 'Al ألمنيوم', 3), ('pb', 'Pb رصاص', 5),
            ('sn', 'Sn قصدير', 3), ('si', 'Si سيليكون (غبار)', 5), ('na', 'Na صوديوم', 10), ('k', 'K بوتاسيوم', 10),
            ('mo', 'Mo موليبدنوم', 20), ('pq', 'PQ', 10), ('soot', 'Soot سخام %', 0.5), ('oxi', 'Oxi أكسدة', 5),
            ('nit', 'Nit نترجة', 5), ('sul', 'Sul كبرتة', 5), ('visc', 'Visc لزوجة cSt', 2), ('water', 'Water ماء %', 0.05),
            ('fuel', 'Fuel وقود %', 0.5), ('glycol', 'Glycol', 0.01),
            # بقية عناصر تقرير S.O.S (22 عنصراً) — القيم في عمود vals (JSON) فلا تغيير في الجدول.
            # الإضافات (Ca، P، Zn، Mg، Ba، B) حدودها واسعة: تتغير مع نوع الزيت لا مع التآكل
            ('ni', 'Ni نيكل', 3), ('ag', 'Ag فضة', 2), ('ti', 'Ti تيتانيوم', 3), ('v', 'V فاناديوم', 3), ('mn', 'Mn منغنيز', 3),
            ('cd', 'Cd كادميوم', 2), ('ca', 'Ca كالسيوم', 500), ('p', 'P فوسفور', 300), ('zn', 'Zn زنك', 300),
            ('mg', 'Mg مغنيسيوم', 300), ('ba', 'Ba باريوم', 20), ('b', 'B بورون', 30)]
EL_KEYS = [e[0] for e in ELEMENTS]


def _machine(conn, mid):
    m = one(conn, 'SELECT id, code, type, model, plate_no, hour_meter, meter_unit, active FROM machines WHERE id=?', (mid,))
    if not m:
        raise AppError('الآلية غير موجودة', 404)
    return m


# ================================================================ برامج الصيانة
def get_plans(conn, mid):
    m = _machine(conn, mid)
    plans = all_rows(conn, 'SELECT * FROM pm_plans WHERE machine_id=? ORDER BY interval', (mid,))
    for p in plans:
        p['items'] = all_rows(conn, 'SELECT pi.id, pi.item_id, pi.qty, pi.notes, i.part_no, i.name, i.name_en, i.unit, i.qty AS stock_qty, i.avg_cost '
                                    'FROM pm_plan_items pi JOIN items i ON i.id=pi.item_id WHERE pi.plan_id=? ORDER BY pi.id', (p['id'],))
    m['plans'] = plans
    return m


def save_plans(conn, user, mid, plans):
    need(user, 'maint_settings')
    m = _machine(conn, mid)
    if not isinstance(plans, list):
        raise AppError('بيانات برامج الصيانة غير صحيحة')
    seen = set()
    clean = []
    for p in plans:
        iv = int(num((p or {}).get('interval'), 'فترة الصيانة', min_value=1))
        if iv in seen:
            raise AppError('فترة الصيانة %d مكررة' % iv)
        seen.add(iv)
        items = []
        for k, ln in enumerate(p.get('items') or [], 1):
            iid = int_or_none(ln.get('item_id'))
            if not iid or not one(conn, 'SELECT id FROM items WHERE id=?', (iid,)):
                raise AppError('صيانة %d ساعة، السطر %d: اختر الصنف' % (iv, k))
            q = num(ln.get('qty'), 'الكمية', min_value=0)
            if q <= EPS:
                raise AppError('صيانة %d ساعة، السطر %d: الكمية يجب أن تكون أكبر من صفر' % (iv, k))
            items.append((iid, q, text(ln.get('notes'), 150)))
        months = int(num((p or {}).get('months') or 0, 'المدة بالأشهر', min_value=0))
        if months > 60:
            raise AppError('صيانة %d ساعة: المدة بالأشهر يجب ألا تزيد على 60' % iv)
        clean.append((iv, 1 if p.get('active', True) not in (0, '0', False) else 0, text(p.get('label'), 60), items, months))
    old = [r['id'] for r in all_rows(conn, 'SELECT id FROM pm_plans WHERE machine_id=?', (mid,))]
    for pid in old:
        conn.execute('DELETE FROM pm_plan_items WHERE plan_id=?', (pid,))
    conn.execute('DELETE FROM pm_plans WHERE machine_id=?', (mid,))
    for iv, active, label, items, months in clean:
        pid = conn.execute('INSERT INTO pm_plans(machine_id, interval, label, active, months) VALUES (?,?,?,?,?)', (mid, iv, label, active, months)).lastrowid
        for iid, q, n in items:
            conn.execute('INSERT INTO pm_plan_items(plan_id, item_id, qty, notes) VALUES (?,?,?,?)', (pid, iid, q, n))
    audit(conn, user, 'update', 'pm_plan', mid, 'برامج صيانة %s: %s' % (m['code'], '، '.join(str(c[0]) for c in clean)))
    return get_plans(conn, mid)


def copy_plans(conn, user, src_id, targets):
    need(user, 'maint_settings')
    src = get_plans(conn, src_id)
    if not src['plans']:
        raise AppError('لا توجد برامج صيانة في الآلية المصدر')
    payload = [{'interval': p['interval'], 'active': p['active'], 'label': p['label'], 'months': p.get('months') or 0,
                'items': [{'item_id': i['item_id'], 'qty': i['qty'], 'notes': i['notes']} for i in p['items']]} for p in src['plans']]
    done = []
    for t in targets or []:
        t = int_or_none(t)
        if t and t != src_id:
            save_plans(conn, user, t, payload)
            done.append(t)
    return {'copied': len(done)}


# ================================================================ العدادات
def add_reading(conn, user, mid, reading, date=None, source='manual', notes=''):
    m = _machine(conn, mid)
    reading = num(reading, 'قراءة العداد', min_value=0)
    date = valid_date(date or today(), 'تاريخ القراءة')
    if reading + 1e-9 < (m['hour_meter'] or 0) and source == 'manual':
        raise AppError('%s: القراءة %s أقل من القراءة الحالية %s' % (m['code'], _f(reading), _f(m['hour_meter'])))
    conn.execute('INSERT INTO meter_readings(machine_id, reading, date, source, user_id, created_at, notes) VALUES (?,?,?,?,?,?,?)',
                 (mid, reading, date, source, user['id'] if user else None, now_ts(), text(notes, 200)))
    conn.execute('UPDATE machines SET hour_meter=? WHERE id=? AND hour_meter < ?', (reading, mid, reading))
    return reading


def _f(x):
    return ('%.1f' % x).rstrip('0').rstrip('.')


def save_readings(conn, user, rows):
    need(user, 'machines_manage', 'wo_manage', 'issue_create')
    ok, same, errors = 0, 0, []
    for r in rows or []:
        mid = int_or_none(r.get('machine_id'))
        if not mid or r.get('reading') in (None, ''):
            continue
        try:
            try:
                rv, rd = float(r.get('reading')), valid_date(r.get('date') or today(), 'تاريخ القراءة')
            except (TypeError, ValueError):
                rv, rd = None, None
            if rv is not None and one(conn, 'SELECT id FROM meter_readings WHERE machine_id=? AND date=? AND ABS(reading-?)<1e-6', (mid, rd, rv)):
                same += 1          # نفس القراءة لنفس الآلية واليوم مسجلة مسبقاً: لا تُكرر
                continue
            add_reading(conn, user, mid, r.get('reading'), r.get('date'), 'manual', r.get('notes'))
            ok += 1
        except AppError as e:
            errors.append(e.message)
    if ok:
        audit(conn, user, 'update', 'meters', None, 'تحديث %d عداد' % ok)
    return {'saved': ok, 'same': same, 'errors': errors}


def usage_rate(conn, mid, cur=None):
    """معدل التشغيل (ساعة/يوم) من قراءات آخر 60 يوماً"""
    since = (datetime.date.fromisoformat(today()) - datetime.timedelta(days=60)).isoformat()
    rows = all_rows(conn, 'SELECT date, MAX(reading) AS r FROM meter_readings WHERE machine_id=? AND date>=? GROUP BY date ORDER BY date', (mid, since))
    if len(rows) < 2:
        return None
    days = (datetime.date.fromisoformat(rows[-1]['date']) - datetime.date.fromisoformat(rows[0]['date'])).days
    if days < 1 or rows[-1]['r'] <= rows[0]['r']:
        return None
    return (rows[-1]['r'] - rows[0]['r']) / days


# ================================================================ الاستحقاق
def kit_intervals(intervals, level):
    return [i for i in intervals if i <= level and level % i == 0]


def kit(conn, mid, level):
    plans = {p['interval']: p for p in get_plans(conn, mid)['plans'] if p['active']}
    agg = {}
    for iv in kit_intervals(sorted(plans), level):
        for it in plans[iv]['items']:
            a = agg.setdefault(it['item_id'], dict(it, qty=0, intervals=[]))
            a['qty'] = r6(a['qty'] + it['qty'])
            a['intervals'].append(iv)
    return list(agg.values())


def machine_due(conn, m):
    plans = all_rows(conn, 'SELECT interval, months FROM pm_plans WHERE machine_id=? AND active=1 ORDER BY interval', (m['id'],))
    ivs = [p['interval'] for p in plans]
    if not ivs:
        return None
    cur = m['hour_meter'] or 0
    services = all_rows(conn, "SELECT hour_meter, intervals, date, level, no FROM pm_services WHERE machine_id=? AND status='active' ORDER BY hour_meter DESC", (m['id'],))
    nxt = {}
    for iv in ivs:
        last = next((s['hour_meter'] for s in services if str(iv) in (s['intervals'] or '').split(',')), None)
        nxt[iv] = last + iv if last is not None else max(iv, math.ceil(cur / iv) * iv)
    due_at = min(nxt.values())
    level = max(iv for iv in ivs if nxt[iv] <= due_at + 1e-6)
    remaining = due_at - cur
    rate = usage_rate(conn, m['id'])
    est = (datetime.date.fromisoformat(today()) + datetime.timedelta(days=max(0, remaining) / rate)).isoformat() if rate else ''
    small = ivs[0]
    state = 'overdue' if remaining < 0 else 'due' if remaining <= min(50, small * 0.2) else 'soon' if remaining <= min(150, small * 0.6) else 'ok'
    # «أو كل X أشهر، أيهما أسبق»: الآلية المتوقفة أو قليلة التشغيل تستحق صيانتها بمرور المدة
    due_date, days_left = '', None
    tday = datetime.date.fromisoformat(today())
    for p in plans:
        if not p.get('months'):
            continue
        ld = next((s['date'] for s in services if str(p['interval']) in (s['intervals'] or '').split(',')), None)
        if not ld:
            continue
        y, mo = divmod(int(ld[5:7]) - 1 + p['months'], 12)
        dd = datetime.date(int(ld[:4]) + y, mo + 1, 1)
        dd = dd.replace(day=min(int(ld[8:10]), (dd.replace(month=dd.month % 12 + 1, year=dd.year + (dd.month == 12)) - datetime.timedelta(days=1)).day))
        if not due_date or dd.isoformat() < due_date:
            due_date = dd.isoformat()
    if due_date:
        days_left = (datetime.date.fromisoformat(due_date) - tday).days
        dstate = 'overdue' if days_left < 0 else 'due' if days_left <= 7 else 'soon' if days_left <= 30 else 'ok'
        order = {'overdue': 0, 'due': 1, 'soon': 2, 'ok': 3}
        if order[dstate] < order[state]:
            state = dstate
    last = services[0] if services else None
    return {'machine_id': m['id'], 'code': m['code'], 'type': m['type'], 'model': m['model'], 'hour_meter': cur, 'intervals': ivs,
            'next_level': level, 'due_at': due_at, 'left_hours': r6(remaining), 'rate': r6(rate) if rate else None, 'est_date': est,
            'state': state, 'due_date': due_date, 'days_left': days_left, 'last_no': last['no'] if last else '', 'last_date': last['date'] if last else '',
            'last_level': last['level'] if last else None, 'last_hm': last['hour_meter'] if last else None,
            'meter_date': scalar(conn, 'SELECT MAX(date) FROM meter_readings WHERE machine_id=?', (m['id'],)) or ''}


def due_board(conn, q=None):
    rows = []
    for m in all_rows(conn, 'SELECT id, code, type, model, plate_no, hour_meter FROM machines WHERE active=1 ORDER BY code'):
        d = machine_due(conn, m)
        if d:
            rows.append(d)
    order = {'overdue': 0, 'due': 1, 'soon': 2, 'ok': 3}
    rows.sort(key=lambda r: (order[r['state']], r['left_hours']))
    return rows


def forecast(conn, days=14):
    """مواد الصيانات المستحقة خلال الأيام القادمة مقابل الرصيد"""
    days = max(1, min(int(num(days or 14, 'الأيام', min_value=1)), 180))
    from . import oils
    need_by, plan, fneed = {}, [], {}
    for d in due_board(conn):
        ahead = (d['rate'] or 0) * days
        if d['left_hours'] > max(ahead, 100 if not d['rate'] else 0):
            continue
        k = kit(conn, d['machine_id'], d['next_level'])
        for fl in oils.pm_fluids(conn, d['machine_id'], d['next_level']):
            a = fneed.setdefault(fl['fluid_id'], {'fluid_id': fl['fluid_id'], 'fluid': fl['fluid'], 'liters': 0, 'stock_liters': fl['stock_liters'], 'machines': []})
            a['liters'] = r6(a['liters'] + fl['liters'])
            a['machines'].append('%s (%d)' % (d['code'], d['next_level']))
        plan.append({'code': d['code'], 'level': d['next_level'], 'due_at': d['due_at'], 'left_hours': d['left_hours'], 'est_date': d['est_date']})
        for it in k:
            a = need_by.setdefault(it['item_id'], {'item_id': it['item_id'], 'part_no': it['part_no'], 'name': it['name'], 'name_en': it['name_en'],
                                                    'unit': it['unit'], 'need': 0, 'stock_qty': it['stock_qty'], 'machines': []})
            a['need'] = r6(a['need'] + it['qty'])
            a['machines'].append('%s (%d)' % (d['code'], d['next_level']))
    items = sorted(need_by.values(), key=lambda x: x['part_no'])
    for a in items:
        a['short'] = r6(max(0, a['need'] - (a['stock_qty'] or 0)))
        a['machines'] = '، '.join(a['machines'])
    fluids = sorted(fneed.values(), key=lambda x: x['fluid'])
    for a in fluids:
        a['short'] = r6(max(0, a['liters'] - (a['stock_liters'] or 0))) if a['stock_liters'] is not None else None
        a['machines'] = '، '.join(a['machines'])
    return {'days': days, 'services': plan, 'items': items, 'fluids': fluids,
            'shortages': sum(1 for a in items if a['short'] > EPS), 'fluid_shortages': sum(1 for a in fluids if (a['short'] or 0) > EPS)}


# ================================================================ التنفيذ
def create_service(conn, user, data):
    mid = int_or_none(data.get('machine_id'))
    m = _machine(conn, mid)
    level = int(num(data.get('level'), 'مستوى الصيانة', min_value=1))
    ivs = [p['interval'] for p in all_rows(conn, 'SELECT interval FROM pm_plans WHERE machine_id=? AND active=1', (mid,))]
    if level not in ivs:
        raise AppError('الآلية %s ليس لها برنامج صيانة %d ساعة — أضفه من «إعداد الصيانات»' % (m['code'], level))
    hm = num(data.get('hour_meter'), 'قراءة العداد عند الصيانة', min_value=0)
    date = valid_date(data.get('date') or today(), 'تاريخ الصيانة')
    record_only = str(data.get('record_only')) in ('1', 'true', 'True')
    voucher = None
    if record_only:
        need(user, 'machines_manage', 'wo_manage')
    else:
        need(user, 'issue_create')
        lines = [ln for ln in (data.get('lines') or []) if float(ln.get('qty') or 0) > 0]
        if not lines:
            raise AppError('لا توجد مواد للصرف — أو اختر «تسجيل فقط بدون صرف»')
        voucher = create_voucher(conn, user, {'type': 'OUT', 'date': date, 'time': data.get('time'), 'machine_id': mid,
                                               'employee_id': data.get('employee_id'), 'receiver_name': data.get('receiver_name'),
                                               'hour_meter': hm, 'reason': 'صيانة وقائية %d ساعة' % level, 'notes': text(data.get('notes'), 500),
                                               'override_reserved': data.get('override_reserved'),
                                               'lines': [{'item_id': ln.get('item_id'), 'qty': ln.get('qty'), 'notes': text(ln.get('notes'), 150)} for ln in lines]})
    no = doc_no(conn, 'PM', date)
    done = kit_intervals(sorted(ivs), level)
    sid = conn.execute('INSERT INTO pm_services(no, machine_id, date, hour_meter, level, intervals, voucher_id, technician, notes, status, created_by, created_at) '
                       "VALUES (?,?,?,?,?,?,?,?,?,'active',?,?)",
                       (no, mid, date, hm, level, ','.join(str(i) for i in done), voucher['id'] if voucher else None,
                        text(data.get('technician') or data.get('receiver_name'), 100), text(data.get('notes'), 500), user['id'], now_ts())).lastrowid
    if hm > (m['hour_meter'] or 0):
        add_reading(conn, user, mid, hm, date, 'pm')
    if data.get('fluids'):           # زيوت الصيانة باللتر ← غيار دوري على الآلية من نقطة التزويد
        from . import oils
        oils.record_pm_fluids(conn, user, sid, mid, hm, date, data.get('point_id'), data.get('fluids'))
    audit(conn, user, 'create', 'pm_service', sid, '%s — %s صيانة %d ساعة عند %s' % (no, m['code'], level, _f(hm)))
    return {'id': sid, 'no': no, 'voucher_id': voucher['id'] if voucher else None, 'voucher_no': voucher['no'] if voucher else ''}


def cancel_service(conn, user, sid, reason):
    need(user, 'machines_manage', 'wo_manage')
    s = one(conn, "SELECT * FROM pm_services WHERE id=? AND status='active'", (sid,))
    if not s:
        raise AppError('الصيانة غير موجودة أو ملغاة', 404)
    if s['voucher_id'] and scalar(conn, "SELECT status FROM vouchers WHERE id=?", (s['voucher_id'],)) == 'posted':
        raise AppError('ألغِ سند الإخراج المرتبط بالصيانة أولاً، ثم ألغِ الصيانة')
    conn.execute("UPDATE pm_services SET status='cancelled', notes=notes || ? WHERE id=?", (' — أُلغيت: ' + req_text(reason, 'سبب الإلغاء', 300), sid))
    audit(conn, user, 'cancel', 'pm_service', sid, s['no'])
    return {'id': sid}


def list_services(conn, q):
    where, params = ['1=1'], []
    if int_or_none(q.get('machine_id')):
        where.append('s.machine_id=?')
        params.append(int_or_none(q.get('machine_id')))
    return all_rows(conn, 'SELECT s.*, m.code, m.type, v.no AS voucher_no, v.total AS cost, u.full_name AS created_by_name, '
                          "(SELECT COUNT(*) FROM oil_samples o WHERE o.service_id=s.id) AS samples FROM pm_services s JOIN machines m ON m.id=s.machine_id "
                          'LEFT JOIN vouchers v ON v.id=s.voucher_id LEFT JOIN users u ON u.id=s.created_by WHERE ' + ' AND '.join(where) +
                          ' ORDER BY s.date DESC, s.id DESC LIMIT 1000', params)


# ================================================================ عينات الزيت S.O.S
def model_compartments(conn, model):
    """حجرات الموديل من «إعداد الزيوت والحجرات» (جدول model_compartments)"""
    try:
        return [r['compartment'] for r in all_rows(conn, 'SELECT compartment FROM model_compartments WHERE model=? ORDER BY sort, id',
                                                      ((model or '').upper(),))]
    except Exception:           # الجدول يُنشأ مع قسم الزيوت
        return []


def machine_compartments(conn, mid):
    """حجرات الآلية: حجرات موديلها ثم حجراتها الإضافية (machine_compartments)"""
    m = one(conn, 'SELECT model FROM machines WHERE id=?', (mid,))
    names = model_compartments(conn, m['model']) if m else []
    try:
        names += [r['compartment'] for r in all_rows(conn, 'SELECT compartment FROM machine_compartments WHERE machine_id=? ORDER BY sort, id', (mid,))
                  if r['compartment'] not in names]
    except Exception:
        pass
    return names


def compartment_label(comp):
    """العينات القديمة بمفاتيح ثابتة (engine…)، والجديدة باسم حجرة الموديل كما هو"""
    return COMPARTMENTS.get(comp, comp)


def _sample_payload(conn, data):
    mid = int_or_none(data.get('machine_id'))
    m = _machine(conn, mid)
    comp = text(data.get('compartment'), 60)
    if comp not in COMPARTMENTS and comp not in machine_compartments(conn, m['id']):
        raise AppError('اختر الحجرة (المحرك، ناقل الحركة، الهيدروليك…)')
    st = text(data.get('status')) or 'normal'
    if st not in SOS_STATUS:
        raise AppError('حالة العينة غير صحيحة')
    vals = {}
    for k in EL_KEYS:
        v = (data.get('values') or {}).get(k)
        if v not in (None, ''):
            vals[k] = num(v, k, min_value=0)
    sid = int_or_none(data.get('service_id'))
    if sid and not one(conn, 'SELECT id FROM pm_services WHERE id=? AND machine_id=?', (sid, mid)):
        raise AppError('الصيانة المرتبطة لا تخص هذه الآلية')
    rdate = valid_date(data.get('result_date'), 'تاريخ وصول النتيجة', allow_empty=True)
    if st != 'pending' and not rdate:
        rdate = today()
    if st == 'pending':
        rdate = ''
    sdate = valid_date(data.get('date') or today(), 'تاريخ العينة')
    if rdate and rdate < sdate:
        raise AppError('تاريخ وصول النتيجة قبل تاريخ أخذ العينة')
    return {'machine_id': mid, 'service_id': sid, 'date': sdate, 'result_date': rdate,
            'hour_meter': num(data.get('hour_meter'), 'العداد', allow_none=True, min_value=0),
            'oil_hours': num(data.get('oil_hours'), 'ساعات الزيت', allow_none=True, min_value=0), 'compartment': comp,
            'lab_no': text(data.get('lab_no'), 60), 'status': st, 'vals': json.dumps(vals), 'notes': text(data.get('notes'), 1000),
            'oil_changed': 1 if str(data.get('oil_changed')) in ('1', 'true', 'True') else 0}


def sample_by_lab_no(conn, lab_no):
    lab_no = text(lab_no, 60)
    return one(conn, "SELECT id, machine_id, compartment, date FROM oil_samples WHERE lab_no<>'' AND UPPER(lab_no)=UPPER(?)", (lab_no,)) if lab_no else None


def save_sample(conn, user, data, sample_id=None):
    need(user, 'wo_manage', 'machines_manage')
    p = _sample_payload(conn, data)
    dup = sample_by_lab_no(conn, p['lab_no'])
    if dup and dup['id'] != sample_id:         # منع التكرار برقم العينة في المختبر
        raise AppError('رقم العينة %s مسجّل مسبقاً (عينة #%d بتاريخ %s)' % (p['lab_no'], dup['id'], dup['date']), 409, 'dup_sample')
    if sample_id:
        if not one(conn, 'SELECT id FROM oil_samples WHERE id=?', (sample_id,)):
            raise AppError('العينة غير موجودة', 404)
        conn.execute('UPDATE oil_samples SET machine_id=?, service_id=?, date=?, hour_meter=?, oil_hours=?, compartment=?, lab_no=?, status=?, vals=?, '
                     'notes=?, oil_changed=?, result_date=? WHERE id=?', (p['machine_id'], p['service_id'], p['date'], p['hour_meter'], p['oil_hours'], p['compartment'],
                                                          p['lab_no'], p['status'], p['vals'], p['notes'], p['oil_changed'], p['result_date'], sample_id))
        audit(conn, user, 'update', 'sos', sample_id, p['lab_no'])
        return {'id': sample_id}
    cur = conn.execute('INSERT INTO oil_samples(machine_id, service_id, date, hour_meter, oil_hours, compartment, lab_no, status, vals, notes, oil_changed, '
                       'created_by, created_at, result_date) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (p['machine_id'], p['service_id'], p['date'], p['hour_meter'], p['oil_hours'], p['compartment'], p['lab_no'], p['status'],
                        p['vals'], p['notes'], p['oil_changed'], user['id'], now_ts(), p['result_date']))
    audit(conn, user, 'create', 'sos', cur.lastrowid, '%s — %s' % (p['lab_no'], compartment_label(p['compartment'])))
    return {'id': cur.lastrowid}


def delete_sample(conn, user, sample_id):
    need(user, 'wo_manage', 'machines_manage')
    s = one(conn, 'SELECT * FROM oil_samples WHERE id=?', (sample_id,))
    if not s:
        raise AppError('العينة غير موجودة', 404)
    conn.execute('DELETE FROM oil_samples WHERE id=?', (sample_id,))
    audit(conn, user, 'delete', 'sos', sample_id, s['lab_no'])
    return {'id': sample_id}


def sos_late_days(conn):
    try:
        return max(1, int(float(scalar(conn, "SELECT value FROM settings WHERE key='ntfy_sos_days'") or SOS_LATE_DAYS)))
    except (TypeError, ValueError):
        return SOS_LATE_DAYS


def list_samples(conn, q):
    late_days = sos_late_days(conn)
    where, params = ['1=1'], []
    if int_or_none(q.get('machine_id')):
        where.append('o.machine_id=?')
        params.append(int_or_none(q.get('machine_id')))
    if text(q.get('compartment'), 60):
        where.append('o.compartment=?')
        params.append(text(q.get('compartment'), 60))
    if text(q.get('status')) in SOS_STATUS:
        where.append('o.status=?')
        params.append(text(q.get('status')))
    rows = all_rows(conn, 'SELECT o.*, m.code, m.type, m.model, s.no AS service_no, s.level, '
                          "(SELECT COUNT(*) FROM attachments a WHERE a.entity='sos' AND a.entity_id=o.id) AS files "
                          'FROM oil_samples o JOIN machines m ON m.id=o.machine_id LEFT JOIN pm_services s ON s.id=o.service_id WHERE ' +
                          ' AND '.join(where) + ' ORDER BY o.date, o.id', params)
    prev = {}
    for r in rows:
        r['values'] = json.loads(r.pop('vals') or '{}')
        key = (r['machine_id'], r['compartment'])
        p = prev.get(key)
        rising = []
        if p:
            for k, label, thr in ELEMENTS:
                a, b = p['values'].get(k), r['values'].get(k)
                if a is not None and b is not None and b - a >= thr and (a <= 0 or b >= a * 1.5):
                    rising.append({'key': k, 'label': label, 'from': a, 'to': b})
        r['rising'] = rising
        r['compartment_label'] = compartment_label(r['compartment'])
        r['waiting_days'] = (datetime.date.fromisoformat(today()) - datetime.date.fromisoformat(r['date'])).days if r['status'] == 'pending' else None
        r['late'] = bool(r['waiting_days'] is not None and r['waiting_days'] >= late_days)
        r['late_days'] = late_days
        if r['values']:          # العينة بانتظار النتيجة لا تدخل في المقارنة
            prev[key] = r
    rows.reverse()
    return rows


def get_sample(conn, sample_id):
    rows = [r for r in list_samples(conn, {}) if r['id'] == sample_id]
    if not rows:
        raise AppError('العينة غير موجودة', 404)
    r = rows[0]
    r['attachments'] = list_attachments(conn, 'sos', sample_id)
    return r


def pending_samples(conn):
    return [r for r in list_samples(conn, {'status': 'pending'})]


def meta(conn=None):
    r = {'intervals': list(INTERVALS), 'compartments': COMPARTMENTS, 'status': SOS_STATUS, 'late_days': SOS_LATE_DAYS,
         'elements': [{'key': k, 'label': l, 'thr': t} for k, l, t in ELEMENTS]}
    # حجرات الموديل المستخدمة في العينات (من تقارير S.O.S) — لفلتر الحجرة ومقارنة العينات
    r['used_compartments'] = [x['compartment'] for x in all_rows(conn, 'SELECT DISTINCT compartment FROM oil_samples ORDER BY 1')
                              if x['compartment'] not in COMPARTMENTS] if conn is not None else []
    return r


# ================================================================ بيانات تجريبية
def seed_demo(conn, admin, kits):
    """kits: {model: (base250, extra500, extra1000)} بأرقام القطع"""
    items = {r['part_no']: r['id'] for r in all_rows(conn, 'SELECT id, part_no FROM items')}
    for m in all_rows(conn, 'SELECT id, code, model, hour_meter FROM machines WHERE active=1'):
        k = kits.get(m['model'])
        if not k:
            continue
        for iv, parts in zip((250, 500, 1000), k):
            pid = conn.execute('INSERT INTO pm_plans(machine_id, interval, label, active) VALUES (?,?,?,1)', (m['id'], iv, '')).lastrowid
            for pn, q in parts:
                if pn in items:
                    conn.execute('INSERT INTO pm_plan_items(plan_id, item_id, qty, notes) VALUES (?,?,?,?)', (pid, items[pn], q, ''))
        hm = m['hour_meter'] or 0
        d0 = datetime.date.fromisoformat(today())
        for k_ in range(4, -1, -1):
            conn.execute("INSERT INTO meter_readings(machine_id, reading, date, source, user_id, created_at, notes) VALUES (?,?,?,'manual',?,?,'')",
                         (m['id'], max(0, hm - k_ * 7 * 13), (d0 - datetime.timedelta(days=k_ * 7)).isoformat(), admin['id'], now_ts()))
        last = math.floor(hm / 250) * 250 - (250 if m['code'] in ('777D-02', 'D9R-01') else 0)
        lvl = 1000 if last % 1000 == 0 else 500 if last % 500 == 0 else 250
        no = doc_no(conn, 'PM', today())
        conn.execute("INSERT INTO pm_services(no, machine_id, date, hour_meter, level, intervals, voucher_id, technician, notes, status, created_by, created_at) "
                     "VALUES (?,?,?,?,?,?,NULL,'',?,'active',?,?)",
                     (no, m['id'], (d0 - datetime.timedelta(days=10)).isoformat(), last, lvl, ','.join(str(i) for i in kit_intervals([250, 500, 1000], lvl)),
                      'صيانة سابقة (بيانات تجريبية)', admin['id'], now_ts()))
    m = one(conn, "SELECT id, hour_meter FROM machines WHERE code='777D-01'")
    if m:
        base = {'fe': 18, 'cu': 3, 'cr': 1, 'al': 2, 'pb': 1, 'si': 6, 'na': 4, 'k': 2, 'soot': 0.4, 'oxi': 12, 'nit': 9, 'visc': 14.8, 'water': 0, 'fuel': 0.2}
        d0 = datetime.date.fromisoformat(today())
        for i, (dfe, dsi, st) in enumerate([(0, 0, 'normal'), (2, 1, 'normal'), (3, 2, 'normal'), (6, 4, 'normal'), (15, 14, 'monitor')]):
            v = dict(base, fe=base['fe'] + dfe, si=base['si'] + dsi, soot=round(base['soot'] + i * 0.1, 2))
            conn.execute("INSERT INTO oil_samples(machine_id, service_id, date, hour_meter, oil_hours, compartment, lab_no, status, vals, notes, oil_changed, created_by, created_at) "
                         "VALUES (?,NULL,?,?,250,'engine',?,?,?,?,1,?,?)",
                         (m['id'], (d0 - datetime.timedelta(days=(4 - i) * 19)).isoformat(), max(0, (m['hour_meter'] or 0) - (4 - i) * 250),
                          'SOS-%05d' % (31200 + i * 37), st, json.dumps(v), 'ارتفاع السيليكون: افحص فلتر الهواء ومجرى السحب' if st == 'monitor' else '',
                          admin['id'], now_ts()))
        conn.execute("UPDATE oil_samples SET result_date=date WHERE machine_id=?", (m['id'],))
        conn.execute("INSERT INTO oil_samples(machine_id, service_id, date, hour_meter, oil_hours, compartment, lab_no, status, vals, notes, oil_changed, created_by, created_at, result_date) "
                     "VALUES (?,NULL,?,?,250,'transmission','SOS-31420','pending','{}','',1,?,?,'')",
                     (m['id'], (d0 - datetime.timedelta(days=6)).isoformat(), m['hour_meter'], admin['id'], now_ts()))


# ================================================================ تقارير الصيانة واستهلاكاتها
def report(conn, q):
    f = valid_date(q.get('from'), 'من تاريخ', allow_empty=True) or (datetime.date.fromisoformat(today()) - datetime.timedelta(days=90)).isoformat()
    t = valid_date(q.get('to'), 'إلى تاريخ', allow_empty=True) or today()
    machines = {m['id']: m for m in all_rows(conn, 'SELECT id, code, type, model FROM machines')}
    rows = {}

    def row(mid):
        m = machines[mid]
        return rows.setdefault(mid, {'machine_id': mid, 'code': m['code'], 'type': m['type'], 'model': m['model'], 'services': 0, 'pm_cost': 0.0,
                                     'on_time': 0, 'late': 0, 'late_hours': 0.0, 'hours': None, 'oil_l': 0.0, 'oil_cost': 0.0, 'filters': 0.0})
    svcs = all_rows(conn, "SELECT s.*, v.total FROM pm_services s LEFT JOIN vouchers v ON v.id=s.voucher_id AND v.status='posted' "
                          "WHERE s.status='active' AND s.date BETWEEN ? AND ? ORDER BY s.machine_id, s.hour_meter", (f, t))
    for s in svcs:
        r = row(s['machine_id'])
        r['services'] += 1
        r['pm_cost'] += s['total'] or 0
        ivs = [int(x) for x in (s['intervals'] or '').split(',') if x]
        if not ivs:
            continue
        mi = min(ivs)
        prev = scalar(conn, "SELECT MAX(hour_meter) FROM pm_services WHERE machine_id=? AND status='active' AND hour_meter < ? "
                            "AND (','||intervals||',') LIKE ?", (s['machine_id'], s['hour_meter'], '%,' + str(mi) + ',%'))
        if prev is None:
            continue
        late = s['hour_meter'] - (prev + mi)
        if late > mi * 3:
            continue  # فجوة غير منطقية: عداد مستبدل أو صيانات غير مسجلة — لا تُحسب
        if late <= mi * 0.1:
            r['on_time'] += 1
        else:
            r['late'] += 1
            r['late_hours'] += late
    # ساعات التشغيل: مجموع الفروقات المتتالية المعقولة فقط — قفزة أكبر من 24 ساعة/يوم أو نزول العداد = عداد مستبدل أو خطأ إدخال فتُتجاهل
    prev = {}
    for mr in all_rows(conn, 'SELECT machine_id, date, reading FROM meter_readings WHERE date BETWEEN ? AND ? ORDER BY machine_id, date, reading', (f, t)):
        mid = mr['machine_id']
        if mid not in machines:
            continue
        p0 = prev.get(mid)
        prev[mid] = mr
        if not p0:
            continue
        days = max(1, (datetime.date.fromisoformat(mr['date']) - datetime.date.fromisoformat(p0['date'])).days)
        d = mr['reading'] - p0['reading']
        if 0 < d <= 24 * days:
            r = row(mid)
            r['hours'] = (r['hours'] or 0) + d
    cons = all_rows(conn, "SELECT v.machine_id, i.id AS item_id, i.part_no, i.name, i.name_en, i.unit, c.section, SUM(l.qty) AS qty, SUM(l.total) AS cost, "
                          "SUM(CASE WHEN v.id IN (SELECT voucher_id FROM pm_services WHERE voucher_id IS NOT NULL AND status='active') THEN l.qty ELSE 0 END) AS pm_qty "
                          "FROM voucher_lines l JOIN vouchers v ON v.id=l.voucher_id JOIN items i ON i.id=l.item_id LEFT JOIN categories c ON c.id=i.category_id "
                          "WHERE v.type='OUT' AND v.status='posted' AND v.date BETWEEN ? AND ? AND v.machine_id IS NOT NULL "
                          "AND (c.section IN ('oils','filters') OR v.id IN (SELECT voucher_id FROM pm_services WHERE voucher_id IS NOT NULL)) "
                          "GROUP BY v.machine_id, i.id ORDER BY i.part_no", (f, t))
    items = {}
    for c in cons:
        if c['machine_id'] not in machines:
            continue
        r = row(c['machine_id'])
        if c['section'] == 'oils':
            r['oil_l'] += c['qty']
            r['oil_cost'] += c['cost'] or 0
        elif c['section'] == 'filters':
            r['filters'] += c['qty']
        a = items.setdefault(c['item_id'], {'item_id': c['item_id'], 'part_no': c['part_no'], 'name': c['name'], 'name_en': c['name_en'], 'unit': c['unit'],
                                            'section': c['section'] or '', 'qty': 0.0, 'pm_qty': 0.0, 'cost': 0.0, 'machines': set()})
        a['qty'] += c['qty']
        a['pm_qty'] += c['pm_qty'] or 0
        a['cost'] += c['cost'] or 0
        a['machines'].add(machines[c['machine_id']]['code'])
    out = []
    for r in rows.values():
        r['pm_cost'] = r6(r['pm_cost'])
        r['oil_cost'] = r6(r['oil_cost'])
        r['cost_per_hour'] = r6(r['pm_cost'] / r['hours']) if r['hours'] else None
        r['oil_per_100h'] = round(r['oil_l'] * 100 / r['hours'], 2) if r['hours'] and r['oil_l'] else None
        done = r['on_time'] + r['late']
        r['on_time_pct'] = round(100 * r['on_time'] / done) if done else None
        r['avg_late'] = round(r['late_hours'] / r['late']) if r['late'] else None
        out.append(r)
    out.sort(key=lambda r: -r['pm_cost'])
    il = []
    for a in items.values():
        a['machines'] = '، '.join(sorted(a['machines']))
        a['cost'] = r6(a['cost'])
        il.append(a)
    il.sort(key=lambda a: -a['cost'])
    tot = {k: r6(sum((r[k] or 0) for r in out)) for k in ('services', 'pm_cost', 'oil_l', 'oil_cost', 'filters', 'on_time', 'late')}
    done = tot['on_time'] + tot['late']
    tot['on_time_pct'] = round(100 * tot['on_time'] / done) if done else None
    return {'from': f, 'to': t, 'machines': out, 'items': il, 'summary': tot}
