"""العهد، إنجازات العمل، سجل الصرف اليومي، القطع المصلّحة، وسجل صرف الآلية"""
from .core import (AppError, CUSTODY_COND, VTYPES, audit, doc_no, int_or_none, list_attachments, need, now_ts, num,
                   r6, req_text, text, today, valid_date, create_invoice)
from .db import all_rows, one, scalar

ISSUE_TYPES = ('OUT', 'EXT', 'CUS')


# ================================================================ العهد
def list_custody(conn, q):
    where, params = ["v.type='CUS'", "v.status='posted'"], []
    if int_or_none(q.get('employee_id')):
        where.append('v.employee_id=?')
        params.append(int_or_none(q.get('employee_id')))
    s = text(q.get('q'), 80)
    if s:
        where.append('(v.no LIKE ? OR v.receiver_name LIKE ? OR EXISTS (SELECT 1 FROM voucher_lines l JOIN items i ON i.id=l.item_id '
                     'WHERE l.voucher_id=v.id AND (i.part_no LIKE ? OR i.name LIKE ?)))')
        params += ['%' + s + '%'] * 4
    rows = all_rows(conn, 'SELECT v.id, v.no, v.date, v.receiver_name, v.employee_id, e.job_title, v.total, v.notes, '
                          '(SELECT COALESCE(SUM(qty),0) FROM voucher_lines WHERE voucher_id=v.id) AS qty, '
                          '(SELECT COALESCE(SUM(qty-returned_qty-closed_qty),0) FROM voucher_lines WHERE voucher_id=v.id) AS outstanding, '
                          "(SELECT GROUP_CONCAT(i.part_no || ' × ' || (CASE WHEN l.qty = CAST(l.qty AS INTEGER) THEN CAST(l.qty AS INTEGER) ELSE l.qty END), '، ') FROM voucher_lines l JOIN items i ON i.id=l.item_id WHERE l.voucher_id=v.id) AS items "
                          'FROM vouchers v LEFT JOIN employees e ON e.id=v.employee_id WHERE ' + ' AND '.join(where) +
                          ' ORDER BY v.date DESC, v.id DESC LIMIT 2000', params)
    st = text(q.get('status'))
    for r in rows:
        r['outstanding'] = r6(r['outstanding'])
        r['state'] = 'open' if r['outstanding'] > 1e-9 else 'closed'
    if st in ('open', 'closed'):
        rows = [r for r in rows if r['state'] == st]
    return rows


def employee_custody(conn, employee_id):
    """ما في ذمة الموظف الآن (لبراءة الذمة)"""
    e = one(conn, 'SELECT * FROM employees WHERE id=?', (employee_id,))
    if not e:
        raise AppError('الموظف غير موجود', 404)
    e['lines'] = all_rows(conn, 'SELECT v.no, v.date, i.part_no, i.name, i.unit, l.qty, l.returned_qty, l.closed_qty, '
                                '(l.qty-l.returned_qty-l.closed_qty) AS outstanding, l.unit_cost FROM voucher_lines l '
                                "JOIN vouchers v ON v.id=l.voucher_id JOIN items i ON i.id=l.item_id WHERE v.type='CUS' AND v.status='posted' "
                                'AND v.employee_id=? AND l.qty-l.returned_qty-l.closed_qty > 1e-9 ORDER BY v.date, l.id', (employee_id,))
    e['clear'] = not e['lines']
    return e


# ================================================================ إنجازات العمل
WC_FIELDS = ('side_no', 'request_no', 'materials', 'before_text', 'after_text', 'vendor_name', 'invoice_no', 'notes', 'title', 'serials')


def wc_prefill(conn, repair_event_id):
    ev = one(conn, "SELECT e.*, u.no AS unit_no, u.part_no, u.description, u.serial_no, u.machine_id AS unit_machine, "
                   "u.item_id, i.name AS item_name FROM unit_events e JOIN units u ON u.id=e.unit_id LEFT JOIN items i ON i.id=u.item_id "
                   "WHERE e.id=? AND e.type='repair_send'", (repair_event_id,))
    if not ev:
        raise AppError('عملية الإصلاح غير موجودة', 404)
    mid = scalar(conn, "SELECT machine_id FROM unit_events WHERE unit_id=? AND machine_id IS NOT NULL AND id<? ORDER BY id DESC LIMIT 1",
                 (ev['unit_id'], ev['id'])) or ev['unit_machine']
    m = one(conn, 'SELECT id, code, type, model, plate_no FROM machines WHERE id=?', (mid,)) if mid else None
    name = ev['item_name'] or ev['description'] or ''
    return {'repair_event_id': ev['id'], 'unit_id': ev['unit_id'], 'machine_id': m['id'] if m else None,
            'machine_code': m['code'] if m else '', 'side_no': (m['plate_no'] or m['code']) if m else '',
            'request_no': ev['ref_no'], 'materials': ' — '.join(x for x in (ev['part_no'], name, ('S/N ' + ev['serial_no']) if ev['serial_no'] else '') if x),
            'before_text': ev['reason'] or '', 'after_text': '', 'supplier_id': ev['supplier_id'], 'vendor_name': ev['vendor_name'] or '',
            'invoice_no': ev['invoice_no'] or '', 'invoice_id': ev['invoice_id'], 'cost': ev['cost'] or 0,
            'return_date': ev['return_date'], 'status': ev['status']}


def _wc_payload(conn, data):
    p = {k: text(data.get(k), 2000 if k in ('materials', 'before_text', 'after_text', 'notes') else 60 if k == 'title' else 150) for k in WC_FIELDS}
    p['date'] = valid_date(data.get('date') or today(), 'التاريخ')
    p['kind'] = 'workshop' if data.get('kind') == 'workshop' else 'repair'
    hm = data.get('hour_meter')
    p['hour_meter'] = num(hm, 'عداد ساعات العمل', allow_none=True, min_value=0) if hm not in (None, '') else None
    if not p['materials']:
        raise AppError('اكتب القطعة أو القطع أو المواد المطلوب إصلاحها' if p['kind'] == 'repair' else 'اكتب العمل المطلوب من الورشة')
    p['machine_id'] = int_or_none(data.get('machine_id'))
    if p['machine_id'] and not one(conn, 'SELECT id FROM machines WHERE id=?', (p['machine_id'],)):
        raise AppError('الآلية غير موجودة')
    p['supplier_id'] = int_or_none(data.get('supplier_id'))
    if p['supplier_id']:
        sp = one(conn, 'SELECT name FROM suppliers WHERE id=?', (p['supplier_id'],))
        if not sp:
            raise AppError('جهة الإصلاح غير موجودة')
        p['vendor_name'] = p['vendor_name'] or sp['name']
    p['cost'] = r6(num(data.get('cost') or 0, 'الكلفة', min_value=0))
    p['invoice_id'] = int_or_none(data.get('invoice_id'))
    return p


def create_wc(conn, user, data):
    need(user, 'units_manage')
    p = _wc_payload(conn, data)
    rid = int_or_none(data.get('repair_event_id'))
    unit_id = int_or_none(data.get('unit_id'))
    if unit_id and not one(conn, 'SELECT id FROM units WHERE id=?', (unit_id,)):
        raise AppError('القطعة غير موجودة')
    if rid:
        pre = wc_prefill(conn, rid)
        unit_id = pre['unit_id']
        ex = scalar(conn, "SELECT no FROM work_completions WHERE repair_event_id=? AND status='active'", (rid,))
        if ex:
            raise AppError('لهذا الإصلاح إنجاز عمل مسجّل مسبقاً: %s' % ex)
        if not p['invoice_id']:
            p['invoice_id'] = pre['invoice_id']
    no = doc_no(conn, 'WC', p['date'])
    cur = conn.execute('INSERT INTO work_completions(no, date, repair_event_id, unit_id, machine_id, side_no, request_no, materials, '
                       'before_text, after_text, supplier_id, vendor_name, invoice_no, invoice_id, cost, notes, created_by, created_at) '
                       'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (no, p['date'], rid, unit_id, p['machine_id'], p['side_no'], p['request_no'], p['materials'], p['before_text'],
                        p['after_text'], p['supplier_id'], p['vendor_name'], p['invoice_no'], p['invoice_id'], p['cost'], p['notes'],
                        user['id'], now_ts()))
    conn.execute('UPDATE work_completions SET title=?, kind=?, hour_meter=?, serials=? WHERE id=?', (p['title'], p['kind'], p['hour_meter'], p['serials'], cur.lastrowid))
    audit(conn, user, 'create', 'wc', cur.lastrowid, no)
    return {'id': cur.lastrowid, 'no': no}


def update_wc(conn, user, wid, data):
    need(user, 'units_manage')
    w = one(conn, 'SELECT * FROM work_completions WHERE id=?', (wid,))
    if not w:
        raise AppError('إنجاز العمل غير موجود', 404)
    if w['status'] != 'active':
        raise AppError('إنجاز العمل ملغى')
    p = _wc_payload(conn, data)
    conn.execute('UPDATE work_completions SET date=?, machine_id=?, side_no=?, request_no=?, materials=?, before_text=?, after_text=?, '
                 'supplier_id=?, vendor_name=?, invoice_no=?, invoice_id=COALESCE(?, invoice_id), cost=?, notes=? WHERE id=?',
                 (p['date'], p['machine_id'], p['side_no'], p['request_no'], p['materials'], p['before_text'], p['after_text'],
                  p['supplier_id'], p['vendor_name'], p['invoice_no'], p['invoice_id'], p['cost'], p['notes'], wid))
    conn.execute('UPDATE work_completions SET title=?, kind=?, hour_meter=?, serials=? WHERE id=?', (p['title'], p['kind'], p['hour_meter'], p['serials'], wid))
    audit(conn, user, 'update', 'wc', wid, w['no'])
    return {'id': wid}


def attach_wc_invoice(conn, user, wid, data):
    """فاتورة إنجاز عمل بلا إرسال قطعة (ورشة في الموقع): التكلفة تُعرف فقط عند وصول الفاتورة"""
    need(user, 'units_manage')
    w = one(conn, "SELECT * FROM work_completions WHERE id=? AND status='active'", (wid,))
    if not w:
        raise AppError('إنجاز العمل غير موجود أو ملغى', 404)
    if w['repair_event_id']:
        raise AppError('هذا الإنجاز مرتبط بإرسال قطعة: أدخل الفاتورة من استلام الإصلاح')
    inv_no = req_text(data.get('invoice_no'), 'رقم الفاتورة', 60)
    cost = num(data.get('cost'), 'قيمة الفاتورة (قبل الضريبة)', min_value=0)
    date = valid_date(data.get('date') or today(), 'تاريخ الفاتورة')
    sid = int_or_none(data.get('supplier_id')) or w['supplier_id']
    invoice_id = None
    if sid:
        if not one(conn, 'SELECT id FROM suppliers WHERE id=?', (sid,)):
            raise AppError('جهة الإصلاح غير موجودة')
        ex = one(conn, 'SELECT id FROM invoices WHERE supplier_id=? AND invoice_no=?', (sid, inv_no))
        invoice_id = ex['id'] if ex else create_invoice(conn, user, {'supplier_id': sid, 'invoice_no': inv_no, 'date': date, 'amount': cost,
                                                                     'notes': 'إنجاز عمل %s' % w['no']}, internal=True)['id']
    conn.execute('UPDATE work_completions SET cost=?, invoice_no=?, invoice_id=?, supplier_id=COALESCE(?, supplier_id) WHERE id=?',
                 (r6(cost), inv_no, invoice_id, sid, wid))
    audit(conn, user, 'update', 'wc', wid, 'فاتورة %s — %.3f' % (inv_no, cost))
    return {'id': wid, 'invoice_id': invoice_id}


def set_wc_after(conn, user, wid, data):
    """حالة القطعة بعد الإصلاح — تُكتب لاحقاً (تركّبت وعملت جيداً، أو ظهرت مشكلة)"""
    need(user, 'units_manage')
    if not one(conn, "SELECT id FROM work_completions WHERE id=? AND status='active'", (wid,)):
        raise AppError('إنجاز العمل غير موجود أو ملغى', 404)
    conn.execute('UPDATE work_completions SET after_text=? WHERE id=?', (text(data.get('after_text'), 2000), wid))
    audit(conn, user, 'update', 'wc', wid, 'حالة القطعة بعد الإصلاح')
    return {'id': wid}


def cancel_wc(conn, user, wid, reason):
    need(user, 'units_manage')
    w = one(conn, "SELECT * FROM work_completions WHERE id=? AND status='active'", (wid,))
    if not w:
        raise AppError('إنجاز العمل غير موجود أو ملغى', 404)
    conn.execute("UPDATE work_completions SET status='cancelled', notes=notes || ? WHERE id=?",
                 (' — أُلغي: ' + req_text(reason, 'سبب الإلغاء', 300), wid))
    audit(conn, user, 'cancel', 'wc', wid, w['no'])
    return {'id': wid}


WC_SELECT = ('SELECT w.*, m.code AS machine_code, m.type AS machine_type, s.name AS supplier, u.full_name AS created_by_name, '
             'inv.invoice_no AS inv_no, ut.no AS unit_no, ev.awaiting_invoice, ev.status AS repair_status, ev.ref_no AS repair_ref '
             'FROM work_completions w LEFT JOIN unit_events ev ON ev.id=w.repair_event_id LEFT JOIN machines m ON m.id=w.machine_id '
             'LEFT JOIN suppliers s ON s.id=w.supplier_id LEFT JOIN users u ON u.id=w.created_by '
             'LEFT JOIN invoices inv ON inv.id=w.invoice_id LEFT JOIN units ut ON ut.id=w.unit_id ')


def list_wc(conn, q):
    where, params = ['1=1'], []
    ym = text(q.get('ym'), 7)
    if ym:
        where.append('substr(w.date,1,%d)=?' % len(ym))
        params.append(ym)
    s = text(q.get('q'), 80)
    if s:
        where.append('(w.no LIKE ? OR w.title LIKE ? OR w.materials LIKE ? OR w.request_no LIKE ? OR w.vendor_name LIKE ? OR m.code LIKE ? OR w.invoice_no LIKE ?)')
        params += ['%' + s + '%'] * 7
    if int_or_none(q.get('supplier_id')):
        where.append('w.supplier_id=?')
        params.append(int_or_none(q.get('supplier_id')))
    rows = all_rows(conn, WC_SELECT + 'WHERE ' + ' AND '.join(where) + ' ORDER BY w.date DESC, w.id DESC LIMIT 3000', params)
    arch = all_rows(conn, "SELECT substr(date,1,7) AS ym, COUNT(*) AS n FROM work_completions GROUP BY ym ORDER BY ym DESC")
    return {'rows': rows, 'archive': arch}


def get_wc(conn, wid):
    w = one(conn, WC_SELECT + 'WHERE w.id=?', (wid,))
    if not w:
        raise AppError('إنجاز العمل غير موجود', 404)
    w['attachments'] = list_attachments(conn, 'wc', wid)
    w['invoice_attachments'] = list_attachments(conn, 'invoice', w['invoice_id']) if w['invoice_id'] else []
    return w


def repairs_for_wc(conn):
    """إصلاحات أُرجعت ولم يُسجَّل لها إنجاز عمل بعد"""
    return all_rows(conn, "SELECT e.id, e.ref_no, e.date, e.return_date, e.vendor_name, e.cost, e.invoice_no, u.no AS unit_no, u.part_no, "
                          "u.description, u.serial_no, i.name AS item_name FROM unit_events e JOIN units u ON u.id=e.unit_id "
                          "LEFT JOIN items i ON i.id=u.item_id WHERE e.type='repair_send' AND e.status='returned' AND NOT EXISTS "
                          "(SELECT 1 FROM work_completions w WHERE w.repair_event_id=e.id AND w.status='active') ORDER BY e.return_date DESC LIMIT 500")


# ================================================================ سجل الصرف اليومي
DAILY_SELECT = ("SELECT v.id AS voucher_id, v.no, v.type, v.date, v.time, v.receiver_name, e.job_title AS receiver_title, "
                "u.full_name AS issued_by, m.code AS machine_code, m.type AS machine_type, m.plate_no, v.party_name, "
                "i.part_no, i.name AS item_name, i.unit, l.qty, l.unit_cost, l.total, v.reason "
                "FROM voucher_lines l JOIN vouchers v ON v.id=l.voucher_id JOIN items i ON i.id=l.item_id "
                "LEFT JOIN machines m ON m.id=v.machine_id LEFT JOIN employees e ON e.id=v.employee_id "
                "LEFT JOIN users u ON u.id=v.created_by ")


def _daily_where(q):
    where, params = ["v.status='posted'", 'v.type IN (%s)' % ','.join("'%s'" % t for t in ISSUE_TYPES)], []
    if int_or_none(q.get('machine_id')):
        where.append('v.machine_id=?')
        params.append(int_or_none(q.get('machine_id')))
    if int_or_none(q.get('user_id')):
        where.append('v.created_by=?')
        params.append(int_or_none(q.get('user_id')))
    r = text(q.get('receiver'), 80)
    if r:
        where.append('v.receiver_name LIKE ?')
        params.append('%' + r + '%')
    return where, params


def daily_log(conn, q):
    where, params = _daily_where(q)
    d = text(q.get('date'), 10)
    if d:
        rows = all_rows(conn, DAILY_SELECT + 'WHERE ' + ' AND '.join(where + ['v.date=?']) + ' ORDER BY v.time, v.id, l.id', params + [d])
        for r in rows:
            r['type_label'] = VTYPES.get(r['type'], r['type'])
            r['to'] = (r['machine_code'] + (' — ' + r['machine_type'] if r['machine_type'] else '')) if r['machine_code'] else \
                (r['party_name'] if r['type'] == 'EXT' else ('عهدة: ' + r['receiver_name'] if r['type'] == 'CUS' else ''))
        return {'date': d, 'rows': rows, 'total': r6(sum(r['total'] for r in rows)), 'vouchers': len({r['voucher_id'] for r in rows})}
    ym = text(q.get('ym'), 7)
    if ym:
        days = all_rows(conn, 'SELECT v.date, COUNT(DISTINCT v.id) AS vouchers, COUNT(*) AS lines, SUM(l.total) AS total '
                              'FROM voucher_lines l JOIN vouchers v ON v.id=l.voucher_id WHERE ' + ' AND '.join(where + ['substr(v.date,1,7)=?']) +
                              ' GROUP BY v.date ORDER BY v.date DESC', params + [ym])
        return {'ym': ym, 'days': days}
    months = all_rows(conn, 'SELECT substr(v.date,1,7) AS ym, COUNT(DISTINCT v.date) AS days, COUNT(DISTINCT v.id) AS vouchers, SUM(l.total) AS total '
                            'FROM voucher_lines l JOIN vouchers v ON v.id=l.voucher_id WHERE ' + ' AND '.join(where) +
                            ' GROUP BY ym ORDER BY ym DESC', params)
    return {'months': months}


def daily_rows_range(conn, q):
    """للتصدير: كل أسطر شهر أو فترة"""
    where, params = _daily_where(q)
    ym = text(q.get('ym'), 7)
    if ym:
        where.append('substr(v.date,1,7)=?')
        params.append(ym)
    d = text(q.get('date'), 10)
    if d:
        where.append('v.date=?')
        params.append(d)
    return all_rows(conn, DAILY_SELECT + 'WHERE ' + ' AND '.join(where) + ' ORDER BY v.date, v.time, v.id, l.id', params)


# ================================================================ القطع المصلّحة
def repaired_parts(conn, q):
    s = text(q.get('q'), 80)
    where, params = ["u.status='in_stock'", "u.condition='good'",
                     "EXISTS (SELECT 1 FROM unit_events e WHERE e.unit_id=u.id AND e.type='repair_send' AND e.status='returned')"], []
    if s:
        where.append('(u.no LIKE ? OR u.part_no LIKE ? OR u.description LIKE ? OR u.serial_no LIKE ? OR i.name LIKE ?)')
        params += ['%' + s + '%'] * 5
    return all_rows(conn, "SELECT u.id, u.no, u.kind, u.part_no, COALESCE(i.name, u.description) AS name, u.serial_no, u.size, u.location, "
                          "u.repair_cost, e.ref_no, e.vendor_name, e.return_date, e.invoice_no, e.id AS repair_id, "
                          "(SELECT w.id FROM work_completions w WHERE w.repair_event_id=e.id AND w.status='active') AS wc_id, "
                          "(SELECT w.no FROM work_completions w WHERE w.repair_event_id=e.id AND w.status='active') AS wc_no "
                          "FROM units u LEFT JOIN items i ON i.id=u.item_id JOIN unit_events e ON e.id=(SELECT MAX(x.id) FROM unit_events x "
                          "WHERE x.unit_id=u.id AND x.type='repair_send' AND x.status='returned') WHERE " + ' AND '.join(where) +
                          ' ORDER BY e.return_date DESC LIMIT 2000', params)


# ================================================================ سجل صرف الآلية
def machine_log(conn, mid, q):
    m = one(conn, 'SELECT id, code, type, model, plate_no FROM machines WHERE id=?', (mid,))
    if not m:
        raise AppError('الآلية غير موجودة', 404)
    where, params = ["v.status='posted'", "v.type IN ('OUT','RET')", 'v.machine_id=?'], [mid]
    for k, op in (('from', '>='), ('to', '<=')):
        d = text(q.get(k), 10)
        if d:
            where.append('v.date %s ?' % op)
            params.append(d)
    rows = all_rows(conn, "SELECT v.id AS voucher_id, v.no, v.type, v.date, v.time, v.receiver_name, u.full_name AS issued_by, v.hour_meter, "
                          "v.reason, i.part_no, i.name AS item_name, i.unit, l.qty, l.unit_cost, l.total FROM voucher_lines l "
                          "JOIN vouchers v ON v.id=l.voucher_id JOIN items i ON i.id=l.item_id LEFT JOIN users u ON u.id=v.created_by "
                          'WHERE ' + ' AND '.join(where) + ' ORDER BY v.date, v.time, v.id, l.id', params)
    run = 0.0
    for r in rows:
        sign = -1 if r['type'] == 'RET' else 1
        r['net'] = r6(sign * r['total'])
        run += r['net']
        r['running'] = r6(run)
        r['type_label'] = VTYPES.get(r['type'], r['type'])
    reps = all_rows(conn, "SELECT e.ref_no, e.return_date AS date, e.vendor_name, e.cost, u.part_no, COALESCE(i.name, u.description) AS name "
                          "FROM unit_events e JOIN units u ON u.id=e.unit_id LEFT JOIN items i ON i.id=u.item_id WHERE e.type='repair_send' "
                          "AND e.status='returned' AND e.cost>0 AND e.unit_id IN (SELECT unit_id FROM unit_events WHERE machine_id=?) ORDER BY e.return_date",
                     (mid,))
    m['rows'], m['total'], m['repairs'] = rows, r6(run), reps
    return m


COND = CUSTODY_COND
