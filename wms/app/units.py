# -*- coding: utf-8 -*-
"""
سجل القطع ذات الأرقام التسلسلية: الإطارات والقطع المستعملة والإصلاحات.
كل قطعة سجل مستقل له أحداث: تسجيل، تركيب، فك، إرسال للإصلاح، عودة من الإصلاح، إتلاف.
- تركيب إطار/قطعة جديدة من المستودع ينشئ سند صرف تلقائياً ويُحمّل التكلفة على الآلية.
- تكلفة الإصلاح تُحمّل على الآلية التي تُركّب عليها القطعة بعد الإصلاح.
- عداد ساعات الآلية عند التركيب والفك يحسب عمر الإطار وعمر الإصلاح (جودة الإصلاح).
"""
from .core import (EPS, AppError, audit, create_invoice, create_voucher, find_item_by_code, int_or, int_or_none, need, next_no,
                   now_ts, num, r6, req_text, text, today, valid_date)
from .db import all_rows, norm, one, scalar

KINDS = {'tire': 'إطار', 'part': 'قطعة'}
UNIT_STATUS = {'in_stock': 'في المستودع', 'issued': 'مصروف — بانتظار التركيب', 'mounted': 'مركّبة على آلية', 'in_repair': 'في الإصلاح', 'scrapped': 'أُتلفت / خردة'}
CONDITIONS = {'new': 'جديدة', 'good': 'صالحة للاستخدام', 'repair': 'تحتاج إصلاح', 'scrap': 'تالفة / خردة'}
ORIGINS = {'new': 'جديدة من المستودع', 'used': 'مستعملة (مفكوكة من آلية)', 'other': 'أخرى'}
REPAIR_STATUS = {'open': 'في الإصلاح', 'returned': 'عادت مُصلّحة', 'failed': 'غير قابلة للإصلاح', 'cancelled': 'ملغى'}
EVENT_TYPES = {'register': 'تسجيل', 'mount': 'تركيب', 'dismount': 'فك', 'repair_send': 'إرسال للإصلاح',
               'repair_return': 'عودة من الإصلاح', 'scrap': 'إتلاف', 'edit': 'تعديل',
               'issue': 'صرف على آلية', 'reject': 'اعتراض: ليس لهذه الآلية', 'unissue': 'إرجاع قبل التركيب'}
TIRE_POSITIONS = ['أمامي يسار', 'أمامي يمين', 'خلفي يسار خارجي', 'خلفي يسار داخلي', 'خلفي يمين داخلي', 'خلفي يمين خارجي', 'احتياط']
DISMOUNT_REASONS_TIRE = ['تآكل طبيعي', 'قطع / جرح', 'انفجار', 'تلف جانبي', 'فصل نقل لآلية أخرى', 'صيانة', 'أخرى']


def _like(q):
    return '%' + norm(q) + '%'


def _machine(conn, mid, required=True):
    m = one(conn, 'SELECT * FROM machines WHERE id=?', (mid,)) if mid else None
    if required and not m:
        raise AppError('اختر الآلية')
    return m


def _event(conn, user, unit_id, etype, date, **kw):
    cols = ['unit_id', 'type', 'date', 'user_id', 'created_at'] + list(kw.keys())
    vals = [unit_id, etype, date, user['id'] if user else None, now_ts()] + list(kw.values())
    return conn.execute('INSERT INTO unit_events(%s) VALUES (%s)' % (','.join(cols), ','.join('?' * len(cols))), vals).lastrowid


def _bump_meter(conn, machine_id, hm):
    if machine_id and hm:
        conn.execute('UPDATE machines SET hour_meter=? WHERE id=? AND hour_meter < ?', (hm, machine_id, hm))


def _get(conn, unit_id):
    u = one(conn, 'SELECT * FROM units WHERE id=?', (unit_id,))
    if not u:
        raise AppError('السجل غير موجود', 404)
    return u


def register(conn, user, data, internal=False):
    """تسجيل إطار جديد أو قطعة مستعملة مفكوكة من آلية"""
    if not internal:
        need(user, 'units_manage')
    kind = text(data.get('kind')) or 'part'
    if kind not in KINDS:
        raise AppError('النوع غير صحيح')
    origin = text(data.get('origin')) or ('new' if kind == 'tire' else 'used')
    if origin not in ORIGINS:
        origin = 'other'
    item = None
    iid = int_or_none(data.get('item_id'))
    if iid:
        item = one(conn, 'SELECT * FROM items WHERE id=?', (iid,))
        if not item:
            raise AppError('الصنف غير موجود')
    elif text(data.get('part_no')):
        item = find_item_by_code(conn, data.get('part_no'))
    part_no = item['part_no'] if item else text(data.get('part_no'), 60).upper()
    desc = text(data.get('description'), 200) or (item['name'] if item else '')
    if not desc and not part_no:
        raise AppError('حدد الصنف أو اكتب وصف القطعة')
    serials = data.get('serials')
    if not isinstance(serials, list):
        serials = [text(data.get('serial_no'), 60)]
    serials = [text(s, 60).upper() for s in serials] or ['']
    if kind == 'tire' and any(not s for s in serials):
        raise AppError('اكتب الرقم التسلسلي (S/N) لكل إطار')
    seen, dismounted = set(), []
    for s in list(serials):
        if s:
            if s in seen:
                raise AppError('الرقم التسلسلي %s مكرر' % s)
            seen.add(s)
            dup = one(conn, "SELECT * FROM units WHERE kind=? AND norm(serial_no)=? AND status<>'scrapped'", (kind, norm(s)))
            if dup and dup['status'] == 'mounted' and origin == 'used':
                _dismount(conn, user, dup, {'date': data.get('date'), 'hour_meter': data.get('hour_meter'),
                                            'reason': data.get('reason'), 'condition': data.get('condition') or 'repair',
                                            'person': data.get('person'), 'wo_id': data.get('wo_id')})
                dismounted.append({'id': dup['id'], 'no': dup['no']})
                serials.remove(s)
            elif dup:
                raise AppError('الرقم التسلسلي %s مسجل مسبقاً (%s — %s)' % (s, dup['no'], UNIT_STATUS[dup['status']]))
    if not serials:
        audit(conn, user, 'dismount', 'unit', dismounted[0]['id'], 'فك وإرجاع للمستودع')
        return {'created': dismounted, 'id': dismounted[0]['id'], 'no': dismounted[0]['no']}
    condition = text(data.get('condition')) or {'new': 'new', 'used': 'repair'}.get(origin, 'good')
    if condition not in CONDITIONS:
        condition = 'good'
    machine_id = int_or_none(data.get('machine_id'))
    m = _machine(conn, machine_id, required=False) if machine_id else None
    date = valid_date(data.get('date') or today(), 'التاريخ')
    hm = num(data.get('hour_meter'), 'عداد الساعات', allow_none=True, min_value=0)
    if origin == 'new' and item:
        tagged = scalar(conn, "SELECT COUNT(*) FROM units WHERE item_id=? AND origin='new' AND never_mounted=1 AND status='in_stock'",
                        (item['id'],)) or 0
        if tagged + len(serials) > item['qty'] + EPS:
            raise AppError('رصيد الصنف %s في المستودع %s فقط، والمسجل له أرقام تسلسلية %d. أدخل الكمية بسند إدخال أولاً.'
                           % (item['part_no'], ('%g' % item['qty']), tagged))
    # المستعملة بلا تكلفة: تُسجَّل لمعرفة الموجود فقط وتُستعمل عند الحاجة مجاناً.
    # تكلفة المُصلَّحة = فاتورة إصلاحها فقط (pending_charge) وتُحمَّل على الآلية عند التركيب.
    if origin == 'new':
        cost = num(data.get('cost'), 'التكلفة', allow_none=True, min_value=0)
        if cost is None:
            cost = (item['avg_cost'] if item else 0) or 0
    else:
        cost = 0.0
    created = []
    for s in serials:
        prefix = 'TYR' if kind == 'tire' else 'UP'
        no = next_no(conn, prefix, int(date[:4]))
        ts = now_ts()
        cur = conn.execute(
            'INSERT INTO units(no, kind, item_id, part_no, description, serial_no, size, brand, spec, mfg_year, origin, status, condition, '
            'cost, location, supplier_id, notes, created_by, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (no, kind, item['id'] if item else None, part_no, desc, s, text(data.get('size'), 40).upper(), text(data.get('brand'), 60), text(data.get('spec'), 60),
             text(data.get('mfg_year'), 10), origin, 'in_stock', condition, r6(cost), text(data.get('location'), 60),
             int_or_none(data.get('supplier_id')), text(data.get('notes'), 500), user['id'], ts, ts))
        uid = cur.lastrowid
        _event(conn, user, uid, 'register', date, machine_id=m['id'] if m else None, hour_meter=hm,
               wo_id=int_or_none(data.get('wo_id')), voucher_id=int_or_none(data.get('voucher_id')),
               person=text(data.get('person'), 100), reason=text(data.get('reason'), 200), condition=condition,
               notes=text(data.get('notes'), 500))
        created.append({'id': uid, 'no': no})
    created = dismounted + created
    _bump_meter(conn, m['id'] if m else None, hm)
    audit(conn, user, 'register', 'unit', created[0]['id'], '%s %s — %d' % (KINDS[kind], part_no or desc, len(created)))
    return {'created': created, 'id': created[0]['id'], 'no': created[0]['no']}


def mount(conn, user, unit_id, data):
    """تركيب إطار/قطعة على آلية مع قراءة العداد"""
    need(user, 'units_manage')
    u = _get(conn, unit_id)
    if u['status'] != 'in_stock':
        raise AppError('لا يمكن التركيب: الحالة الحالية "%s"' % UNIT_STATUS[u['status']])
    if u['condition'] in ('repair', 'scrap'):
        raise AppError('القطعة بحالة "%s" — أرسلها للإصلاح أولاً' % CONDITIONS[u['condition']])
    m = _machine(conn, int_or_none(data.get('machine_id')))
    if not m['active']:
        raise AppError('الآلية غير فعالة')
    date = valid_date(data.get('date') or today(), 'تاريخ التركيب')
    if date > today():
        raise AppError('التاريخ في المستقبل')
    hm = num(data.get('hour_meter'), 'عداد الآلية عند التركيب', min_value=0)
    position = text(data.get('position'), 40)
    if u['kind'] == 'tire':
        need(user, 'issue_create')     # تركيب مباشر يجمع الصرف والتركيب؛ المهندس يستخدم «تأكيد التركيب» بعد صرف المستودع
        if not position:
            raise AppError('حدد موقع الإطار على الآلية')
        from . import tires as _tires
        if _tires.class_of(m) and position not in _tires.positions_for(m):
            raise AppError('الموقع "%s" غير موجود على %s (%s)' % (position, m['code'], '، '.join(_tires.positions_for(m))))
        busy = one(conn, "SELECT no, serial_no FROM units WHERE machine_id=? AND status='mounted' AND position=? AND kind='tire'",
                   (m['id'], position))
        if busy and position != 'احتياط':
            raise AppError('يوجد إطار مركّب في هذا الموقع (%s — %s). افكّه أولاً.' % (busy['serial_no'], busy['no']))
    person = text(data.get('person'), 100)
    wo_id = int_or_none(data.get('wo_id'))
    site = text(data.get('site'), 100) or m['site'] or ''
    voucher_id, charge, cost_note = None, 0.0, ''
    if u['never_mounted'] and u['origin'] == 'new' and u['item_id']:
        v = create_voucher(conn, user, {'type': 'OUT', 'machine_id': m['id'], 'receiver_name': person or user['full_name'], '_skip_tyres': True,
                                        'date': date, 'hour_meter': hm, 'wo_id': wo_id, 'site': site,
                                        'reason': 'تركيب %s %s' % (KINDS[u['kind']], u['serial_no']),
                                        'lines': [{'item_id': u['item_id'], 'qty': 1, 'notes': 'S/N %s — %s' % (u['serial_no'], position)}]},
                           internal=True)
        voucher_id = v['id']
        line_cost = scalar(conn, 'SELECT unit_cost FROM voucher_lines WHERE voucher_id=?', (voucher_id,)) or 0
        conn.execute('UPDATE units SET cost=? WHERE id=?', (r6(line_cost), unit_id))
        cost_note = 'صُرف من المستودع بسند %s' % v['no']
    else:
        charge = u['pending_charge'] or 0
    _event(conn, user, unit_id, 'mount', date, machine_id=m['id'], position=position, hour_meter=hm, wo_id=wo_id,
           voucher_id=voucher_id, cost=r6(charge), person=person, notes=text(data.get('notes'), 500) or cost_note, site=site)
    conn.execute("UPDATE units SET status='mounted', machine_id=?, position=?, mount_date=?, mount_hour_meter=?, never_mounted=0, "
                 "pending_charge=0, condition=CASE WHEN condition='new' THEN 'new' ELSE 'good' END, updated_at=? WHERE id=?",
                 (m['id'], position, date, hm, now_ts(), unit_id))
    _bump_meter(conn, m['id'], hm)
    audit(conn, user, 'mount', 'unit', unit_id, '%s على %s عند %s' % (u['no'], m['code'], hm))
    return {'id': unit_id, 'voucher_id': voucher_id}


def _dismount(conn, user, u, data):
    date = valid_date(data.get('date') or today(), 'تاريخ الفك')
    hm = num(data.get('hour_meter'), 'عداد الآلية عند الفك', allow_none=bool(data.get('_optional_hm')), min_value=0)
    hours = None
    if hm is not None and u['mount_hour_meter'] is not None:
        if hm < u['mount_hour_meter'] - EPS:
            raise AppError('عداد الفك (%s) أقل من عداد التركيب (%s)' % (hm, u['mount_hour_meter']))
        hours = hm - u['mount_hour_meter']
    condition = text(data.get('condition')) or 'good'
    if condition not in CONDITIONS or condition == 'new':
        condition = 'good'
    _event(conn, user, u['id'], 'dismount', date, machine_id=u['machine_id'], position=u['position'], hour_meter=hm, hours=hours,
           reason=text(data.get('reason'), 200), condition=condition, person=text(data.get('person'), 100),
           wo_id=int_or_none(data.get('wo_id')), notes=text(data.get('notes'), 500))
    status = 'scrapped' if (condition == 'scrap' and data.get('scrap_now')) else 'in_stock'
    conn.execute('UPDATE units SET status=?, condition=?, machine_id=NULL, position=?, total_hours=total_hours+?, location=?, '
                 'updated_at=? WHERE id=?', (status, condition, '', hours or 0, text(data.get('location'), 60) or u['location'],
                                             now_ts(), u['id']))
    _bump_meter(conn, u['machine_id'], hm)
    return hours


def dismount(conn, user, unit_id, data):
    need(user, 'units_manage')
    u = _get(conn, unit_id)
    if u['status'] != 'mounted':
        raise AppError('القطعة غير مركّبة على آلية')
    if u['kind'] == 'tire':
        req_text(data.get('reason'), 'سبب فك الإطار', 200)
        from . import tyreflow
        tyreflow._depth(conn, user, u['id'], valid_date(data.get('date') or today(), 'تاريخ الفك'),
                        num(data.get('depth'), 'عمق المداس عند الفك', allow_none=True, min_value=0), u['machine_id'], u['position'],
                        num(data.get('hour_meter'), 'عداد الآلية عند الفك', allow_none=True, min_value=0), 'عند الفك')
    hours = _dismount(conn, user, u, data)
    audit(conn, user, 'dismount', 'unit', unit_id, '%s — %s ساعة' % (u['no'], hours if hours is not None else '?'))
    return {'id': unit_id, 'hours': hours}


def send_repair(conn, user, unit_id, data):
    need(user, 'units_manage')
    u = _get(conn, unit_id)
    if u['status'] != 'in_stock':
        raise AppError('لا يمكن الإرسال للإصلاح: الحالة "%s"' % UNIT_STATUS[u['status']])
    sid = int_or_none(data.get('supplier_id'))
    vendor = text(data.get('vendor_name'), 150)
    if sid:
        s = one(conn, 'SELECT name FROM suppliers WHERE id=?', (sid,))
        if not s:
            raise AppError('المورد غير موجود')
        vendor = s['name']
    if not vendor:
        raise AppError('حدد الورشة أو جهة الإصلاح')
    date = valid_date(data.get('date') or today(), 'تاريخ الإرسال')
    ref = next_no(conn, 'RP', int(date[:4]))
    eid = _event(conn, user, unit_id, 'repair_send', date, ref_no=ref, supplier_id=sid, vendor_name=vendor,
                 expected_date=valid_date(data.get('expected_date'), 'تاريخ العودة المتوقع', allow_empty=True),
                 reason=req_text(data.get('reason') or data.get('description'), 'المطلوب إصلاحه', 500), status='open',
                 job_no=text(data.get('job_no'), 60), person=text(data.get('person'), 100), notes=text(data.get('notes'), 500))
    conn.execute("UPDATE units SET status='in_repair', updated_at=? WHERE id=?", (now_ts(), unit_id))
    wc_id = int_or_none(data.get('wc_id'))
    if wc_id:       # الدورة تبدأ بإنجاز العمل (أمر العمل) ثم الإرسال
        w = one(conn, "SELECT * FROM work_completions WHERE id=? AND status='active'", (wc_id,))
        if not w:
            raise AppError('إنجاز العمل غير موجود أو ملغى')
        if w['repair_event_id']:
            raise AppError('إنجاز العمل %s مرتبط بإرسال سابق' % w['no'])
        conn.execute('UPDATE work_completions SET repair_event_id=?, unit_id=?, supplier_id=COALESCE(supplier_id, ?), '
                     "vendor_name=CASE WHEN vendor_name='' THEN ? ELSE vendor_name END WHERE id=?", (eid, unit_id, sid, vendor, wc_id))
    audit(conn, user, 'repair_send', 'unit', unit_id, '%s → %s (%s)' % (u['no'], vendor, ref))
    return {'id': eid, 'ref_no': ref}


def receive_repair(conn, user, event_id, data):
    need(user, 'units_manage')
    ev = one(conn, "SELECT * FROM unit_events WHERE id=? AND type='repair_send'", (event_id,))
    if not ev:
        raise AppError('عملية الإصلاح غير موجودة', 404)
    if ev['status'] != 'open':
        raise AppError('عملية الإصلاح مغلقة مسبقاً')
    u = _get(conn, ev['unit_id'])
    result = text(data.get('result')) or 'returned'
    if result not in ('returned', 'failed'):
        raise AppError('النتيجة غير صحيحة')
    date = valid_date(data.get('date') or today(), 'تاريخ العودة')
    if date < ev['date']:
        raise AppError('تاريخ العودة قبل تاريخ الإرسال')
    awaiting = 1 if (result == 'returned' and str(data.get('awaiting_invoice')) in ('1', 'true', 'True')) else 0
    cost = 0.0 if awaiting else num(data.get('cost') or 0, 'تكلفة الإصلاح', min_value=0)
    job_no = text(data.get('job_no'), 60) or ev['job_no']
    inv_no = '' if awaiting else text(data.get('invoice_no'), 60)
    invoice_id = None
    if ev['supplier_id'] and inv_no and cost > EPS:
        ex = one(conn, 'SELECT id FROM invoices WHERE supplier_id=? AND invoice_no=?', (ev['supplier_id'], inv_no))
        if ex:
            invoice_id = ex['id']
        else:
            invoice_id = create_invoice(conn, user, {
                'supplier_id': ev['supplier_id'], 'invoice_no': inv_no, 'date': date, 'amount': cost,
                'notes': 'فاتورة إصلاح %s — %s %s' % (ev['ref_no'], u['part_no'] or u['description'], u['serial_no'])},
                internal=True)['id']
    conn.execute('UPDATE unit_events SET status=?, return_date=?, cost=?, job_no=?, invoice_no=?, invoice_id=?, warranty=?, awaiting_invoice=?, '
                 "notes=CASE WHEN ?<>'' THEN ? ELSE notes END WHERE id=?",
                 (result, date, r6(cost), job_no, inv_no, invoice_id, text(data.get('warranty'), 100), awaiting,
                  text(data.get('notes'), 500), text(data.get('notes'), 500), event_id))
    if inv_no or cost > EPS or awaiting:
        conn.execute("UPDATE work_completions SET cost=?, invoice_no=?, invoice_id=COALESCE(?, invoice_id) WHERE repair_event_id=? AND status='active'",
                     (r6(cost), inv_no, invoice_id, event_id))
    _event(conn, user, u['id'], 'repair_return', date, ref_no=ev['ref_no'], supplier_id=ev['supplier_id'], vendor_name=ev['vendor_name'],
           job_no=job_no, invoice_no=inv_no, cost=r6(cost), status=result, notes=text(data.get('notes'), 500))
    new_cond = 'good' if result == 'returned' else 'scrap'
    conn.execute("UPDATE units SET status='in_stock', condition=?, repair_cost=repair_cost+?, pending_charge=pending_charge+?, "
                 'updated_at=? WHERE id=?', (new_cond, r6(cost), r6(cost) if result == 'returned' else 0, now_ts(), u['id']))
    audit(conn, user, 'repair_return', 'unit', u['id'], '%s — %s — %.3f' % (ev['ref_no'], REPAIR_STATUS[result], cost))
    return {'id': event_id, 'invoice_id': invoice_id}


def attach_repair_invoice(conn, user, event_id, data):
    """فاتورة إصلاح وصلت بعد عودة القطعة — وحتى بعد تركيبها: تُحمّل الكلفة على الآلية المركّبة عليها"""
    need(user, 'units_manage')
    ev = one(conn, "SELECT * FROM unit_events WHERE id=? AND type='repair_send'", (event_id,))
    if not ev or ev['status'] != 'returned' or not ev['awaiting_invoice']:
        raise AppError('لا توجد فاتورة إصلاح بانتظار الإدخال لهذه العملية', 404)
    u = _get(conn, ev['unit_id'])
    inv_no = req_text(data.get('invoice_no'), 'رقم الفاتورة', 60)
    cost = num(data.get('cost'), 'قيمة الفاتورة (قبل الضريبة)', min_value=0)
    date = valid_date(data.get('date') or today(), 'تاريخ الفاتورة')
    sid = ev['supplier_id'] or int_or_none(data.get('supplier_id'))
    invoice_id = None
    if sid:
        ex = one(conn, 'SELECT id FROM invoices WHERE supplier_id=? AND invoice_no=?', (sid, inv_no))
        invoice_id = ex['id'] if ex else create_invoice(conn, user, {
            'supplier_id': sid, 'invoice_no': inv_no, 'date': date, 'amount': cost,
            'notes': 'فاتورة إصلاح %s — %s %s' % (ev['ref_no'], u['part_no'] or u['description'], u['serial_no'])}, internal=True)['id']
    conn.execute('UPDATE unit_events SET cost=?, invoice_no=?, invoice_id=?, awaiting_invoice=0 WHERE id=?', (r6(cost), inv_no, invoice_id, event_id))
    conn.execute("UPDATE unit_events SET cost=?, invoice_no=? WHERE unit_id=? AND type='repair_return' AND ref_no=?",
                 (r6(cost), inv_no, ev['unit_id'], ev['ref_no']))
    conn.execute("UPDATE work_completions SET cost=?, invoice_no=?, invoice_id=COALESCE(?, invoice_id) WHERE repair_event_id=? AND status='active'",
                 (r6(cost), inv_no, invoice_id, event_id))
    conn.execute('UPDATE units SET repair_cost=repair_cost+?, updated_at=? WHERE id=?', (r6(cost), now_ts(), u['id']))
    charged = ''
    mount = one(conn, "SELECT id, machine_id FROM unit_events WHERE unit_id=? AND type='mount' AND id>? ORDER BY id DESC LIMIT 1", (u['id'], event_id))
    if mount:
        conn.execute('UPDATE unit_events SET cost=COALESCE(cost,0)+? WHERE id=?', (r6(cost), mount['id']))
        charged = ' — حُمّلت على الآلية المركّبة عليها'
    else:
        conn.execute('UPDATE units SET pending_charge=pending_charge+? WHERE id=?', (r6(cost), u['id']))
    audit(conn, user, 'update', 'unit', u['id'], 'فاتورة إصلاح متأخرة %s — %.3f%s' % (inv_no, cost, charged))
    return {'id': event_id, 'invoice_id': invoice_id}


def cancel_repair(conn, user, event_id):
    need(user, 'units_manage')
    ev = one(conn, "SELECT * FROM unit_events WHERE id=? AND type='repair_send' AND status='open'", (event_id,))
    if not ev:
        raise AppError('لا يمكن إلغاء هذه العملية')
    conn.execute("UPDATE unit_events SET status='cancelled' WHERE id=?", (event_id,))
    conn.execute("UPDATE units SET status='in_stock', updated_at=? WHERE id=?", (now_ts(), ev['unit_id']))
    audit(conn, user, 'repair_cancel', 'unit', ev['unit_id'], ev['ref_no'])


def scrap(conn, user, unit_id, data):
    need(user, 'units_manage')
    u = _get(conn, unit_id)
    if u['status'] not in ('in_stock',):
        raise AppError('يمكن إتلاف القطع الموجودة في المستودع فقط')
    _event(conn, user, unit_id, 'scrap', valid_date(data.get('date') or today(), 'التاريخ'),
           reason=req_text(data.get('reason'), 'سبب الإتلاف', 300), notes=text(data.get('notes'), 500))
    conn.execute("UPDATE units SET status='scrapped', condition='scrap', updated_at=? WHERE id=?", (now_ts(), unit_id))
    audit(conn, user, 'scrap', 'unit', unit_id, u['no'])


def update(conn, user, unit_id, data):
    need(user, 'units_manage')
    u = _get(conn, unit_id)
    fields = {'serial_no': text(data.get('serial_no'), 60).upper(), 'size': text(data.get('size'), 40).upper(),
              'brand': text(data.get('brand'), 60), 'mfg_year': text(data.get('mfg_year'), 10), 'spec': text(data.get('spec'), 60),
              'description': text(data.get('description'), 200) or u['description'], 'location': text(data.get('location'), 60),
              'notes': text(data.get('notes'), 500)}
    if u['status'] == 'in_stock' and text(data.get('condition')) in ('good', 'repair', 'scrap'):
        fields['condition'] = text(data.get('condition'))
    if u['kind'] == 'tire' and not fields['serial_no']:
        raise AppError('الرقم التسلسلي مطلوب للإطار')
    fields['updated_at'] = now_ts()
    conn.execute('UPDATE units SET %s WHERE id=?' % ','.join('%s=?' % k for k in fields), list(fields.values()) + [unit_id])
    audit(conn, user, 'update', 'unit', unit_id, u['no'])
    return {'id': unit_id}


# ---------------------------------------------------------------- القوائم والتقارير
def _running(conn, u):
    if u['status'] == 'mounted' and u['mount_hour_meter'] is not None and u.get('machine_meter') is not None:
        return max(u['machine_meter'] - u['mount_hour_meter'], 0)
    return None


def list_units(conn, q):
    where, params = ['1=1'], []
    kind = text(q.get('kind'))
    if kind in KINDS:
        where.append('u.kind=?')
        params.append(kind)
    st = text(q.get('status'))
    if st in UNIT_STATUS:
        where.append('u.status=?')
        params.append(st)
    elif st == 'active':
        where.append("u.status<>'scrapped'")
    cond = text(q.get('condition'))
    if cond in CONDITIONS:
        where.append('u.condition=?')
        params.append(cond)
    mid = int_or_none(q.get('machine_id'))
    if mid:
        where.append('u.machine_id=?')
        params.append(mid)
    s = text(q.get('q'), 100)
    if s:
        p = _like(s)
        where.append('(norm(u.no) LIKE ? OR norm(u.serial_no) LIKE ? OR norm(u.part_no) LIKE ? OR norm(u.description) LIKE ? '
                     'OR norm(u.size) LIKE ? OR norm(u.brand) LIKE ? OR norm(m.code) LIKE ?)')
        params += [p] * 7
    rows = all_rows(conn, 'SELECT u.*, m.code AS machine_code, m.plate_no AS machine_plate, m.hour_meter AS machine_meter, '
                          'm.meter_unit, (SELECT m2.code FROM unit_events e JOIN machines m2 ON m2.id=e.machine_id '
                          " WHERE e.unit_id=u.id AND e.type='register' LIMIT 1) AS source_machine, "
                          "(SELECT e.date FROM unit_events e WHERE e.unit_id=u.id AND e.type='register' LIMIT 1) AS reg_date, "
                          "(SELECT e.reason FROM unit_events e WHERE e.unit_id=u.id AND e.type='register' LIMIT 1) AS reg_reason "
                          'FROM units u LEFT JOIN machines m ON m.id=u.machine_id WHERE %s ORDER BY u.id DESC LIMIT ?'
                    % ' AND '.join(where), params + [max(1, min(int_or(q.get('limit'), 1000), 5000))])
    for r in rows:
        r['running_hours'] = _running(conn, r)
        r['life_hours'] = (r['total_hours'] or 0) + (r['running_hours'] or 0)
        tc = (r['cost'] or 0) + (r['repair_cost'] or 0)
        r['cost_per_hour'] = (tc / r['life_hours']) if r['life_hours'] and tc else None
    return rows


def unit_detail(conn, unit_id):
    u = one(conn, 'SELECT u.*, m.code AS machine_code, m.plate_no AS machine_plate, m.hour_meter AS machine_meter, m.meter_unit, '
                  's.name AS supplier FROM units u LEFT JOIN machines m ON m.id=u.machine_id LEFT JOIN suppliers s ON s.id=u.supplier_id '
                  'WHERE u.id=?', (unit_id,))
    if not u:
        raise AppError('السجل غير موجود', 404)
    u['events'] = all_rows(conn, 'SELECT e.*, m.code AS machine_code, us.full_name AS user_name, w.no AS wo_no, v.no AS voucher_no '
                                 'FROM unit_events e LEFT JOIN machines m ON m.id=e.machine_id LEFT JOIN users us ON us.id=e.user_id '
                                 'LEFT JOIN work_orders w ON w.id=e.wo_id LEFT JOIN vouchers v ON v.id=e.voucher_id '
                                 'WHERE e.unit_id=? ORDER BY e.id', (unit_id,))
    u['running_hours'] = _running(conn, u)
    u['life_hours'] = (u['total_hours'] or 0) + (u['running_hours'] or 0)
    return u


def repairs(conn, q):
    """سجل الإصلاحات مع جودة الإصلاح: عداد التركيب بعد الإصلاح، عداد الفك/العطل التالي، عمر الإصلاح بالساعات"""
    where, params = ["e.type='repair_send'"], []
    st = text(q.get('status'))
    if st in REPAIR_STATUS:
        where.append('e.status=?')
        params.append(st)
    kind = text(q.get('kind'))
    if kind in KINDS:
        where.append('u.kind=?')
        params.append(kind)
    f = valid_date(q.get('from'), 'من تاريخ', allow_empty=True)
    t = valid_date(q.get('to'), 'إلى تاريخ', allow_empty=True)
    if f:
        where.append('e.date>=?')
        params.append(f)
    if t:
        where.append('e.date<=?')
        params.append(t)
    s = text(q.get('q'), 100)
    if s:
        p = _like(s)
        where.append('(norm(e.ref_no) LIKE ? OR norm(e.vendor_name) LIKE ? OR norm(u.serial_no) LIKE ? OR norm(u.part_no) LIKE ? '
                     'OR norm(u.description) LIKE ? OR norm(e.job_no) LIKE ? OR norm(e.invoice_no) LIKE ?)')
        params += [p] * 7
    rows = all_rows(conn, 'SELECT e.*, u.no AS unit_no, u.kind, u.part_no, u.description, u.serial_no, u.size, u.brand, '
                          'u.status AS unit_status, src.code AS source_machine, srcev.hour_meter AS source_hm, '
                          "(SELECT w.id FROM work_completions w WHERE w.repair_event_id=e.id AND w.status='active') AS wc_id, "
                          "(SELECT w.no FROM work_completions w WHERE w.repair_event_id=e.id AND w.status='active') AS wc_no "

                          'FROM unit_events e JOIN units u ON u.id=e.unit_id '
                          "LEFT JOIN unit_events srcev ON srcev.id=(SELECT MAX(x.id) FROM unit_events x WHERE x.unit_id=u.id AND x.id<e.id "
                          "AND x.type IN ('register','dismount')) LEFT JOIN machines src ON src.id=srcev.machine_id "
                          'WHERE %s ORDER BY e.date DESC, e.id DESC LIMIT 3000' % ' AND '.join(where), params)
    for r in rows:
        r['install_machine'] = r['install_date'] = r['install_hm'] = r['fail_date'] = r['fail_hm'] = r['fail_reason'] = None
        r['life_hours'] = None
        r['life_state'] = ''
        if r['status'] != 'returned':
            continue
        nxt_send = scalar(conn, "SELECT MIN(id) FROM unit_events WHERE unit_id=? AND type='repair_send' AND id>?", (r['unit_id'], r['id']))
        lim = nxt_send or 10 ** 12
        mnt = one(conn, "SELECT e.*, m.code, m.hour_meter AS cur_hm FROM unit_events e LEFT JOIN machines m ON m.id=e.machine_id "
                        "WHERE e.unit_id=? AND e.type='mount' AND e.id>? AND e.id<? ORDER BY e.id LIMIT 1", (r['unit_id'], r['id'], lim))
        if not mnt:
            r['life_state'] = 'not_installed'
            continue
        r['install_machine'], r['install_date'], r['install_hm'] = mnt['code'], mnt['date'], mnt['hour_meter']
        dm = one(conn, "SELECT * FROM unit_events WHERE unit_id=? AND type='dismount' AND id>? AND id<? ORDER BY id LIMIT 1",
                 (r['unit_id'], mnt['id'], lim))
        if dm:
            r['fail_date'], r['fail_hm'], r['fail_reason'] = dm['date'], dm['hour_meter'], dm['reason']
            if dm['hour_meter'] is not None and mnt['hour_meter'] is not None:
                r['life_hours'] = dm['hour_meter'] - mnt['hour_meter']
            r['life_state'] = 'ended'
        else:
            if mnt['cur_hm'] is not None and mnt['hour_meter'] is not None:
                r['life_hours'] = max(mnt['cur_hm'] - mnt['hour_meter'], 0)
            r['life_state'] = 'running'
    vendors = {}
    for r in rows:
        if r['status'] in ('returned', 'failed'):
            v = vendors.setdefault(r['vendor_name'], {'vendor': r['vendor_name'], 'count': 0, 'returned': 0, 'failed': 0, 'cost': 0,
                                                      'ended': 0, 'ended_hours': 0, 'running': 0})
            v['count'] += 1
            v['cost'] += r['cost'] or 0
            v[r['status']] += 1
            if r['life_state'] == 'ended' and r['life_hours'] is not None:
                v['ended'] += 1
                v['ended_hours'] += r['life_hours']
            if r['life_state'] == 'running':
                v['running'] += 1
    for v in vendors.values():
        v['avg_life'] = (v['ended_hours'] / v['ended']) if v['ended'] else None
    return {'rows': rows, 'by_vendor': sorted(vendors.values(), key=lambda x: -x['count']),
            'open': sum(1 for r in rows if r['status'] == 'open'), 'total_cost': sum(r['cost'] or 0 for r in rows if r['status'] != 'cancelled')}


def tire_life(conn, q):
    """عمر الإطارات وتكلفة الساعة حسب النوع/المقاس"""
    rows = list_units(conn, {'kind': 'tire', 'limit': 5000})
    groups = {}
    for r in rows:
        key = (r['brand'] or '—', r['size'] or '—')
        g = groups.setdefault(key, {'brand': key[0], 'size': key[1], 'count': 0, 'scrapped': 0, 'mounted': 0, 'hours': 0, 'cost': 0,
                                    'scrapped_hours': 0})
        g['count'] += 1
        g['hours'] += r['life_hours'] or 0
        g['cost'] += (r['cost'] or 0) + (r['repair_cost'] or 0)
        if r['status'] == 'scrapped':
            g['scrapped'] += 1
            g['scrapped_hours'] += r['life_hours'] or 0
        if r['status'] == 'mounted':
            g['mounted'] += 1
    for g in groups.values():
        g['avg_life_scrapped'] = (g['scrapped_hours'] / g['scrapped']) if g['scrapped'] else None
        g['cost_per_hour'] = (g['cost'] / g['hours']) if g['hours'] else None
    mounted = [r for r in rows if r['status'] == 'mounted']
    mounted.sort(key=lambda r: (r['machine_code'] or '', r['position'] or ''))
    return {'rows': rows, 'by_type': sorted(groups.values(), key=lambda g: -g['count']), 'mounted': mounted}


def machine_units(conn, mid):
    return {'mounted': all_rows(conn, "SELECT * FROM units WHERE machine_id=? AND status='mounted' ORDER BY kind DESC, position", (mid,)),
            'events': all_rows(conn, 'SELECT e.*, u.no AS unit_no, u.kind, u.serial_no, u.part_no, u.description, u.size, u.brand '
                                     'FROM unit_events e JOIN units u ON u.id=e.unit_id WHERE e.machine_id=? ORDER BY e.date DESC, e.id DESC LIMIT 60', (mid,))}


def machine_charges(conn, mid, f=None, t=None):
    """تكاليف الإصلاح المحمّلة على الآلية عند تركيب قطع/إطارات مُصلّحة (ما لم يُحمّل عبر سند صرف)"""
    params = [mid]
    dc = ''
    if f:
        dc += ' AND e.date>=?'
        params.append(f)
    if t:
        dc += ' AND e.date<=?'
        params.append(t)
    return all_rows(conn, "SELECT e.date, e.hour_meter, e.position, e.cost, u.no AS unit_no, u.kind, u.serial_no, u.part_no, u.description "
                          "FROM unit_events e JOIN units u ON u.id=e.unit_id WHERE e.type='mount' AND e.machine_id=? AND e.voucher_id IS NULL "
                          "AND e.cost > 0 %s ORDER BY e.date" % dc, params)


def summary(conn):
    def c(sql, p=()):
        return scalar(conn, sql, p) or 0
    return {
        'tires': {'in_stock': c("SELECT COUNT(*) FROM units WHERE kind='tire' AND status='in_stock'"),
                  'mounted': c("SELECT COUNT(*) FROM units WHERE kind='tire' AND status='mounted'"),
                  'in_repair': c("SELECT COUNT(*) FROM units WHERE kind='tire' AND status='in_repair'"),
                  'scrapped': c("SELECT COUNT(*) FROM units WHERE kind='tire' AND status='scrapped'")},
        'parts': {'good': c("SELECT COUNT(*) FROM units WHERE kind='part' AND status='in_stock' AND condition='good'"),
                  'repair': c("SELECT COUNT(*) FROM units WHERE kind='part' AND status='in_stock' AND condition='repair'"),
                  'scrap': c("SELECT COUNT(*) FROM units WHERE kind='part' AND status='in_stock' AND condition='scrap'"),
                  'in_repair': c("SELECT COUNT(*) FROM units WHERE kind='part' AND status='in_repair'"),
                  'mounted': c("SELECT COUNT(*) FROM units WHERE kind='part' AND status='mounted'")},
        'repairs_open': c("SELECT COUNT(*) FROM unit_events WHERE type='repair_send' AND status='open'"),
        'repairs_overdue': c("SELECT COUNT(*) FROM unit_events WHERE type='repair_send' AND status='open' AND expected_date<>'' AND expected_date<?",
                             (today(),)),
        'positions': TIRE_POSITIONS, 'dismount_reasons': DISMOUNT_REASONS_TIRE,
    }
