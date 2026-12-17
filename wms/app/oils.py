"""الزيوت والشحوم والسوائل (1.1.0)

التدفق: المستودع (جرد + فواتير + FIFO) ← صرف «برميل» لنقطة تزويد (سند إخراج مرتبط بالنقطة)
        ← صرف «لتر» على الآلية/الحجرة من النموذج اليومي ← زيت عادم تقديري (خزان أسود / غير أسود لكل خام)
- أنواع السوائل والنقاط وحجرات كل موديل يعرّفها المستخدمون (لا شيء ثابت في الكود)
- رصيد النقطة دفتري: البراميل المستلمة × السعة − اللترات المسجّلة على الآليات
- كلفة اللتر = كلفة البراميل التي استلمتها النقطة (من فواتيرها، FIFO) ÷ لتراتها، وتُحمَّل على الآلية
- الشحم وما شابهه (track_liters=0) يُتابع بالبرميل للنقطة فقط
"""
import datetime
import math

from .core import (AppError, EPS, audit, create_voucher, int_or_none, need, now_ts, num, r6, req_text, text, today, valid_date)
from .db import all_rows, norm, one, scalar

CATEGORIES = {'engine': 'زيت محرك', 'hydraulic': 'زيت هيدروليك', 'transmission': 'زيت ناقل الحركة / الجير', 'final_drive': 'زيت البكس والجناب',
              'gear': 'زيت تروس', 'coolant': 'سائل تبريد', 'grease': 'شحم', 'other': 'أخرى'}
TANKS = {'black': 'الخزان الأسود (زيت محرك محروق)', 'clear': 'الخزان غير الأسود (هيدروليك، جير، بكس…)', 'none': 'لا يُحسب عادم'}
KINDS = {'change': 'غيار دوري', 'repair': 'إصلاح عطل', 'flush': 'فلاشنغ', 'topup': 'تزويد / إضافة'}
DRAINS = ('change', 'repair', 'flush')          # الأنواع التي ينتج عنها زيت عادم
POINT_KINDS = {'truck': 'سيارة صيانة متحركة', 'unit': 'وحدة صيانة'}
TOPUP_REASONS = ['تسريب', 'بربيش', 'عطل', 'صيانة', 'نقص طبيعي', 'أخرى']
READ = ('wo_view', 'wo_manage', 'machines_view', 'machines_manage', 'reports', 'issue_create')
EDIT = ('wo_manage', 'machines_manage')
SETUP = ('maint_settings',)

SCHEMA = """
CREATE TABLE IF NOT EXISTS fluids (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, category TEXT NOT NULL DEFAULT 'other',
  item_id INTEGER REFERENCES items(id), pack_liters REAL NOT NULL DEFAULT 209, track_liters INTEGER NOT NULL DEFAULT 1,
  waste_tank TEXT NOT NULL DEFAULT 'clear', active INTEGER NOT NULL DEFAULT 1, sort INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS lube_points (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, kind TEXT NOT NULL DEFAULT 'truck', site TEXT NOT NULL DEFAULT '',
  active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS model_compartments (
  id INTEGER PRIMARY KEY AUTOINCREMENT, model TEXT NOT NULL, compartment TEXT NOT NULL, fluid_id INTEGER NOT NULL REFERENCES fluids(id),
  capacity_l REAL NOT NULL DEFAULT 0, interval_h INTEGER, sort INTEGER NOT NULL DEFAULT 0, UNIQUE(model, compartment));
CREATE TABLE IF NOT EXISTS machine_compartments (
  id INTEGER PRIMARY KEY AUTOINCREMENT, machine_id INTEGER NOT NULL REFERENCES machines(id), compartment TEXT NOT NULL,
  fluid_id INTEGER NOT NULL REFERENCES fluids(id), capacity_l REAL NOT NULL DEFAULT 0, interval_h INTEGER, sort INTEGER NOT NULL DEFAULT 0,
  UNIQUE(machine_id, compartment));
CREATE TABLE IF NOT EXISTS lube_entries (
  id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT NOT NULL, point_id INTEGER REFERENCES lube_points(id),
  machine_id INTEGER NOT NULL REFERENCES machines(id), hour_meter REAL, compartment TEXT NOT NULL DEFAULT '',
  fluid_id INTEGER NOT NULL REFERENCES fluids(id), liters REAL NOT NULL, kind TEXT NOT NULL DEFAULT 'topup', reason TEXT NOT NULL DEFAULT '',
  waste_liters REAL NOT NULL DEFAULT 0, cost REAL NOT NULL DEFAULT 0, pm_service_id INTEGER, notes TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'active', cancel_reason TEXT NOT NULL DEFAULT '', user_id INTEGER, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_le_date ON lube_entries(date);
CREATE INDEX IF NOT EXISTS ix_le_m ON lube_entries(machine_id, compartment);
CREATE INDEX IF NOT EXISTS ix_le_p ON lube_entries(point_id, date);
CREATE TABLE IF NOT EXISTS waste_tanks (
  site TEXT NOT NULL, tank TEXT NOT NULL, capacity_l REAL NOT NULL DEFAULT 0, PRIMARY KEY(site, tank));
CREATE TABLE IF NOT EXISTS waste_pickups (
  id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT NOT NULL, site TEXT NOT NULL, tank TEXT NOT NULL, liters REAL, weight_kg REAL,
  liters_eff REAL NOT NULL DEFAULT 0, full_empty INTEGER NOT NULL DEFAULT 1, est_before REAL NOT NULL DEFAULT 0, party TEXT NOT NULL DEFAULT '',
  ref TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'active', cancel_reason TEXT NOT NULL DEFAULT '',
  user_id INTEGER, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_wp ON waste_pickups(site, tank, date);
CREATE TABLE IF NOT EXISTS lube_days (
  point_id INTEGER NOT NULL REFERENCES lube_points(id), date TEXT NOT NULL, user_id INTEGER, created_at TEXT NOT NULL,
  PRIMARY KEY(point_id, date));
"""
SEED_FLUIDS = [('زيت 40', 'engine', 'black'), ('زيت 10', 'hydraulic', 'clear'), ('زيت 30', 'transmission', 'clear'),
               ('زيت 50', 'final_drive', 'clear'), ('زيت 220', 'gear', 'clear'), ('ELC', 'coolant', 'none'), ('شحم', 'grease', 'none')]
SEED_POINTS = [('سيارة الصيانة المتحركة — خام 14', 'truck', 'خام 14'), ('وحدة صيانة خام 14', 'unit', 'خام 14'),
               ('سيارة الصيانة المتحركة — خام 46', 'truck', 'خام 46'), ('وحدة صيانة خام 46', 'unit', 'خام 46')]
SETTINGS = {'oil_waste_loss_pct': '10', 'oil_reason_liters': '20', 'oil_abnormal_factor': '2', 'oil_waste_density': '0.9'}
WASTE_TANKS = {'black': 'زيت محرك محروق (الخزان الأسود)', 'clear': 'زيت عادم غير أسود'}


def setup(conn):
    conn.executescript(SCHEMA)
    cols = [r['name'] for r in all_rows(conn, "SELECT name FROM pragma_table_info('vouchers')")]
    if 'lube_point_id' not in cols:
        conn.execute('ALTER TABLE vouchers ADD COLUMN lube_point_id INTEGER REFERENCES lube_points(id)')
    if not scalar(conn, 'SELECT COUNT(*) FROM fluids'):
        for i, (n, c, t) in enumerate(SEED_FLUIDS):
            conn.execute('INSERT INTO fluids(name, category, waste_tank, track_liters, sort) VALUES (?,?,?,?,?)', (n, c, t, 0 if c == 'grease' else 1, i))
    if not scalar(conn, 'SELECT COUNT(*) FROM lube_points'):
        for n, k, s in SEED_POINTS:
            conn.execute('INSERT INTO lube_points(name, kind, site) VALUES (?,?,?)', (n, k, s))
    for k, v in SETTINGS.items():
        conn.execute('INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)', (k, v))


def _setting(conn, key):
    try:
        return float(scalar(conn, 'SELECT value FROM settings WHERE key=?', (key,)) or SETTINGS[key])
    except (TypeError, ValueError):
        return float(SETTINGS[key])


def _d(s):
    return datetime.date.fromisoformat(s)


# ================================================================ الإعدادات: السوائل والنقاط والحجرات
def list_fluids(conn, active_only=False):
    rows = all_rows(conn, 'SELECT f.*, i.part_no, i.name AS item_name, i.unit AS item_unit, i.qty AS stock_qty, i.avg_cost AS item_cost '
                          'FROM fluids f LEFT JOIN items i ON i.id=f.item_id %s ORDER BY f.sort, f.name' % ('WHERE f.active=1' if active_only else ''))
    for r in rows:
        r['category_label'] = CATEGORIES.get(r['category'], r['category'])
        r['tank_label'] = TANKS.get(r['waste_tank'], '')
        r['stock_liters'] = r6((r['stock_qty'] or 0) * r['pack_liters']) if r['track_liters'] and r['item_id'] else None
    return rows


def save_fluid(conn, user, data, fid=None):
    need(user, *SETUP)
    name = req_text(data.get('name'), 'اسم السائل', 60)
    if one(conn, 'SELECT id FROM fluids WHERE name=? AND id<>?', (name, fid or 0)):
        raise AppError('السائل «%s» موجود مسبقاً' % name)
    cat = data.get('category') if data.get('category') in CATEGORIES else 'other'
    tank = data.get('waste_tank') if data.get('waste_tank') in TANKS else 'clear'
    item_id = int_or_none(data.get('item_id'))
    pn = text(data.get('part_no'), 60)
    if pn and not item_id:
        it = one(conn, 'SELECT id FROM items WHERE norm(part_no)=? OR norm(alt_part_nos) LIKE ?', (norm(pn), '%' + norm(pn) + '%'))
        if not it:
            raise AppError('لا يوجد صنف برقم %s في المستودع — أضفه أولاً' % pn)
        item_id = it['id']
    if item_id and not one(conn, 'SELECT id FROM items WHERE id=?', (item_id,)):
        raise AppError('الصنف المرتبط غير موجود')
    pack = num(data.get('pack_liters') or 209, 'سعة العبوة (لتر)', min_value=0.1)
    track = 0 if str(data.get('track_liters')) in ('0', 'false', 'False') else 1
    active = 0 if str(data.get('active', 1)) in ('0', 'false', 'False') else 1
    vals = (name, cat, item_id, pack, track, tank, active, int(num(data.get('sort') or 0, 'الترتيب')))
    if fid:
        conn.execute('UPDATE fluids SET name=?, category=?, item_id=?, pack_liters=?, track_liters=?, waste_tank=?, active=?, sort=? WHERE id=?', vals + (fid,))
    else:
        fid = conn.execute('INSERT INTO fluids(name, category, item_id, pack_liters, track_liters, waste_tank, active, sort) VALUES (?,?,?,?,?,?,?,?)',
                           vals).lastrowid
    audit(conn, user, 'update', 'fluid', fid, name)
    return {'id': fid}


def list_points(conn, active_only=False):
    rows = all_rows(conn, 'SELECT * FROM lube_points %s ORDER BY site, kind DESC, name' % ('WHERE active=1' if active_only else ''))
    for r in rows:
        r['kind_label'] = POINT_KINDS.get(r['kind'], r['kind'])
    return rows


def save_point(conn, user, data, pid=None):
    need(user, *SETUP)
    name = req_text(data.get('name'), 'اسم النقطة', 80)
    if one(conn, 'SELECT id FROM lube_points WHERE name=? AND id<>?', (name, pid or 0)):
        raise AppError('النقطة «%s» موجودة مسبقاً' % name)
    kind = data.get('kind') if data.get('kind') in POINT_KINDS else 'truck'
    active = 0 if str(data.get('active', 1)) in ('0', 'false', 'False') else 1
    if pid:
        conn.execute('UPDATE lube_points SET name=?, kind=?, site=?, active=? WHERE id=?', (name, kind, text(data.get('site'), 60), active, pid))
    else:
        pid = conn.execute('INSERT INTO lube_points(name, kind, site, active) VALUES (?,?,?,?)', (name, kind, text(data.get('site'), 60), active)).lastrowid
    audit(conn, user, 'update', 'lube_point', pid, name)
    return {'id': pid}


def models(conn):
    return [r['model'] for r in all_rows(conn, "SELECT DISTINCT model FROM machines WHERE active=1 AND model<>'' "
                                               "UNION SELECT DISTINCT model FROM model_compartments ORDER BY 1")]


def list_specs(conn, model=None):
    w, p = ('WHERE c.model=?', (model.upper(),)) if model else ('', ())
    return all_rows(conn, 'SELECT c.*, f.name AS fluid, f.category, f.waste_tank FROM model_compartments c JOIN fluids f ON f.id=c.fluid_id '
                          '%s ORDER BY c.model, c.sort, c.id' % w, p)


def save_specs(conn, user, model, rows):
    """يستبدل حجرات موديل كاملة: [{compartment, fluid_id, capacity_l, interval_h}]"""
    need(user, *SETUP)
    model = req_text(model, 'الموديل', 60).upper()
    conn.execute('DELETE FROM model_compartments WHERE model=?', (model,))
    seen = set()
    for i, r in enumerate(rows or []):
        comp = text(r.get('compartment'), 60)
        fid = int_or_none(r.get('fluid_id'))
        if not comp and not fid:
            continue
        if not comp or not fid:
            raise AppError('السطر %d: الحجرة ونوع السائل مطلوبان' % (i + 1))
        if comp in seen:
            raise AppError('الحجرة «%s» مكررة' % comp)
        seen.add(comp)
        if not one(conn, 'SELECT id FROM fluids WHERE id=?', (fid,)):
            raise AppError('نوع السائل غير موجود')
        iv = r.get('interval_h')
        iv = int(num(iv, 'فترة الغيار', min_value=1)) if iv not in (None, '', 0, '0') else None
        conn.execute('INSERT INTO model_compartments(model, compartment, fluid_id, capacity_l, interval_h, sort) VALUES (?,?,?,?,?,?)',
                     (model, comp, fid, num(r.get('capacity_l') or 0, 'السعة (لتر)', min_value=0), iv, i))
    audit(conn, user, 'update', 'oil_specs', None, 'حجرات الموديل %s (%d)' % (model, len(seen)))
    return {'model': model, 'count': len(seen)}


def copy_specs(conn, user, src, targets):
    need(user, *SETUP)
    rows = list_specs(conn, src)
    if not rows:
        raise AppError('لا توجد حجرات للموديل %s' % src)
    for t in targets or []:
        if text(t).upper() and text(t).upper() != src.upper():
            save_specs(conn, user, t, rows)
    return {'copied': len(targets or [])}


def machine_extra_specs(conn, mid):
    """الحجرات الإضافية لآلية بعينها (غير موجودة في بقية آليات الموديل)"""
    return all_rows(conn, 'SELECT c.*, f.name AS fluid, f.category, f.waste_tank, 1 AS extra FROM machine_compartments c '
                          'JOIN fluids f ON f.id=c.fluid_id WHERE c.machine_id=? ORDER BY c.sort, c.id', (mid,))


def machine_specs(conn, mid):
    """حجرات الآلية = حجرات موديلها + حجراتها الإضافية"""
    m = one(conn, 'SELECT model FROM machines WHERE id=?', (mid,))
    base = list_specs(conn, m['model']) if m and m['model'] else []
    names = {b['compartment'] for b in base}
    return base + [x for x in machine_extra_specs(conn, mid) if x['compartment'] not in names]


def machine_spec(conn, mid, comp):
    """مواصفة حجرة واحدة للآلية (من الموديل أو الإضافية)"""
    return next((s for s in machine_specs(conn, mid) if s['compartment'] == comp), None) if comp else None


def save_machine_specs(conn, user, mid, rows):
    """يستبدل الحجرات الإضافية لآلية: [{compartment, fluid_id, capacity_l, interval_h}]"""
    need(user, *SETUP)
    m = one(conn, 'SELECT id, code, model FROM machines WHERE id=?', (int_or_none(mid),))
    if not m:
        raise AppError('الآلية غير موجودة', 404)
    model_names = {s['compartment'] for s in list_specs(conn, m['model'])} if m['model'] else set()
    conn.execute('DELETE FROM machine_compartments WHERE machine_id=?', (m['id'],))
    seen = set()
    for i, r in enumerate(rows or []):
        comp = text(r.get('compartment'), 60)
        fid = int_or_none(r.get('fluid_id'))
        if not comp and not fid:
            continue
        if not comp or not fid:
            raise AppError('السطر %d: الحجرة ونوع السائل مطلوبان' % (i + 1))
        if comp in seen:
            raise AppError('الحجرة «%s» مكررة' % comp)
        if comp in model_names:
            raise AppError('الحجرة «%s» موجودة في حجرات الموديل %s' % (comp, m['model']))
        seen.add(comp)
        if not one(conn, 'SELECT id FROM fluids WHERE id=?', (fid,)):
            raise AppError('نوع السائل غير موجود')
        iv = r.get('interval_h')
        iv = int(num(iv, 'فترة الغيار', min_value=1)) if iv not in (None, '', 0, '0') else None
        conn.execute('INSERT INTO machine_compartments(machine_id, compartment, fluid_id, capacity_l, interval_h, sort) VALUES (?,?,?,?,?,?)',
                     (m['id'], comp, fid, num(r.get('capacity_l') or 0, 'السعة (لتر)', min_value=0), iv, i))
    audit(conn, user, 'update', 'oil_specs', m['id'], 'حجرات إضافية للآلية %s (%d)' % (m['code'], len(seen)))
    return {'machine_id': m['id'], 'count': len(seen)}


# ================================================================ صرف البراميل من المستودع للنقطة
def issue_to_point(conn, user, data):
    need(user, 'issue_create')
    pid = int_or_none(data.get('point_id'))
    pt = one(conn, 'SELECT * FROM lube_points WHERE id=? AND active=1', (pid,))
    if not pt:
        raise AppError('اختر نقطة التزويد')
    lines = []
    for ln in data.get('lines') or []:
        f = one(conn, 'SELECT * FROM fluids WHERE id=?', (int_or_none(ln.get('fluid_id')),))
        q = num(ln.get('qty') or 0, 'عدد العبوات', min_value=0)
        if not f or q <= EPS:
            continue
        if not f['item_id']:
            raise AppError('السائل «%s» غير مربوط بصنف في المستودع — اربطه من إعداد الزيوت' % f['name'])
        lines.append({'item_id': f['item_id'], 'qty': q, 'notes': f['name']})
    if not lines:
        raise AppError('أضف عبوة واحدة على الأقل')
    v = create_voucher(conn, user, {'type': 'OUT', 'date': data.get('date') or today(), 'time': data.get('time'), 'lube_point_id': pid,
                                    'receiver_name': text(data.get('receiver_name'), 120) or pt['name'], 'site': pt['site'],
                                    'reason': 'صرف زيوت لنقطة التزويد', 'notes': text(data.get('notes'), 300), 'lines': lines})
    return v


def liter_cost(conn, point_id, fluid):
    """كلفة اللتر في النقطة = كلفة البراميل التي استلمتها (FIFO من فواتيرها) ÷ لتراتها"""
    if not fluid['item_id']:
        return 0.0
    r = one(conn, "SELECT COALESCE(SUM(vl.total),0) AS t, COALESCE(SUM(vl.qty),0) AS q FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id "
                  "WHERE v.type='OUT' AND v.status='posted' AND v.lube_point_id=? AND vl.item_id=?", (point_id, fluid['item_id']))
    if r and r['q'] > EPS:
        return r['t'] / (r['q'] * fluid['pack_liters'])
    c = scalar(conn, 'SELECT avg_cost FROM items WHERE id=?', (fluid['item_id'],)) or 0
    return c / fluid['pack_liters']


# ================================================================ النموذج اليومي
def save_entries(conn, user, data, internal=False):
    if not internal:
        need(user, *EDIT)
    from . import pm
    pid = int_or_none(data.get('point_id'))
    pt = one(conn, 'SELECT * FROM lube_points WHERE id=?', (pid,))
    if not pt:
        raise AppError('اختر نقطة التزويد')
    date = valid_date(data.get('date') or today(), 'التاريخ')
    if date > today():
        raise AppError('لا يمكن الإدخال بتاريخ مستقبلي')
    lim = _setting(conn, 'oil_reason_liters')
    rows, errors = [], []
    for i, r in enumerate(data.get('rows') or [], 1):
        mid = int_or_none(r.get('machine_id'))
        if not mid and not r.get('liters'):
            continue
        try:
            m = one(conn, 'SELECT id, code, model, hour_meter FROM machines WHERE id=?', (mid,))
            if not m:
                raise AppError('اختر الآلية')
            f = one(conn, 'SELECT * FROM fluids WHERE id=?', (int_or_none(r.get('fluid_id')),))
            if not f:
                raise AppError('اختر نوع السائل')
            if not f['track_liters']:
                raise AppError('«%s» يُتابع بالبرميل للنقطة فقط ولا يُسجَّل على الآليات' % f['name'])
            liters = num(r.get('liters'), 'اللترات', min_value=0)
            if liters <= EPS:
                raise AppError('اللترات مطلوبة')
            kind = r.get('kind') if r.get('kind') in KINDS else 'topup'
            reason = text(r.get('reason'), 120)
            if kind == 'topup' and liters >= lim and not reason:
                raise AppError('تزويد %s لتر أو أكثر يحتاج سبباً (تسريب، بربيش، عطل…)' % ('%g' % lim))
            comp = text(r.get('compartment'), 60)
            spec = machine_spec(conn, m['id'], comp)
            if spec and spec['fluid_id'] != f['id'] and str(r.get('confirm_type')) not in ('1', 'true', 'True'):
                fn = scalar(conn, 'SELECT name FROM fluids WHERE id=?', (spec['fluid_id'],))
                raise AppError('حجرة «%s» في %s تأخذ «%s» وليس «%s» — صحّح النوع أو أكّد' % (comp, m['code'], fn, f['name']))
            hm = num(r.get('hour_meter'), 'العداد', allow_none=True, min_value=0) if r.get('hour_meter') not in (None, '') else None
            waste = r.get('waste_liters')
            waste = (num(waste, 'الكمية العادمة', min_value=0) if waste not in (None, '') else liters) if kind in DRAINS and f['waste_tank'] != 'none' else 0
            rows.append((m, f, liters, kind, reason, comp, hm, waste, text(r.get('notes'), 200)))
        except AppError as e:
            errors.append('السطر %d: %s' % (i, e.message))
    if errors:
        raise AppError('\n'.join(errors[:20]))
    if not rows:
        raise AppError('لا توجد أسطر — أو اضغط «لا يوجد تزويد اليوم»')
    if str(data.get('confirm_dup')) not in ('1', 'true', 'True'):
        dups = []
        for m, f, liters, kind, reason, comp, hm, waste, notes in rows:
            if one(conn, "SELECT id FROM lube_entries WHERE status='active' AND date=? AND point_id=? AND machine_id=? AND fluid_id=? "
                         "AND kind=? AND compartment=? AND hour_meter IS ? AND ABS(liters-?)<1e-6", (date, pid, m['id'], f['id'], kind, comp, hm, liters)):
                dups.append('%s — %s — %s لتر' % (m['code'], f['name'], '%g' % liters))
        if dups:
            raise AppError('يوجد سطر مطابق محفوظ مسبقاً لنفس اليوم والنقطة: %s' % '، '.join(dups[:10]), 409, 'dup_entry')
    ids = []
    for m, f, liters, kind, reason, comp, hm, waste, notes in rows:
        cost = r6(liters * liter_cost(conn, pid, f))
        ids.append(conn.execute('INSERT INTO lube_entries(date, point_id, machine_id, hour_meter, compartment, fluid_id, liters, kind, reason, '
                                'waste_liters, cost, notes, user_id, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                                (date, pid, m['id'], hm, comp, f['id'], liters, kind, reason, waste, cost, notes, user['id'], now_ts())).lastrowid)
        if hm and hm > (m['hour_meter'] or 0):
            pm.add_reading(conn, user, m['id'], hm, date, 'oil', 'نموذج الزيوت')
    conn.execute('DELETE FROM lube_days WHERE point_id=? AND date=?', (pid, date))
    audit(conn, user, 'create', 'lube', None, '%s — %s: %d سطر' % (pt['name'], date, len(ids)))
    return {'saved': len(ids), 'ids': ids}


def mark_none(conn, user, data):
    need(user, *EDIT)
    pid = int_or_none(data.get('point_id'))
    if not one(conn, 'SELECT id FROM lube_points WHERE id=?', (pid,)):
        raise AppError('اختر نقطة التزويد')
    date = valid_date(data.get('date') or today(), 'التاريخ')
    conn.execute('INSERT OR REPLACE INTO lube_days(point_id, date, user_id, created_at) VALUES (?,?,?,?)', (pid, date, user['id'], now_ts()))
    return {'ok': True}


def cancel_entry(conn, user, eid, reason):
    need(user, *EDIT)
    e = one(conn, "SELECT * FROM lube_entries WHERE id=? AND status='active'", (eid,))
    if not e:
        raise AppError('السطر غير موجود أو ملغى', 404)
    conn.execute("UPDATE lube_entries SET status='cancelled', cancel_reason=? WHERE id=?", (req_text(reason, 'سبب الإلغاء', 200), eid))
    audit(conn, user, 'cancel', 'lube', eid, reason)
    return {'id': eid}


def list_entries(conn, q):
    w, p = ["e.status='active'"], []
    for k, col in (('point_id', 'e.point_id'), ('machine_id', 'e.machine_id'), ('fluid_id', 'e.fluid_id')):
        if int_or_none(q.get(k)):
            w.append('%s=?' % col)
            p.append(int(q.get(k)))
    if q.get('from'):
        w.append('e.date>=?')
        p.append(q['from'])
    if q.get('to'):
        w.append('e.date<=?')
        p.append(q['to'])
    if q.get('kind') in KINDS:
        w.append('e.kind=?')
        p.append(q['kind'])
    rows = all_rows(conn, 'SELECT e.*, m.code AS machine_code, m.model, f.name AS fluid, pt.name AS point, u.full_name AS by_user '
                          'FROM lube_entries e JOIN machines m ON m.id=e.machine_id JOIN fluids f ON f.id=e.fluid_id '
                          'LEFT JOIN lube_points pt ON pt.id=e.point_id LEFT JOIN users u ON u.id=e.user_id '
                          'WHERE %s ORDER BY e.date DESC, e.id DESC LIMIT ?' % ' AND '.join(w), p + [min(int(q.get('limit') or 2000), 20000)])
    for r in rows:
        r['kind_label'] = KINDS.get(r['kind'], r['kind'])
    return rows


def day_sheet(conn, pid, date):
    pt = one(conn, 'SELECT * FROM lube_points WHERE id=?', (pid,))
    if not pt:
        raise AppError('النقطة غير موجودة', 404)
    return {'point': pt, 'date': date, 'entries': list_entries(conn, {'point_id': pid, 'from': date, 'to': date}),
            'none_marked': bool(one(conn, 'SELECT 1 FROM lube_days WHERE point_id=? AND date=?', (pid, date)))}


# ================================================================ الأرصدة والتقارير
def _period(q):
    t = q.get('to') or today()
    f = q.get('from') or t[:8] + '01'
    return f, t


def point_balances(conn, f=None, t=None):
    """لكل نقطة ولكل سائل: أول المدة + المستلم − المصروف = آخر المدة (لتر وبرميل)"""
    t = t or today()
    f = f or '0000-01-01'
    fluids = list_fluids(conn)
    out = []
    for pt in list_points(conn):
        rows = []
        for fl in fluids:
            pack = fl['pack_liters'] or 209
            rec = lambda a, b: (scalar(conn, "SELECT COALESCE(SUM(vl.qty),0) FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id "  # noqa: E731
                                             "WHERE v.type='OUT' AND v.status='posted' AND v.lube_point_id=? AND vl.item_id=? AND v.date>=? AND v.date<=?",
                                       (pt['id'], fl['item_id'], a, b)) or 0) if fl['item_id'] else 0
            dis = lambda a, b: scalar(conn, "SELECT COALESCE(SUM(liters),0) FROM lube_entries WHERE status='active' AND point_id=? AND fluid_id=? "  # noqa: E731
                                            "AND date>=? AND date<=?", (pt['id'], fl['id'], a, b)) or 0
            prev = (_d(f) - datetime.timedelta(days=1)).isoformat() if f > '0000-01-01' else None
            ob = rec('0000-01-01', prev) if prev else 0
            od = dis('0000-01-01', prev) if prev else 0
            pb, pd_ = rec(f, t), dis(f, t)
            if not (ob or pb or od or pd_):
                continue
            if fl['track_liters']:
                opening = ob * pack - od
                closing = opening + pb * pack - pd_
                rows.append({'fluid_id': fl['id'], 'fluid': fl['name'], 'track': 1, 'pack': pack, 'opening_l': r6(opening),
                             'received_barrels': r6(pb), 'received_l': r6(pb * pack), 'dispensed_l': r6(pd_), 'closing_l': r6(closing),
                             'closing_barrels': r6(closing / pack), 'negative': closing < -EPS})
            else:
                rows.append({'fluid_id': fl['id'], 'fluid': fl['name'], 'track': 0, 'pack': pack, 'received_barrels': r6(pb),
                             'total_barrels': r6(ob + pb)})
        out.append(dict(pt, fluids=rows))
    return out


def summary(conn, q):
    f, t = _period(q)
    days = (_d(t) - _d(f)).days + 1
    fl = list_fluids(conn)
    e = all_rows(conn, "SELECT e.machine_id, m.code, m.type, m.model, m.site, e.fluid_id, e.kind, SUM(e.liters) AS l, SUM(e.cost) AS c, "
                       "SUM(e.waste_liters) AS w FROM lube_entries e JOIN machines m ON m.id=e.machine_id WHERE e.status='active' AND e.date>=? AND e.date<=? "
                       "GROUP BY e.machine_id, e.fluid_id, e.kind", (f, t))
    mach = {}
    for r in e:
        m = mach.setdefault(r['machine_id'], {'machine_id': r['machine_id'], 'code': r['code'], 'type': r['type'], 'model': r['model'],
                                              'site': r['site'], 'by_fluid': {}, 'by_kind': {}, 'liters': 0, 'cost': 0})
        m['by_fluid'][r['fluid_id']] = r6(m['by_fluid'].get(r['fluid_id'], 0) + r['l'])
        m['by_kind'][r['kind']] = r6(m['by_kind'].get(r['kind'], 0) + r['l'])
        m['liters'] = r6(m['liters'] + r['l'])
        m['cost'] = r6(m['cost'] + (r['c'] or 0))
    for m in mach.values():
        hrs = _hours(conn, m['machine_id'], f, t)
        m['hours'] = hrs
        add = m['by_kind'].get('topup', 0)
        m['topup_per100'] = r6(add / hrs * 100) if hrs > 0 else None
    # الزيت العادم التقديري لكل خام ولكل خزان
    loss = _setting(conn, 'oil_waste_loss_pct') / 100
    waste = {}
    for r in all_rows(conn, "SELECT COALESCE(NULLIF(pt.site,''), NULLIF(m.site,''), 'غير محدد') AS site, f.waste_tank AS tank, SUM(e.waste_liters) AS w "
                            "FROM lube_entries e JOIN fluids f ON f.id=e.fluid_id JOIN machines m ON m.id=e.machine_id "
                            "LEFT JOIN lube_points pt ON pt.id=e.point_id WHERE e.status='active' AND e.date>=? AND e.date<=? "
                            "AND f.waste_tank<>'none' GROUP BY 1, 2", (f, t)):
        w = waste.setdefault(r['site'], {'site': r['site'], 'black': 0, 'clear': 0})
        w[r['tank']] = r6((r['w'] or 0) * (1 - loss))
    barrels = all_rows(conn, "SELECT f.id AS fluid_id, f.name AS fluid, pt.name AS point, SUM(vl.qty) AS barrels FROM voucher_lines vl "
                             "JOIN vouchers v ON v.id=vl.voucher_id JOIN lube_points pt ON pt.id=v.lube_point_id JOIN fluids f ON f.item_id=vl.item_id "
                             "WHERE v.type='OUT' AND v.status='posted' AND v.date>=? AND v.date<=? GROUP BY f.id, pt.id ORDER BY f.sort, pt.name", (f, t))
    totals = {x['id']: r6(sum(m['by_fluid'].get(x['id'], 0) for m in mach.values())) for x in fl}
    return {'from': f, 'to': t, 'days': days, 'fluids': [x for x in fl if x['active']], 'points': point_balances(conn, f, t),
            'machines': sorted(mach.values(), key=lambda x: (x['site'] or '', x['code'])), 'totals': totals,
            'cost': r6(sum(m['cost'] for m in mach.values())), 'waste': sorted(waste.values(), key=lambda x: x['site']),
            'waste_loss_pct': loss * 100, 'barrels': barrels, 'abnormal': abnormal(conn), 'missing': missing_forms(conn, days=7)}


def _hours(conn, mid, f, t):
    r = one(conn, "SELECT MIN(h) AS a, MAX(h) AS b FROM (SELECT reading AS h FROM meter_readings WHERE machine_id=? AND date>=? AND date<=? AND reading>0 "
                  "UNION ALL SELECT hour_meter FROM lube_entries WHERE machine_id=? AND date>=? AND date<=? AND hour_meter>0 AND status='active')",
            (mid, f, t, mid, f, t))
    return r6(r['b'] - r['a']) if r and r['a'] is not None and r['b'] is not None and r['b'] > r['a'] else 0


def matrix(conn, q):
    """جدول الآليات × أيام الفترة (لتر)، مع اختيار نوع السائل"""
    f, t = _period(q)
    if (_d(t) - _d(f)).days > 92:
        raise AppError('الفترة القصوى للجدول اليومي 92 يوماً')
    fid = int_or_none(q.get('fluid_id'))
    p = [f, t] + ([fid] if fid else [])
    rows = all_rows(conn, "SELECT e.machine_id, m.code, m.type, COALESCE(NULLIF(m.site,''),'غير محدد') AS site, e.date, SUM(e.liters) AS l, "
                          "GROUP_CONCAT(DISTINCT e.kind) AS kinds FROM lube_entries e JOIN machines m ON m.id=e.machine_id "
                          "WHERE e.status='active' AND e.date>=? AND e.date<=? %s GROUP BY e.machine_id, e.date" % ('AND e.fluid_id=?' if fid else ''), p)
    dates, d = [], _d(f)
    while d <= _d(t):
        dates.append(d.isoformat())
        d += datetime.timedelta(days=1)
    mach = {}
    for r in rows:
        m = mach.setdefault(r['machine_id'], {'machine_id': r['machine_id'], 'code': r['code'], 'type': r['type'], 'site': r['site'], 'days': {}, 'kinds': {}, 'total': 0})
        m['days'][r['date']] = r6(r['l'])
        m['kinds'][r['date']] = r['kinds']
        m['total'] = r6(m['total'] + r['l'])
    ms = sorted(mach.values(), key=lambda x: (x['site'], x['code']))
    day_tot = {dt: r6(sum(m['days'].get(dt, 0) for m in ms)) for dt in dates}
    return {'from': f, 'to': t, 'fluid_id': fid, 'dates': dates, 'machines': ms, 'day_totals': day_tot, 'total': r6(sum(day_tot.values()))}


def machine_oils(conn, mid, f, t):
    """لتقرير كلفة الآلية: الزيوت والسوائل في الفترة"""
    rows = all_rows(conn, "SELECT f.name AS fluid, e.kind, SUM(e.liters) AS liters, SUM(e.cost) AS cost FROM lube_entries e JOIN fluids f ON f.id=e.fluid_id "
                          "WHERE e.status='active' AND e.machine_id=? AND e.date>=? AND e.date<=? GROUP BY f.id, e.kind ORDER BY f.sort", (mid, f or '0000-01-01', t or '9999-12-31'))
    for r in rows:
        r['kind_label'] = KINDS.get(r['kind'], r['kind'])
    return rows


# ================================================================ الرقابة
def abnormal(conn, ref=None):
    """تزويدات غير مبررة: إضافات آخر 30 يوماً لكل 100 ساعة > (المعامل × المعدل السابق 90 يوماً) أو × متوسط آليات الموديل"""
    t = _d(ref or today())
    a, b, c = (t - datetime.timedelta(days=30)).isoformat(), t.isoformat(), (t - datetime.timedelta(days=120)).isoformat()
    factor = _setting(conn, 'oil_abnormal_factor')
    out = []
    cur = all_rows(conn, "SELECT e.machine_id, m.code, m.model, e.compartment, f.name AS fluid, SUM(e.liters) AS l FROM lube_entries e "
                         "JOIN machines m ON m.id=e.machine_id JOIN fluids f ON f.id=e.fluid_id WHERE e.status='active' AND e.kind='topup' "
                         "AND e.date>? AND e.date<=? GROUP BY e.machine_id, e.compartment, e.fluid_id", (a, b))
    rates = {}
    for r in cur:
        h = _hours(conn, r['machine_id'], a, b)
        if h <= 0 or r['l'] < 5:
            continue
        rate = r['l'] / h * 100
        prev_l = scalar(conn, "SELECT COALESCE(SUM(liters),0) FROM lube_entries WHERE status='active' AND kind='topup' AND machine_id=? AND compartment=? "
                              "AND date>? AND date<=?", (r['machine_id'], r['compartment'], c, a)) or 0
        ph = _hours(conn, r['machine_id'], c, a)
        prev = prev_l / ph * 100 if ph > 0 else None
        rates.setdefault((r['model'], r['compartment']), []).append(rate)
        r.update(rate=r6(rate), prev_rate=r6(prev) if prev is not None else None, hours=h)
    for r in cur:
        if 'rate' not in r:
            continue
        peers = [x for x in rates.get((r['model'], r['compartment']), [])]
        avg = (sum(peers) - r['rate']) / (len(peers) - 1) if len(peers) > 1 else None
        why = []
        if r['prev_rate'] and r['rate'] > factor * r['prev_rate']:
            why.append('×%.1f من معدلها السابق' % (r['rate'] / r['prev_rate']))
        if avg and r['rate'] > factor * avg:
            why.append('×%.1f من متوسط %s' % (r['rate'] / avg, r['model']))
        if why:
            out.append({'machine_id': r['machine_id'], 'code': r['code'], 'compartment': r['compartment'], 'fluid': r['fluid'],
                        'liters': r6(r['l']), 'rate': r['rate'], 'prev_rate': r['prev_rate'], 'model_avg': r6(avg) if avg else None, 'why': '، '.join(why)})
    return sorted(out, key=lambda x: -x['rate'])


def missing_forms(conn, date=None, days=1):
    """أيام عمل بلا نموذج زيوت: نقطة عملت آليات خامها (عداد أو صرف) ولا يوجد لها نموذج ولا «لا يوجد تزويد»"""
    end = _d(date or (_d(today()) - datetime.timedelta(days=1)).isoformat())
    out = []
    for pt in list_points(conn, active_only=True):
        for k in range(days):
            d = (end - datetime.timedelta(days=k)).isoformat()
            if one(conn, "SELECT 1 FROM lube_entries WHERE point_id=? AND date=? AND status='active' LIMIT 1", (pt['id'], d)):
                continue
            if one(conn, 'SELECT 1 FROM lube_days WHERE point_id=? AND date=?', (pt['id'], d)):
                continue
            site_cond, sp = ('AND m.site=?', (pt['site'],)) if pt['site'] else ('', ())
            worked = one(conn, "SELECT 1 FROM meter_readings r JOIN machines m ON m.id=r.machine_id WHERE r.date=? %s LIMIT 1" % site_cond, (d,) + sp) or \
                one(conn, "SELECT 1 FROM vouchers v JOIN machines m ON m.id=v.machine_id WHERE v.date=? AND v.status='posted' %s LIMIT 1" % site_cond, (d,) + sp)
            if worked:
                late = (_d(today()) - _d(d)).days
                out.append({'point_id': pt['id'], 'point': pt['name'], 'site': pt['site'], 'date': d, 'late_days': late})
    return out


# ================================================================ الصيانة الوقائية والتوقع
def pm_fluids(conn, mid, level):
    """سوائل مستوى الصيانة: الحجرات التي تقبل فترتها القسمة على المستوى، وتوفرها في المستودع (المرجع الأساسي)"""
    out = []
    for s in machine_specs(conn, mid):
        if not s['interval_h'] or level % s['interval_h'] or s['interval_h'] > level:
            continue
        f = one(conn, 'SELECT f.*, i.qty AS stock_qty FROM fluids f LEFT JOIN items i ON i.id=f.item_id WHERE f.id=?', (s['fluid_id'],))
        stock_l = (f['stock_qty'] or 0) * f['pack_liters'] if f['item_id'] else None
        out.append({'compartment': s['compartment'], 'fluid_id': f['id'], 'fluid': f['name'], 'liters': s['capacity_l'], 'interval_h': s['interval_h'],
                    'stock_liters': r6(stock_l) if stock_l is not None else None,
                    'available': (stock_l or 0) + EPS >= s['capacity_l'] if stock_l is not None else None})
    return out


def record_pm_fluids(conn, user, sid, mid, hm, date, point_id, rows):
    """تسجيل زيوت الصيانة المنجزة كغيار دوري (لا إدخال مزدوج في النموذج اليومي)"""
    rows = [r for r in rows or [] if float(r.get('liters') or 0) > 0]
    if not rows:
        return 0
    if not one(conn, 'SELECT id FROM lube_points WHERE id=?', (int_or_none(point_id),)):
        raise AppError('اختر نقطة التزويد التي صُرفت منها زيوت الصيانة')
    res = save_entries(conn, user, internal=True, data={'point_id': point_id, 'date': date, 'rows': [
        {'machine_id': mid, 'hour_meter': hm, 'compartment': r.get('compartment'), 'fluid_id': r.get('fluid_id'), 'liters': r.get('liters'),
         'kind': 'change', 'waste_liters': r.get('waste_liters'), 'confirm_type': 1} for r in rows]})
    conn.execute('UPDATE lube_entries SET pm_service_id=? WHERE id IN (%s)' % ','.join('?' * len(res['ids'])), [sid] + res['ids'])
    return res['saved']


def forecast(conn, days=30):
    """احتياج الشهر القادم لكل سائل: غيارات الصيانة المتوقعة + متوسط الإضافات والإصلاحات (90 يوماً)، مقابل رصيد المستودع"""
    from . import pm
    t = _d(today())
    since = (t - datetime.timedelta(days=90)).isoformat()
    need_l = {}
    for m in all_rows(conn, "SELECT id, code, model, hour_meter FROM machines WHERE active=1 AND model<>''"):
        rate = pm.usage_rate(conn, m['id'])
        if not rate:
            continue
        ahead = rate * days
        for s in list_specs(conn, m['model']):
            if not s['interval_h'] or not s['capacity_l']:
                continue
            last = scalar(conn, "SELECT MAX(hour_meter) FROM lube_entries WHERE machine_id=? AND compartment=? AND kind='change' AND status='active'",
                          (m['id'], s['compartment']))
            cur = m['hour_meter'] or 0
            nxt = (last + s['interval_h']) if last else (math.floor(cur / s['interval_h']) + 1) * s['interval_h']
            n = 0
            while nxt <= cur + ahead and n < 20:
                n += 1
                nxt += s['interval_h']
            if n:
                need_l[s['fluid_id']] = need_l.get(s['fluid_id'], 0) + n * s['capacity_l']
    for r in all_rows(conn, "SELECT fluid_id, SUM(liters) AS l FROM lube_entries WHERE status='active' AND kind<>'change' AND date>? GROUP BY fluid_id", (since,)):
        need_l[r['fluid_id']] = need_l.get(r['fluid_id'], 0) + r['l'] * days / 90
    out = []
    for f in list_fluids(conn, active_only=True):
        pack = f['pack_liters'] or 209
        if f['track_liters']:
            liters = need_l.get(f['id'], 0)
            barrels = math.ceil(liters / pack - 1e-9) if liters > EPS else 0
        else:
            used = scalar(conn, "SELECT COALESCE(SUM(vl.qty),0) FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id "
                                "WHERE v.type='OUT' AND v.status='posted' AND v.lube_point_id IS NOT NULL AND vl.item_id=? AND v.date>?",
                          (f['item_id'], since)) if f['item_id'] else 0
            liters, barrels = None, math.ceil((used or 0) * days / 90 - 1e-9)
        stock = f['stock_qty'] or 0 if f['item_id'] else 0
        short = max(0, barrels - stock)
        if barrels or short:
            out.append({'fluid_id': f['id'], 'fluid': f['name'], 'item_id': f['item_id'], 'part_no': f['part_no'], 'need_liters': r6(liters) if liters is not None else None,
                        'need_barrels': barrels, 'stock_barrels': r6(stock), 'short_barrels': short, 'linked': bool(f['item_id'])})
    return {'days': days, 'rows': out, 'shortages': [r for r in out if r['short_barrels'] > 0]}


# ================================================================ Excel
def export_xlsx(conn, q):
    from . import xlsx
    from .core import get_settings
    s = get_settings(conn)
    head = ' — '.join(x for x in (s.get('company_name'), s.get('project_name')) if x)
    mx = matrix(conn, q)
    sm = summary(conn, q)
    fl = sm['fluids']
    fname = next((f['name'] for f in fl if f['id'] == mx['fluid_id']), 'كل الأنواع')
    sub = [head, 'الفترة: %s إلى %s — %s' % (mx['from'], mx['to'], fname)]
    col = lambda l, t='text': {'label': l, 'type': t}  # noqa: E731
    sheets = [{'name': 'يومي', 'title': 'الزيوت اليومية باللتر — كل الآليات', 'subtitle': sub,
               'columns': [col('الخام'), col('الآلية'), col('النوع')] + [col(d[8:] + '/' + d[5:7], 'number') for d in mx['dates']] + [col('المجموع', 'number')],
               'rows': [[m['site'], m['code'], m['type']] + [m['days'].get(d) or None for d in mx['dates']] + [m['total']] for m in mx['machines']],
               'footer': ['', 'المجموع اليومي', ''] + [mx['day_totals'][d] or None for d in mx['dates']] + [mx['total']]}]
    tracked = [f for f in fl if f['track_liters']]
    sheets.append({'name': 'خلاصة الآليات', 'title': 'خلاصة كل آلية حسب نوع السائل (لتر)', 'subtitle': sub,
                   'columns': [col('الخام'), col('الآلية'), col('النوع')] + [col(f['name'], 'number') for f in tracked] +
                              [col('المجموع', 'number'), col('إضافات لكل 100 ساعة', 'number'), col('الكلفة', 'money')],
                   'rows': [[m['site'], m['code'], m['type']] + [m['by_fluid'].get(f['id']) or None for f in tracked] +
                            [m['liters'], m['topup_per100'], m['cost']] for m in sm['machines']],
                   'footer': ['', 'المجموع', ''] + [sm['totals'].get(f['id']) or None for f in tracked] + [r6(sum(m['liters'] for m in sm['machines'])), None, sm['cost']]})
    prow = []
    for p in sm['points']:
        for r in p['fluids']:
            if r['track']:
                prow.append([p['name'], r['fluid'], r['opening_l'], r['received_barrels'], r['received_l'], r['dispensed_l'], r['closing_l'], r['closing_barrels']])
            else:
                prow.append([p['name'], r['fluid'], None, r['received_barrels'], None, None, None, None])
    sheets.append({'name': 'أرصدة النقاط', 'title': 'أرصدة نقاط التزويد (دفتري)', 'subtitle': sub,
                   'columns': [col('النقطة'), col('السائل'), col('أول المدة (لتر)', 'number'), col('مستلم (برميل)', 'number'), col('مستلم (لتر)', 'number'),
                               col('مصروف على الآليات (لتر)', 'number'), col('آخر المدة (لتر)', 'number'), col('آخر المدة (برميل)', 'number')], 'rows': prow})
    sheets.append({'name': 'البراميل والعادم', 'title': 'البراميل المصروفة والزيت العادم التقديري', 'subtitle': sub + ['نسبة الفاقد: %g%%' % sm['waste_loss_pct']],
                   'columns': [col('البند'), col('التفصيل'), col('الكمية', 'number')],
                   'rows': [['براميل مصروفة للنقاط', '%s — %s' % (b['fluid'], b['point']), b['barrels']] for b in sm['barrels']] +
                           [['زيت عادم — خزان أسود', w['site'], w['black']] for w in sm['waste']] +
                           [['زيت عادم — خزان غير أسود', w['site'], w['clear']] for w in sm['waste']]})
    inc = incoming(conn, q)
    sheets.append({'name': 'الوارد للنقاط', 'title': 'ما صرفه المستودع لكل نقطة تزويد', 'subtitle': sub,
                   'columns': [col('السند'), col('التاريخ'), col('النقطة'), col('السائل'), col('براميل', 'number'), col('المستلم')],
                   'rows': [[r['no'], r['date'], r['point'], r['fluid'], r['qty'], r['receiver_name']] for r in inc['rows']]})
    f0, t0 = _period(q)
    pk = all_rows(conn, "SELECT * FROM waste_pickups WHERE status='active' AND date>=? AND date<=? ORDER BY date", (f0, t0))
    sheets.append({'name': 'سحب العادم', 'title': 'سحب وتفريغ خزانات الزيت العادم', 'subtitle': sub,
                   'columns': [col('التاريخ'), col('الخام'), col('الخزان'), col('لتر', 'number'), col('كغ', 'number'), col('المعتمد لتر', 'number'),
                               col('التقدير قبل السحب', 'number'), col('النوع'), col('الجهة المستلمة'), col('المرجع')],
                   'rows': [[p['date'], p['site'], WASTE_TANKS[p['tank']], p['liters'], p['weight_kg'], p['liters_eff'], p['est_before'],
                             'تفريغ كامل' if p['full_empty'] else 'سحب جزئي', p['party'], p['ref']] for p in pk]})
    if sm['abnormal']:
        sheets.append({'name': 'تنبيهات', 'title': 'تزويدات غير مبررة (آخر 30 يوماً)', 'subtitle': sub,
                       'columns': [col('الآلية'), col('الحجرة'), col('السائل'), col('لتر', 'number'), col('لكل 100 ساعة', 'number'), col('السبب')],
                       'rows': [[a['code'], a['compartment'], a['fluid'], a['liters'], a['rate'], a['why']] for a in sm['abnormal']]})
    return xlsx.build(sheets), 'الزيوت %s إلى %s.xlsx' % (mx['from'], mx['to'])


def meta(conn):
    return {'categories': CATEGORIES, 'tanks': TANKS, 'kinds': KINDS, 'point_kinds': POINT_KINDS, 'reasons': TOPUP_REASONS,
            'fluids': list_fluids(conn), 'points': list_points(conn), 'models': models(conn),
            'compartments': sorted(set(['المحرك', 'الهيدروليك', 'ناقل الحركة / الجير', 'البكس والجناب', 'الدفرنس الأمامي', 'الدفرنس الخلفي',
                                        'الرادياتير', 'Swing Drive', 'محوّل العزم'] + [r['compartment'] for r in all_rows(conn, 'SELECT DISTINCT compartment FROM model_compartments UNION SELECT DISTINCT compartment FROM machine_compartments')])),
            'reason_liters': _setting(conn, 'oil_reason_liters'), 'waste_loss_pct': _setting(conn, 'oil_waste_loss_pct'),
            'abnormal_factor': _setting(conn, 'oil_abnormal_factor'), 'waste_tanks': WASTE_TANKS, 'density': _setting(conn, 'oil_waste_density')}


# ================================================================ الزيت العادم: خزانات كل خام، السحب، الأرشيف
def waste_sites(conn):
    ss = [r['site'] for r in all_rows(conn, "SELECT DISTINCT site FROM lube_points WHERE site<>'' ORDER BY site")]
    for r in all_rows(conn, 'SELECT DISTINCT site FROM waste_tanks UNION SELECT DISTINCT site FROM waste_pickups'):
        if r['site'] not in ss:
            ss.append(r['site'])
    return ss


def _waste_in(conn, site, tank, after=None, upto=None):
    """الزيت العادم التقديري الداخل للخزان (بعد نسبة الفاقد) — من الأسطر التي نتج عنها عادم بنقاط هذا الخام"""
    loss = _setting(conn, 'oil_waste_loss_pct') / 100
    sql = ("SELECT COALESCE(SUM(e.waste_liters),0) FROM lube_entries e JOIN fluids f ON f.id=e.fluid_id JOIN machines m ON m.id=e.machine_id "
           "LEFT JOIN lube_points pt ON pt.id=e.point_id WHERE e.status='active' AND f.waste_tank=? "
           "AND COALESCE(NULLIF(pt.site,''), NULLIF(m.site,''), 'غير محدد')=?")
    a = [tank, site]
    if after:
        sql += ' AND e.date>?'
        a.append(after)
    if upto:
        sql += ' AND e.date<=?'
        a.append(upto)
    return (scalar(conn, sql, a) or 0) * (1 - loss)


def _tank_state(conn, site, tank):
    last_full = one(conn, "SELECT * FROM waste_pickups WHERE status='active' AND site=? AND tank=? AND full_empty=1 ORDER BY date DESC, id DESC LIMIT 1", (site, tank))
    since = last_full['date'] if last_full else None      # ما سُجّل بعد يوم آخر تفريغ كامل
    inn = _waste_in(conn, site, tank, since)
    parts = scalar(conn, "SELECT COALESCE(SUM(liters_eff),0) FROM waste_pickups WHERE status='active' AND site=? AND tank=? AND full_empty=0" +
                   (' AND date>=?' if since else ''), (site, tank) + ((since,) if since else ())) or 0
    cap = scalar(conn, 'SELECT capacity_l FROM waste_tanks WHERE site=? AND tank=?', (site, tank)) or 0
    level = max(0.0, inn - parts)
    adds = all_rows(conn, "SELECT e.id, e.date, m.code, e.compartment, f.name AS fluid, e.kind, e.waste_liters FROM lube_entries e JOIN fluids f ON f.id=e.fluid_id "
                          "JOIN machines m ON m.id=e.machine_id LEFT JOIN lube_points pt ON pt.id=e.point_id WHERE e.status='active' AND f.waste_tank=? "
                          "AND COALESCE(NULLIF(pt.site,''), NULLIF(m.site,''), 'غير محدد')=? AND e.waste_liters>0" + (' AND e.date>?' if since else '') +
                          ' ORDER BY e.date DESC, e.id DESC LIMIT 200', (tank, site) + ((since,) if since else ()))
    return {'site': site, 'tank': tank, 'label': WASTE_TANKS[tank], 'level_l': r6(level), 'capacity_l': cap,
            'pct': r6(level / cap * 100) if cap > 0 else None, 'since': last_full['date'] if last_full else None,
            'adds_count': len(adds), 'adds': adds[:60], 'partial_out': r6(parts)}


def waste_overview(conn, q=None):
    q = q or {}
    year = text(q.get('year'), 4) or today()[:4]
    tanks = [_tank_state(conn, s, t) for s in waste_sites(conn) for t in WASTE_TANKS]
    pk = all_rows(conn, "SELECT p.*, u.full_name AS user_name FROM waste_pickups p LEFT JOIN users u ON u.id=p.user_id "
                        "WHERE p.date LIKE ? ORDER BY p.date DESC, p.id DESC", (year + '%',))
    loss = _setting(conn, 'oil_waste_loss_pct') / 100
    months = []
    for mth in range(1, 13):
        f = '%s-%02d-01' % (year, mth)
        t = '%s-%02d-31' % (year, mth)
        row = {'month': '%s-%02d' % (year, mth)}
        for tk in WASTE_TANKS:
            row['in_' + tk] = r6((scalar(conn, "SELECT COALESCE(SUM(e.waste_liters),0) FROM lube_entries e JOIN fluids f ON f.id=e.fluid_id "
                                              "WHERE e.status='active' AND f.waste_tank=? AND e.date>=? AND e.date<=?", (tk, f, t)) or 0) * (1 - loss))
            row['out_' + tk] = r6(sum(p['liters_eff'] for p in pk if p['status'] == 'active' and p['tank'] == tk and p['date'][:7] == row['month']))
        months.append(row)
    act = [p for p in pk if p['status'] == 'active']
    var = [(p['liters_eff'] - p['est_before']) / p['est_before'] * 100 for p in act if p['full_empty'] and p['est_before'] > EPS]
    return {'year': year, 'tanks': tanks, 'pickups': pk, 'months': months, 'tanks_labels': WASTE_TANKS, 'sites': waste_sites(conn),
            'density': _setting(conn, 'oil_waste_density'), 'loss_pct': loss * 100,
            'kpi': {'level_black': r6(sum(t['level_l'] for t in tanks if t['tank'] == 'black')),
                    'level_clear': r6(sum(t['level_l'] for t in tanks if t['tank'] == 'clear')),
                    'out_year': r6(sum(p['liters_eff'] for p in act)), 'pickups': len(act), 'avg_var_pct': r6(sum(var) / len(var)) if var else None}}


def save_pickup(conn, user, data):
    need(user, *EDIT)
    site = req_text(data.get('site'), 'الخام', 80)
    tank = data.get('tank')
    if tank not in WASTE_TANKS:
        raise AppError('اختر الخزان')
    date = valid_date(data.get('date') or today(), 'التاريخ')
    if date > today():
        raise AppError('لا يمكن الإدخال بتاريخ مستقبلي')
    liters = num(data.get('liters'), 'اللترات', allow_none=True, min_value=0)
    kg = num(data.get('weight_kg'), 'الوزن', allow_none=True, min_value=0)
    if not liters and not kg:
        raise AppError('أدخل الكمية المسحوبة باللتر أو بالكيلوغرام')
    eff = liters if liters else kg / (_setting(conn, 'oil_waste_density') or 0.9)
    full = 0 if str(data.get('full_empty')) in ('0', 'false', 'False') else 1
    est = _tank_state(conn, site, tank)['level_l']
    pid = conn.execute('INSERT INTO waste_pickups(date, site, tank, liters, weight_kg, liters_eff, full_empty, est_before, party, ref, notes, user_id, created_at) '
                       'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)', (date, site, tank, liters, kg, eff, full, est, text(data.get('party'), 120),
                                                             text(data.get('ref'), 60), text(data.get('notes'), 300), user['id'], now_ts())).lastrowid
    audit(conn, user, 'waste_pickup', 'waste_pickups', pid, '%s %s: %.0f L' % (site, tank, eff))
    return {'id': pid, 'est_before': r6(est), 'liters_eff': r6(eff)}


def cancel_pickup(conn, user, pid, reason):
    need(user, *EDIT)
    p = one(conn, "SELECT * FROM waste_pickups WHERE id=? AND status='active'", (pid,))
    if not p:
        raise AppError('السجل غير موجود أو ملغى')
    conn.execute("UPDATE waste_pickups SET status='cancelled', cancel_reason=? WHERE id=?", (req_text(reason, 'سبب الإلغاء', 200), pid))
    audit(conn, user, 'waste_pickup_cancel', 'waste_pickups', pid, reason)
    return {'ok': True}


def save_waste_tanks(conn, user, data):
    need(user, *SETUP)
    for r in data.get('tanks') or []:
        if r.get('tank') not in WASTE_TANKS or not text(r.get('site'), 80):
            continue
        cap = num(r.get('capacity_l') or 0, 'السعة', min_value=0)
        conn.execute('INSERT INTO waste_tanks(site, tank, capacity_l) VALUES (?,?,?) ON CONFLICT(site, tank) DO UPDATE SET capacity_l=excluded.capacity_l',
                     (text(r.get('site'), 80), r['tank'], cap))
    if data.get('density') not in (None, ''):
        d = num(data.get('density'), 'الكثافة', min_value=0.5)
        if d > 1.2:
            raise AppError('الكثافة بين 0.5 و 1.2 كغ/لتر')
        conn.execute('INSERT INTO settings(key, value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', ('oil_waste_density', str(d)))
    audit(conn, user, 'waste_tanks', 'settings', None, '')
    return {'ok': True}


def incoming(conn, q):
    """ما صرفه المستودع لكل نقطة تزويد خلال الفترة (سندات الإخراج المرتبطة بنقطة)"""
    f, t = _period(q)
    rows = all_rows(conn, "SELECT v.id AS voucher_id, v.no, v.date, v.receiver_name, pt.id AS point_id, pt.name AS point, pt.site, i.part_no, "
                          "COALESCE(f.name, i.name) AS fluid, f.pack_liters, f.track_liters, vl.qty, vl.total FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id "
                          "JOIN lube_points pt ON pt.id=v.lube_point_id JOIN items i ON i.id=vl.item_id LEFT JOIN fluids f ON f.item_id=vl.item_id "
                          "WHERE v.type='OUT' AND v.status='posted' AND v.date>=? AND v.date<=? ORDER BY v.date DESC, v.id DESC", (f, t))
    by = {}
    for r in rows:
        k = (r['point'], r['fluid'])
        b = by.setdefault(k, {'point': r['point'], 'site': r['site'], 'fluid': r['fluid'], 'barrels': 0, 'liters': 0, 'cost': 0})
        b['barrels'] = r6(b['barrels'] + r['qty'])
        b['liters'] = r6(b['liters'] + (r['qty'] * (r['pack_liters'] or 0) if r['track_liters'] else 0))
        b['cost'] = r6(b['cost'] + (r['total'] or 0))
    return {'from': f, 'to': t, 'rows': rows, 'by_point': sorted(by.values(), key=lambda x: (x['point'], x['fluid']))}
