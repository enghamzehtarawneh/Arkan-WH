# -*- coding: utf-8 -*-
"""استيراد الأصناف والآليات من Excel أو CSV + قوالب الاستيراد"""
from . import xlsx
from .core import EPS, AppError, audit, create_voucher, find_item_by_code, item_payload, machine_payload, now_ts, num, text
from .db import norm, one

ITEM_COLS = {
    'part_no': ['رقم القطعة', 'رقم الصنف', 'رقم القطعه', 'part_no', 'part no', 'partnumber', 'part number', 'p/n', 'pn', 'رقم'],
    'name': ['اسم الصنف', 'الوصف', 'الاسم', 'اسم القطعة', 'وصف الصنف', 'name', 'description', 'desc'],
    'name_en': ['الاسم بالإنجليزي', 'الوصف بالإنجليزي', 'الاسم الانجليزي', 'name_en', 'english name', 'english'],
    'category': ['الفئة', 'التصنيف', 'المجموعة', 'category', 'group'],
    'unit': ['الوحدة', 'وحدة القياس', 'unit', 'uom'],
    'location': ['الموقع', 'موقع التخزين', 'المكان', 'مكان التخزين', 'الرف', 'location', 'bin', 'bin location', 'shelf'],
    'brand': ['الماركة', 'الشركة الصانعة', 'المصنع', 'brand', 'make'],
    'models': ['الموديلات', 'الموديلات المتوافقة', 'الآليات المتوافقة', 'models', 'model'],
    'alt_part_nos': ['أرقام بديلة', 'الأرقام البديلة', 'رقم بديل', 'alt', 'alternative', 'alt part no', 'replacement', 'replaced by', 'supersession'],
    'where_used': ['where used', 'whereused', 'يستخدم في', 'تستخدم في', 'أين تستخدم'],
    'oem_ref': ['الرقم الأصلي', 'الرقم المرجعي', 'رقم كاتربلر', 'oem', 'oem ref', 'cat no', 'reference'],
    'min_qty': ['حد الطلب', 'حد إعادة الطلب', 'الحد الأدنى', 'min', 'min_qty', 'reorder', 'reorder level'],
    'max_qty': ['الحد الأعلى', 'الحد الاعلى', 'max', 'max_qty'],
    'qty': ['الكمية', 'الرصيد', 'الرصيد الافتتاحي', 'الكمية الافتتاحية', 'qty', 'quantity', 'opening qty', 'stock'],
    'unit_cost': ['التكلفة', 'سعر الوحدة', 'الكلفة', 'تكلفة الوحدة', 'السعر', 'cost', 'unit cost', 'price'],
    'notes': ['ملاحظات', 'notes', 'remarks'],
}
MACHINE_COLS = {
    'code': ['رقم الآلية', 'رقم الالية', 'رمز الآلية', 'الرقم', 'code', 'machine no', 'unit no', 'fleet no'],
    'plate_no': ['رقم اللوحة', 'اللوحة', 'plate', 'plate no'],
    'make': ['الشركة الصانعة', 'الصانع', 'make', 'manufacturer'],
    'fleet': ['المجموعة', 'fleet', 'group'],
    'type': ['النوع', 'نوع الآلية', 'type'],
    'model': ['الموديل', 'model'],
    'serial_no': ['الرقم التسلسلي', 'رقم الشاصي', 'رقم الشصي', 'الشاصي', 'الشصي', 'رقم الهيكل', 'الرقم التسلسلي للآلية', 'serial', 'serial no',
                  's/n', 'sn', 'chassis', 'chassis no', 'chassis s/n', 'machine s/n', 'machine serial', 'pin'],
    'engine_serial': ['رقم المحرك', 'الرقم التسلسلي للمحرك', 'رقم الماتور', 'engine', 'engine s/n', 'engine serial', 'engine no', 'esn'],
    'site': ['الموقع', 'المشروع', 'site', 'project'],
    'year': ['سنة الصنع', 'السنة', 'year'],
    'hour_meter': ['عداد الساعات', 'الساعات', 'hours', 'hour meter', 'smu'],
    'status': ['الحالة', 'status'],
    'notes': ['ملاحظات', 'notes'],
}


def _map_header(rows, colmap, required):
    aliases = {k: [norm(a) for a in v] for k, v in colmap.items()}
    for hi, row in enumerate(rows[:15]):
        cells = [norm(c) for c in row]
        mapping = {}
        for key, al in aliases.items():
            for i, c in enumerate(cells):
                if c and c in al and i not in mapping.values():
                    mapping[key] = i
                    break
        if all(r in mapping for r in required):
            return hi, mapping
    raise AppError('لم أجد صف العناوين. يجب أن يحتوي الملف على أعمدة: %s'
                   % '، '.join(colmap[r][0] for r in required))


def _val(row, mapping, key):
    i = mapping.get(key)
    if i is None or i >= len(row):
        return ''
    v = row[i]
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return '' if v is None else v


def import_items(conn, user, filename, data, update_existing=True, dry_run=False):
    """dry_run=True (المعاينة): يحسب النتيجة والتحذيرات داخل SAVEPOINT ثم يتراجع عنها كلها، ولا يُنشئ سند الرصيد الافتتاحي."""
    if dry_run:
        conn.execute('SAVEPOINT imp_preview')
        try:
            return _import_items(conn, user, filename, data, update_existing, True)
        finally:
            conn.execute('ROLLBACK TO imp_preview')
            conn.execute('RELEASE imp_preview')
    return _import_items(conn, user, filename, data, update_existing, False)


def _warn_row(n, p, qty=None):
    r = {'row': n, 'part_no': p['part_no'], 'name': p['name']}
    if qty is not None:
        r['qty'] = qty
    return r


def _import_items(conn, user, filename, data, update_existing, dry_run):
    try:
        rows = xlsx.read_table(filename, data)
    except AppError:
        raise
    except Exception as e:
        raise AppError('تعذر قراءة الملف: %s' % e)
    hi, mapping = _map_header(rows, ITEM_COLS, ['part_no', 'name'])
    created = updated = skipped = 0
    errors, opening = [], []
    # تحذيرات المعاينة بالترتيب: كمية بتكلفة صفر، ثم بلا موقع، ثم بلا حد طلب
    warn = {'unpriced': [], 'no_loc': [], 'no_min': []}
    for n, row in enumerate(rows[hi + 1:], hi + 2):
        part_no = text(_val(row, mapping, 'part_no'), 60)
        if not part_no:
            if any(text(c) for c in row):
                skipped += 1
            continue
        rec = {k: _val(row, mapping, k) for k in mapping}
        try:
            existing = find_item_by_code(conn, part_no)
            conn.execute('SAVEPOINT imp')
            try:
                if existing:
                    if update_existing:
                        merged = dict(existing)
                        for k in ('name', 'name_en', 'category', 'unit', 'location', 'brand', 'models', 'alt_part_nos', 'where_used', 'oem_ref',
                                  'min_qty', 'max_qty', 'notes'):
                            if k in rec and text(rec[k]) != '':
                                merged[k] = rec[k]
                        if text(rec.get('category')):
                            merged.pop('category_id', None)
                        p = item_payload(conn, merged)
                        p['part_no'] = existing['part_no']
                        conn.execute('UPDATE items SET %s WHERE id=?' % ','.join('%s=?' % k for k in p), list(p.values()) + [existing['id']])
                        updated += 1
                        final = p
                    else:
                        skipped += 1
                        final = None
                else:
                    p = item_payload(conn, rec)
                    cols = list(p.keys())
                    cur = conn.execute('INSERT INTO items(%s, created_at) VALUES (%s, ?)' % (','.join(cols), ','.join('?' * len(cols))),
                                       [p[c] for c in cols] + [now_ts()])
                    created += 1
                    qty = num(rec.get('qty') or 0, 'الكمية', min_value=0)
                    final = p
                    if qty > EPS:
                        cost = num(rec.get('unit_cost') or 0, 'التكلفة', min_value=0)
                        opening.append({'item_id': cur.lastrowid, 'qty': qty, 'unit_cost': cost})
                        if cost <= EPS:
                            warn['unpriced'].append(_warn_row(n, p, qty))
                if final:
                    if not text(final.get('location')):
                        warn['no_loc'].append(_warn_row(n, final))
                    if float(final.get('min_qty') or 0) <= 0:
                        warn['no_min'].append(_warn_row(n, final))
                conn.execute('RELEASE imp')
            except Exception:
                conn.execute('ROLLBACK TO imp')
                conn.execute('RELEASE imp')
                raise
        except AppError as e:
            errors.append('الصف %d: %s' % (n, e.message))
        except Exception as e:
            errors.append('الصف %d: %s' % (n, e))
    value = 0
    if dry_run:
        return {'preview': True, 'created': created, 'updated': updated, 'skipped': skipped, 'errors': errors[:200],
                'opening_lines': len(opening), 'opening_value': round(sum(o['qty'] * o['unit_cost'] for o in opening), 6),
                'warnings': {k: v[:500] for k, v in warn.items()}, 'warning_counts': {k: len(v) for k, v in warn.items()}}
    if opening:
        v = create_voucher(conn, user, {'type': 'OPEN', 'notes': 'أرصدة افتتاحية من ملف %s' % text(filename, 80),
                                        'lines': opening})
        value = v['total']
    audit(conn, user, 'import', 'items', None, 'جديد %d، محدث %d، أخطاء %d' % (created, updated, len(errors)))
    return {'created': created, 'updated': updated, 'skipped': skipped, 'errors': errors[:200],
            'opening_lines': len(opening), 'opening_value': value}


def import_machines(conn, user, filename, data):
    try:
        rows = xlsx.read_table(filename, data)
    except AppError:
        raise
    except Exception as e:
        raise AppError('تعذر قراءة الملف: %s' % e)
    hi, mapping = _map_header(rows, MACHINE_COLS, ['code'])
    created = updated = 0
    errors = []
    for n, row in enumerate(rows[hi + 1:], hi + 2):
        code = text(_val(row, mapping, 'code'), 40)
        if not code:
            continue
        rec = {k: _val(row, mapping, k) for k in mapping}
        fl = norm(rec.get('fleet'))
        if fl:
            rec['fleet'] = 'support' if ('مسانده' in fl or 'سيار' in fl or 'support' in fl) else ('cost_center' if ('كلفه' in fl or 'cost' in fl) else 'heavy')
        try:
            p = machine_payload(rec)
            ex = one(conn, 'SELECT * FROM machines WHERE code=?', (p['code'],))
            if ex:
                for k in list(p.keys()):
                    if k not in rec or text(rec.get(k)) == '':
                        p[k] = ex[k]
                conn.execute('UPDATE machines SET %s WHERE id=?' % ','.join('%s=?' % k for k in p), list(p.values()) + [ex['id']])
                updated += 1
            else:
                cols = list(p.keys())
                conn.execute('INSERT INTO machines(%s, created_at) VALUES (%s, ?)' % (','.join(cols), ','.join('?' * len(cols))),
                             [p[c] for c in cols] + [now_ts()])
                created += 1
        except AppError as e:
            errors.append('الصف %d: %s' % (n, e.message))
    audit(conn, user, 'import', 'machines', None, 'جديد %d، محدث %d' % (created, updated))
    return {'created': created, 'updated': updated, 'skipped': 0, 'errors': errors[:200]}


def template(kind):
    if kind == 'machines':
        cols = ['رقم الآلية', 'المجموعة', 'النوع', 'الشركة الصانعة', 'الموديل', 'رقم اللوحة', 'الرقم التسلسلي', 'الموقع', 'سنة الصنع',
                'عداد الساعات', 'الحالة', 'ملاحظات']
        rows = [['777D-01', 'ثقيلة', 'شاحنة قلاب', 'Caterpillar', '777D', '', 'AGC00123', 'خام 14', 2008, 38500, 'عاملة', ''],
                ['MB-01', 'مساندة', 'شاحنة نقل', 'Mercedes-Benz', 'Actros 3340', '10-23456', '', 'خام 14', 2015, 412000, 'عاملة', 'العداد بالكيلومتر']]
        title = 'قالب استيراد الآليات'
    else:
        cols = ['رقم القطعة', 'اسم الصنف', 'الاسم بالإنجليزي', 'الفئة', 'الوحدة', 'الموقع', 'الماركة', 'الرقم الأصلي', 'الموديلات',
                'أرقام بديلة', 'حد الطلب', 'الحد الأعلى', 'الكمية', 'التكلفة', 'ملاحظات']
        rows = [['1R-0750', 'فلتر ديزل', 'Fuel Filter', 'فلاتر', 'حبة', 'A-01-01', 'Caterpillar', '', '777D, D9R', '', 20, 60, 35, 18.5, ''],
                ['FF5052', 'فلتر ديزل (بديل)', 'Fuel Filter', 'فلاتر', 'حبة', 'A-01-06', 'Fleetguard', '1R-0750', '777D, D9R', '', 0, 0, 10, 12.4,
                 'بديل للرقم الأصلي 1R-0750']]
        title = 'قالب استيراد الأصناف — الكمية والتكلفة تُدخلان كرصيد افتتاحي للأصناف الجديدة فقط'
    return xlsx.build([{'name': 'البيانات', 'title': title, 'columns': [{'label': c} for c in cols], 'rows': rows}])
