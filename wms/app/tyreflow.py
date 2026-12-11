# -*- coding: utf-8 -*-
"""
الإطارات على خطوتين — المستودع يصرف، والمهندس يؤكد التركيب:
1) أمين المستودع يصرف الإطار على آلية: الجديد بسند صرف (S/N والنوع والمقاس والمواصفة لكل حبة)، والمُصلَّح والمستعمل
   من الساحة باختياره برقمه التسلسلي. يصبح الإطار «مصروف — بانتظار التركيب» على تلك الآلية.
2) المهندس يؤكد التركيب: عداد الآلية، والموقع حسب يد السائق وهو جالس، وعمق المداس الأولي، وسبب التركيب.
   إذا كان الموقع مشغولاً يُفك الإطار القديم في نفس الخطوة مع سبب الفك. أو يعترض «ليس لهذه الآلية» فيعود لأمين المستودع.
- النقل المباشر من آلية لآلية (المهندس): فك + تركيب في خطوة واحدة، نفس سجل الإطار، بلا كلفة جديدة.
- الكلفة: الجديد بسعر سند الصرف (FIFO)، والمُصلَّح بكلفة إصلاحه عند التركيب، والمستعمل بلا كلفة.
- اليمين واليسار دائماً حسب يد السائق وهو جالس في مقعده (للأمامي والخلفي).
"""
import re

from . import units as U
from .core import EPS, AppError, audit, create_voucher, has, int_or_none, need, next_no, now_ts, num, r6, req_text, text, today, valid_date
from .db import all_rows, norm, one, scalar

PENDING_ALERT_HOURS = 48
FIT_REASONS = ['إطار جديد على موقع فارغ', 'بديل لإطار مفكوك', 'نقل من آلية أخرى', 'تبديل مواقع على نفس الآلية', 'أخرى']
TYRE_WORDS = re.compile(r'(إطار|اطار|كفر|TIRE|TYRE|TYR)', re.I)


def is_tyre_item(conn, it):
    """صنف إطار يحتاج رقماً تسلسلياً عند صرفه على آلية: من قسم الإطارات واسمه أو رقمه يدل على إطار (وليس جنطاً أو ملحقاً)"""
    sec = scalar(conn, 'SELECT section FROM categories WHERE id=?', (it.get('category_id'),)) if it.get('category_id') else None
    if sec != 'tires':
        return False
    return bool(TYRE_WORDS.search('%s %s %s' % (it.get('name') or '', it.get('name_en') or '', it.get('part_no') or '')))


def _size_from_item(it):
    m = re.search(r'(\d{2,3}(?:\.\d{1,2})?/?\d{0,2}\s*-?\s*R\s*\d{2}(?:\.\d)?)', '%s %s' % (it.get('name') or '', it.get('name_en') or ''), re.I)
    return m.group(1).replace(' ', '').upper() if m else ''


def check_voucher_tyres(conn, parsed, lines):
    """قبل إنشاء سند الصرف: كل سطر إطار يحتاج بيانات كل حبة (S/N إلزامي، غير مكرر، وغير مسجل على آلية أو مصروف)"""
    seen = set()
    plan = []
    for i, ((it, qty, _, _), ln) in enumerate(zip(parsed, lines), 1):
        if not is_tyre_item(conn, it):
            plan.append(None)
            continue
        n = int(round(qty))
        if abs(qty - n) > EPS:
            raise AppError('السطر %d: كمية الإطارات يجب أن تكون عدداً صحيحاً' % i)
        rows = ln.get('tyres') if isinstance(ln.get('tyres'), list) else []
        rows = [r for r in rows if isinstance(r, dict)]
        if len(rows) != n or any(not text(r.get('serial_no'), 60) for r in rows):
            raise AppError('السطر %d (%s): اكتب الرقم التسلسلي S/N لكل إطار (%d)' % (i, it['part_no'], n))
        out = []
        for r in rows:
            sn = text(r.get('serial_no'), 60).upper()
            if sn in seen:
                raise AppError('الرقم التسلسلي %s مكرر في السند' % sn)
            seen.add(sn)
            ex = one(conn, "SELECT * FROM units WHERE kind='tire' AND norm(serial_no)=? AND status<>'scrapped'", (norm(sn),))
            if ex and not (ex['status'] == 'in_stock' and ex['never_mounted'] and ex['origin'] == 'new' and ex['item_id'] == it['id']):
                raise AppError('الرقم التسلسلي %s مسجل مسبقاً (%s — %s)' % (sn, ex['no'], U.UNIT_STATUS.get(ex['status'], ex['status'])))
            out.append({'serial_no': sn, 'brand': text(r.get('brand'), 60), 'size': text(r.get('size'), 40).upper() or _size_from_item(it),
                        'spec': text(r.get('spec'), 60), 'mfg_year': text(r.get('mfg_year'), 10), 'existing': ex})
        plan.append(out)
    return plan


def issue_from_voucher(conn, user, vid, vno, machine_id, vdate, plan, person=''):
    """بعد إنشاء سند الصرف: سجل لكل إطار بحالة «بانتظار التركيب» على الآلية، بكلفة سطره في السند"""
    lines = all_rows(conn, 'SELECT id, item_id, unit_cost FROM voucher_lines WHERE voucher_id=? ORDER BY id', (vid,))
    made = []
    for ln, tyres in zip(lines, plan):
        if not tyres:
            continue
        for t in tyres:
            ex = t['existing']
            ts = now_ts()
            if ex:
                uid = ex['id']
                conn.execute("UPDATE units SET status='issued', machine_id=?, position='', never_mounted=0, cost=?, issue_flag='', "
                             "brand=CASE WHEN ?<>'' THEN ? ELSE brand END, size=CASE WHEN ?<>'' THEN ? ELSE size END, "
                             "spec=CASE WHEN ?<>'' THEN ? ELSE spec END, mfg_year=CASE WHEN ?<>'' THEN ? ELSE mfg_year END, updated_at=? WHERE id=?",
                             (machine_id, r6(ln['unit_cost']), t['brand'], t['brand'], t['size'], t['size'], t['spec'], t['spec'],
                              t['mfg_year'], t['mfg_year'], ts, uid))
            else:
                it = one(conn, 'SELECT part_no, name FROM items WHERE id=?', (ln['item_id'],))
                no = next_no(conn, 'TYR', int(vdate[:4]))
                uid = conn.execute(
                    'INSERT INTO units(no, kind, item_id, part_no, description, serial_no, size, brand, spec, mfg_year, origin, status, condition, '
                    "machine_id, cost, never_mounted, notes, created_by, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,'new','issued','new',?,?,0,?,?,?,?)",
                    (no, 'tire', ln['item_id'], it['part_no'], it['name'], t['serial_no'], t['size'], t['brand'], t['spec'], t['mfg_year'],
                     machine_id, r6(ln['unit_cost']), '', user['id'], ts, ts)).lastrowid
                U._event(conn, user, uid, 'register', vdate, voucher_id=vid, notes='سُجّل من سند الصرف %s' % vno)
            U._event(conn, user, uid, 'issue', vdate, machine_id=machine_id, voucher_id=vid, person=person, cost=r6(ln['unit_cost']),
                     notes='صُرف بسند %s — بانتظار تأكيد التركيب' % vno)
            made.append(uid)
    return made


def on_voucher_cancel(conn, vid):
    """إلغاء سند صرف فيه إطارات: مسموح فقط قبل التركيب، وتعود الإطارات لرصيد المستودع بأرقامها"""
    rows = all_rows(conn, "SELECT DISTINCT u.* FROM unit_events e JOIN units u ON u.id=e.unit_id WHERE e.type='issue' AND e.voucher_id=?", (vid,))
    for u in rows:
        last = scalar(conn, "SELECT MAX(id) FROM unit_events WHERE unit_id=? AND type='issue'", (u['id'],))
        mine = scalar(conn, "SELECT voucher_id FROM unit_events WHERE id=?", (last,)) == vid
        if mine and u['status'] != 'issued':
            raise AppError('لا يمكن إلغاء السند: الإطار %s رُكّب على الآلية — افكّه أولاً' % u['serial_no'])
    for u in rows:
        if u['status'] == 'issued':
            conn.execute("UPDATE units SET status='in_stock', machine_id=NULL, never_mounted=1, issue_flag='', updated_at=? WHERE id=?", (now_ts(), u['id']))
            U._event(conn, None, u['id'], 'unissue', today(), voucher_id=vid, notes='أُلغي سند الصرف — عاد لرصيد المستودع')


def _machine(conn, mid):
    m = one(conn, 'SELECT * FROM machines WHERE id=?', (mid,)) if mid else None
    if not m:
        raise AppError('اختر الآلية')
    if not m['active']:
        raise AppError('الآلية %s غير فعالة' % m['code'])
    return m


def issue_registered(conn, user, unit_id, data):
    """صرف إطار مسجّل (مُصلَّح أو مستعمل أو جديد مسجّل برقمه) من الساحة على آلية — بانتظار تأكيد المهندس"""
    need(user, 'issue_create')
    u = U._get(conn, unit_id)
    if u['kind'] != 'tire':
        raise AppError('هذا السجل ليس إطاراً')
    if u['status'] != 'in_stock':
        raise AppError('لا يمكن الصرف: الحالة الحالية "%s"' % U.UNIT_STATUS.get(u['status'], u['status']))
    if u['condition'] in ('repair', 'scrap'):
        raise AppError('الإطار بحالة "%s" — أرسله للإصلاح أولاً' % U.CONDITIONS[u['condition']])
    m = _machine(conn, int_or_none(data.get('machine_id')))
    date = valid_date(data.get('date') or today(), 'التاريخ')
    if date > today():
        raise AppError('التاريخ في المستقبل')
    person = text(data.get('person'), 100) or user['full_name']
    vid, vno, cost = None, '', 0.0
    if u['never_mounted'] and u['origin'] == 'new' and u['item_id']:
        v = create_voucher(conn, user, {'type': 'OUT', 'machine_id': m['id'], 'receiver_name': person, 'date': date, '_skip_tyres': True,
                                        'reason': 'صرف إطار %s' % u['serial_no'], 'site': m['site'] or '',
                                        'lines': [{'item_id': u['item_id'], 'qty': 1, 'notes': 'S/N %s' % u['serial_no']}]}, internal=True)
        vid, vno = v['id'], v['no']
        cost = scalar(conn, 'SELECT unit_cost FROM voucher_lines WHERE voucher_id=?', (vid,)) or 0
        conn.execute('UPDATE units SET cost=? WHERE id=?', (r6(cost), unit_id))
    conn.execute("UPDATE units SET status='issued', machine_id=?, position='', never_mounted=0, issue_flag='', updated_at=? WHERE id=?",
                 (m['id'], now_ts(), unit_id))
    kind = 'جديد' if vid else ('مُصلَّح' if (u['pending_charge'] or 0) > EPS or u['repair_cost'] else 'مستعمل')
    U._event(conn, user, unit_id, 'issue', date, machine_id=m['id'], voucher_id=vid, person=person, cost=r6(cost),
             notes=text(data.get('notes'), 300) or ('صُرف %s من الساحة — بانتظار تأكيد التركيب' % kind + (' — سند %s' % vno if vno else '')))
    audit(conn, user, 'issue', 'unit', unit_id, '%s → %s' % (u['serial_no'], m['code']))
    return {'id': unit_id, 'voucher_id': vid, 'voucher_no': vno}


def _check_position(conn, m, position):
    from . import tires as T
    if not position:
        raise AppError('حدد موقع الإطار على الآلية')
    if T.class_of(m) and position not in T.positions_for(m):
        raise AppError('الموقع "%s" غير موجود على %s (%s)' % (position, m['code'], '، '.join(T.positions_for(m))))


def _depth(conn, user, uid, date, depth, mid, position, hm, notes):
    if depth is None:
        return
    if depth > 250:
        raise AppError('عمق المداس %s ملم غير منطقي' % depth)
    conn.execute('INSERT INTO tire_depths(unit_id, date, depth, machine_id, position, hour_meter, notes, user_id, created_at) VALUES (?,?,?,?,?,?,?,?,?)',
                 (uid, date, depth, mid, position, hm, notes, user['id'], now_ts()))


def _free_position(conn, user, m, position, date, hm, rep, skip_id=None):
    """الموقع مشغول؟ يُفك الإطار القديم في نفس الخطوة (سبب الفك إلزامي)، وإلا خطأ واضح"""
    if position == 'احتياط':
        return None
    busy = one(conn, "SELECT * FROM units WHERE machine_id=? AND status='mounted' AND position=? AND kind='tire' AND id<>?",
               (m['id'], position, skip_id or 0))
    if not busy:
        return None
    rep = rep if isinstance(rep, dict) else {}
    if not rep.get('reason'):
        raise AppError('يوجد إطار مركّب في هذا الموقع (%s — %s). اكتب سبب فكّه ليُفك في نفس الخطوة.' % (busy['serial_no'], busy['no']))
    d = num(rep.get('depth'), 'عمق الإطار المفكوك', allow_none=True, min_value=0)
    _depth(conn, user, busy['id'], date, d, m['id'], position, hm, 'عند الفك')
    U._dismount(conn, user, busy, {'date': date, 'hour_meter': hm, 'reason': req_text(rep.get('reason'), 'سبب فك الإطار القديم', 200),
                                   'condition': rep.get('condition') or 'repair', 'notes': text(rep.get('notes'), 500),
                                   'person': text(rep.get('person'), 100), 'location': text(rep.get('location'), 60)})
    audit(conn, user, 'dismount', 'unit', busy['id'], '%s — فُك عند تركيب بديل' % busy['no'])
    return {'id': busy['id'], 'no': busy['no'], 'serial_no': busy['serial_no']}


def _put_on(conn, user, u, m, position, date, hm, voucher_id, charge, notes, person=''):
    U._event(conn, user, u['id'], 'mount', date, machine_id=m['id'], position=position, hour_meter=hm, voucher_id=voucher_id,
             cost=r6(charge), person=person, notes=notes, site=m['site'] or '')
    conn.execute("UPDATE units SET status='mounted', machine_id=?, position=?, mount_date=?, mount_hour_meter=?, never_mounted=0, pending_charge=0, "
                 "issue_flag='', condition=CASE WHEN condition='new' THEN 'new' ELSE 'good' END, updated_at=? WHERE id=?",
                 (m['id'], position, date, hm, now_ts(), u['id']))
    U._bump_meter(conn, m['id'], hm)


def fit(conn, user, unit_id, data):
    """المهندس: تأكيد تركيب إطار مصروف على الآلية نفسها"""
    need(user, 'units_manage')
    u = U._get(conn, unit_id)
    if u['status'] != 'issued':
        raise AppError('الإطار ليس بانتظار التركيب (الحالة: %s)' % U.UNIT_STATUS.get(u['status'], u['status']))
    if str(data.get('confirm')) not in ('1', 'true', 'True'):
        raise AppError('أكّد أن الإطار رُكّب فعلاً على هذه الآلية')
    m = _machine(conn, u['machine_id'])
    date = valid_date(data.get('date') or today(), 'تاريخ التركيب')
    if date > today():
        raise AppError('التاريخ في المستقبل')
    iss = one(conn, "SELECT * FROM unit_events WHERE unit_id=? AND type='issue' ORDER BY id DESC LIMIT 1", (unit_id,))
    if iss and date < iss['date']:
        raise AppError('تاريخ التركيب قبل تاريخ الصرف (%s)' % iss['date'])
    hm = num(data.get('hour_meter'), 'عداد الآلية عند التركيب', min_value=0)
    position = text(data.get('position'), 40)
    _check_position(conn, m, position)
    depth = num(data.get('depth'), 'عمق المداس عند التركيب', allow_none=True, min_value=0)
    freed = _free_position(conn, user, m, position, date, hm, data.get('replace'), unit_id)
    reason = text(data.get('reason'), 100)
    notes = ' — '.join(x for x in (reason, text(data.get('notes'), 400)) if x)
    vid = iss['voucher_id'] if iss else None
    charge = 0 if vid else (u['pending_charge'] or 0)
    _put_on(conn, user, u, m, position, date, hm, vid, charge, notes, text(data.get('person'), 100))
    _depth(conn, user, unit_id, date, depth, m['id'], position, hm, 'عند التركيب')
    audit(conn, user, 'mount', 'unit', unit_id, '%s على %s — %s عند %s' % (u['serial_no'], m['code'], position, hm))
    return {'id': unit_id, 'dismounted': freed}


def reject(conn, user, unit_id, data):
    """المهندس: «ليس لهذه الآلية» — يعود لأمين المستودع ليصحح"""
    need(user, 'units_manage')
    u = U._get(conn, unit_id)
    if u['status'] != 'issued':
        raise AppError('الإطار ليس بانتظار التركيب')
    note = req_text(data.get('notes'), 'سبب الاعتراض', 300)
    conn.execute("UPDATE units SET issue_flag='rejected', updated_at=? WHERE id=?", (now_ts(), unit_id))
    U._event(conn, user, unit_id, 'reject', today(), machine_id=u['machine_id'], notes=note)
    audit(conn, user, 'reject', 'unit', unit_id, '%s — %s' % (u['serial_no'], note))
    return {'id': unit_id}


def unissue(conn, user, unit_id, data):
    """أمين المستودع: إرجاع إطار مصروف لم يُركّب إلى المستودع (الجديد بسند إرجاع على الآلية نفسها)"""
    if not has(user, 'issue_create', 'return_create'):
        need(user, 'return_create')
    u = U._get(conn, unit_id)
    if u['status'] != 'issued':
        raise AppError('الإطار ليس بانتظار التركيب')
    date = valid_date(data.get('date') or today(), 'التاريخ')
    iss = one(conn, "SELECT * FROM unit_events WHERE unit_id=? AND type='issue' ORDER BY id DESC LIMIT 1", (unit_id,))
    rvid, rno, back_new = None, '', False
    if iss and iss['voucher_id'] and u['item_id']:
        m = one(conn, 'SELECT * FROM machines WHERE id=?', (u['machine_id'],))
        r = create_voucher(conn, user, {'type': 'RET', 'machine_id': u['machine_id'], 'date': date, 'receiver_name': user['full_name'],
                                        'site': (m or {}).get('site') or '', 'reason': 'إرجاع إطار لم يُركّب %s' % u['serial_no'],
                                        'lines': [{'item_id': u['item_id'], 'qty': 1, 'notes': 'S/N %s' % u['serial_no']}]}, internal=True)
        rvid, rno, back_new = r['id'], r['no'], True
    conn.execute("UPDATE units SET status='in_stock', machine_id=NULL, position='', issue_flag='', never_mounted=?, updated_at=? WHERE id=?",
                 (1 if back_new else u['never_mounted'], now_ts(), unit_id))
    U._event(conn, user, unit_id, 'unissue', date, machine_id=u['machine_id'], voucher_id=rvid,
             notes=text(data.get('notes'), 300) or ('أُرجع للمستودع' + (' بسند %s' % rno if rno else '')))
    audit(conn, user, 'unissue', 'unit', unit_id, u['serial_no'])
    return {'id': unit_id, 'voucher_id': rvid, 'voucher_no': rno}


def transfer(conn, user, unit_id, data):
    """المهندس: نقل إطار من آلية إلى آلية مباشرة (أو تبديل موقعه على نفس الآلية) — نفس السجل، بلا كلفة جديدة"""
    need(user, 'units_manage')
    u = U._get(conn, unit_id)
    if u['kind'] != 'tire' or u['status'] != 'mounted':
        raise AppError('الإطار غير مركّب على آلية')
    src = one(conn, 'SELECT * FROM machines WHERE id=?', (u['machine_id'],))
    m = _machine(conn, int_or_none(data.get('machine_id')))
    date = valid_date(data.get('date') or today(), 'تاريخ النقل')
    if date > today():
        raise AppError('التاريخ في المستقبل')
    if u['mount_date'] and date < u['mount_date']:
        raise AppError('تاريخ النقل قبل تاريخ التركيب (%s)' % u['mount_date'])
    same = m['id'] == src['id']
    hm_from = num(data.get('from_hour_meter') if not same else data.get('hour_meter'), 'عداد %s عند الفك' % src['code'], min_value=0)
    hm = hm_from if same else num(data.get('hour_meter'), 'عداد %s عند التركيب' % m['code'], min_value=0)
    position = text(data.get('position'), 40)
    _check_position(conn, m, position)
    if same and position == u['position']:
        raise AppError('اختر موقعاً مختلفاً')
    reason = req_text(data.get('reason'), 'سبب النقل', 200)
    depth = num(data.get('depth'), 'عمق المداس عند النقل', allow_none=True, min_value=0)
    _depth(conn, user, unit_id, date, depth, src['id'], u['position'], hm_from, 'عند النقل')
    old_pos = u['position']
    U._dismount(conn, user, u, {'date': date, 'hour_meter': hm_from, 'reason': 'نقل: ' + reason, 'condition': 'good',
                                'person': text(data.get('person'), 100), 'notes': 'إلى %s — %s' % (m['code'], position)})
    freed = _free_position(conn, user, m, position, date, hm, data.get('replace'), unit_id)
    u = U._get(conn, unit_id)
    _put_on(conn, user, u, m, position, date, hm, None, 0,
            '%s %s — %s — %s' % ('تبديل موقع من' if same else 'نقل من', src['code'], old_pos, reason), text(data.get('person'), 100))
    _depth(conn, user, unit_id, date, depth, m['id'], position, hm, 'بعد النقل')
    audit(conn, user, 'transfer', 'unit', unit_id, '%s: %s %s → %s %s' % (u['serial_no'], src['code'], old_pos, m['code'], position))
    return {'id': unit_id, 'dismounted': freed}


def pending(conn, q=None):
    """إطارات مصروفة بانتظار تأكيد التركيب"""
    q = q or {}
    where, params = ["u.kind='tire' AND u.status='issued'"], []
    mid = int_or_none(q.get('machine_id'))
    if mid:
        where.append('u.machine_id=?')
        params.append(mid)
    rows = all_rows(conn, 'SELECT u.id, u.no, u.serial_no, u.size, u.brand, u.spec, u.mfg_year, u.origin, u.issue_flag, u.pending_charge, u.repair_cost, '
                          'u.total_hours, u.machine_id, m.code AS machine_code, m.type AS machine_type, m.model AS machine_model, m.hour_meter AS machine_hm, '
                          'm.equip_class, e.date AS issue_date, e.created_at AS issued_at, e.person, v.no AS voucher_no, us.full_name AS issued_by '
                          "FROM units u JOIN machines m ON m.id=u.machine_id LEFT JOIN unit_events e ON e.id=(SELECT MAX(x.id) FROM unit_events x WHERE x.unit_id=u.id AND x.type='issue') "
                          'LEFT JOIN vouchers v ON v.id=e.voucher_id LEFT JOIN users us ON us.id=e.user_id WHERE %s ORDER BY e.created_at' % ' AND '.join(where), params)
    from datetime import datetime
    now = datetime.now()
    from . import tires as T
    for r in rows:
        try:
            r['age_hours'] = round((now - datetime.strptime((r['issued_at'] or '')[:19], '%Y-%m-%d %H:%M:%S')).total_seconds() / 3600, 1)
        except ValueError:
            r['age_hours'] = None
        r['late'] = bool(r['age_hours'] is not None and r['age_hours'] > PENDING_ALERT_HOURS)
        r['kind_label'] = 'جديد' if r['voucher_no'] else ('مُصلَّح' if (r['pending_charge'] or 0) > EPS or r['repair_cost'] else 'مستعمل')
        r['reject_note'] = scalar(conn, "SELECT notes FROM unit_events WHERE unit_id=? AND type='reject' ORDER BY id DESC LIMIT 1", (r['id'],)) if r['issue_flag'] else ''
        r['positions'] = T.positions_for({'equip_class': r['equip_class'], 'type': r['machine_type']})
        r['class'] = T.class_of({'equip_class': r['equip_class'], 'type': r['machine_type']})
    return {'rows': rows, 'alert_hours': PENDING_ALERT_HOURS, 'late': sum(1 for r in rows if r['late']),
            'rejected': sum(1 for r in rows if r['issue_flag'] == 'rejected'), 'fit_reasons': FIT_REASONS}


def yard(conn, q):
    """إطارات مسجّلة في الساحة جاهزة للصرف (جديدة بأرقامها، مُصلَّحة، مستعملة)"""
    s = text(q.get('q'), 60)
    where, params = ["u.kind='tire' AND u.status='in_stock' AND u.condition IN ('new','good')"], []
    if s:
        where.append('(norm(u.serial_no) LIKE ? OR norm(u.size) LIKE ? OR norm(u.brand) LIKE ?)')
        params += ['%' + norm(s) + '%'] * 3
    rows = all_rows(conn, 'SELECT u.*, (SELECT m.code FROM unit_events e JOIN machines m ON m.id=e.machine_id WHERE e.unit_id=u.id AND e.type=\'dismount\' '
                          'ORDER BY e.id DESC LIMIT 1) AS from_machine, (SELECT e.reason FROM unit_events e WHERE e.unit_id=u.id AND e.type=\'dismount\' ORDER BY e.id DESC LIMIT 1) AS from_reason, '
                          "(SELECT e.awaiting_invoice FROM unit_events e WHERE e.unit_id=u.id AND e.type='repair_send' ORDER BY e.id DESC LIMIT 1) AS awaiting_invoice, "
                          '(SELECT d.depth FROM tire_depths d WHERE d.unit_id=u.id ORDER BY d.date DESC, d.id DESC LIMIT 1) AS last_depth '
                          'FROM units u WHERE %s ORDER BY u.size, u.serial_no LIMIT 500' % ' AND '.join(where), params)
    for r in rows:
        r['kind_label'] = 'جديد' if (r['never_mounted'] and r['origin'] == 'new') else ('مُصلَّح' if (r['pending_charge'] or 0) > EPS or r['repair_cost'] else 'مستعمل')
        r['charge'] = None if (r['never_mounted'] and r['origin'] == 'new') else (r['pending_charge'] or 0)
    return rows


def alerts(conn):
    return [r for r in pending(conn)['rows'] if r['late']]


# ------------------------------------------------------------------ التقرير: آلية / نوع آليات / الكل
def report(conn, q):
    from . import tires as T
    scope = text(q.get('scope')) or 'all'
    f = valid_date(q.get('from'), 'من تاريخ', allow_empty=True)
    t = valid_date(q.get('to'), 'إلى تاريخ', allow_empty=True)
    machines = all_rows(conn, 'SELECT id, code, type, model, site, hour_meter, equip_class, active FROM machines ORDER BY code')
    if scope == 'machine':
        mid = int_or_none(q.get('machine_id'))
        machines = [m for m in machines if m['id'] == mid]
        if not machines:
            raise AppError('اختر الآلية')
        title = 'تقرير إطارات الآلية %s' % machines[0]['code']
    elif scope == 'class':
        cls = text(q.get('class'))
        if cls not in T.LAYOUTS:
            raise AppError('اختر نوع الآليات')
        machines = [m for m in machines if T.class_of(m) == cls]
        title = 'تقرير إطارات %s' % T.CLASS_LABEL[cls]
    else:
        scope = 'all'
        title = 'تقرير إطارات كل الآليات'
    ids = [m['id'] for m in machines]
    by_id = {m['id']: m for m in machines}
    cur, hist, depths = [], [], []
    if ids:
        ph = ','.join('?' * len(ids))
        mounted = T._mounted(conn, 'AND u.machine_id IN (%s)' % ph, ids)
        order = {p: i for i, p in enumerate(T.ALL_POSITIONS)}
        mounted.sort(key=lambda r: (r['machine_code'], order.get(r['position'], 99)))
        for r in mounted:
            cur.append({k: r.get(k) for k in ('id', 'machine_id', 'machine_code', 'machine_type', 'position', 'serial_no', 'brand', 'size', 'spec',
                                              'mount_date', 'mount_hour_meter', 'running_hours', 'total_hours', 'depth', 'depth_date', 'wear_rate',
                                              'remaining_hours', 'state', 'pct', 'cost', 'repair_cost')})
        pend = [r for r in pending(conn)['rows'] if r['machine_id'] in by_id]
        dc, dp = '', []
        if f:
            dc += ' AND e.date>=?'
            dp.append(f)
        if t:
            dc += ' AND e.date<=?'
            dp.append(t)
        hist = all_rows(conn, 'SELECT e.id, e.date, e.type, e.position, e.hour_meter, e.hours, e.reason, e.condition, e.notes, e.cost, e.machine_id, m.code AS machine_code, '
                              'u.id AS unit_id, u.serial_no, u.brand, u.size, u.spec, v.no AS voucher_no, us.full_name AS user_name FROM unit_events e JOIN units u ON u.id=e.unit_id '
                              'JOIN machines m ON m.id=e.machine_id LEFT JOIN vouchers v ON v.id=e.voucher_id LEFT JOIN users us ON us.id=e.user_id '
                              "WHERE u.kind='tire' AND e.type IN ('issue','mount','dismount','reject','unissue') AND e.machine_id IN (%s)%s ORDER BY e.date, e.id" % (ph, dc), ids + dp)
        dd = dc.replace('e.date', 'd.date')
        depths = all_rows(conn, 'SELECT d.date, d.depth, d.hour_meter, d.position, d.notes, m.code AS machine_code, u.serial_no, u.size, us.full_name AS user_name '
                                'FROM tire_depths d JOIN units u ON u.id=d.unit_id JOIN machines m ON m.id=d.machine_id LEFT JOIN users us ON us.id=d.user_id '
                                'WHERE d.machine_id IN (%s)%s ORDER BY m.code, d.date, d.id' % (ph, dd), ids + dp)
    else:
        pend = []
    out_m = []
    if scope == 'machine':
        fm = T.fleet_map(conn, {})
        mm = [x for x in fm['machines'] if x['id'] == ids[0]]
        out_m = mm
    return {'scope': scope, 'title': title, 'from': f, 'to': t, 'machines': [by_id[i] for i in ids], 'current': cur, 'pending': pend,
            'history': hist, 'depths': depths, 'map': out_m}
