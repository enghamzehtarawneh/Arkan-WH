# -*- coding: utf-8 -*-
"""بوابة صيانة الأسطول: التشغيل اليومي بورديتين (الجاهزية والاستغلال)، الأعطال وزمن التوقف، عمر المكونات الرئيسية،
اللوحة وتحليلاتها لكل خام، وتصدير شيت «Mining Fleet Maintenance» نفسه بالبيانات ومعادلاته الحية (fleetxlsx.py).

الجاهزية = (المجدول − التوقف) ÷ المجدول. الاستغلال = ساعات التشغيل ÷ المجدول.
المجدول = طول الوردية − نافذة الصيانة المحددة في الإعدادات − ساعات «صيانة مخططة» المسجلة في الوردية."""
import datetime
import json

from .core import AppError, EPS, audit, has, int_or_none, need, next_no, now_ts, num, r6, text, today, valid_date
from .db import all_rows, one, scalar

SCHEMA = '''
CREATE TABLE IF NOT EXISTS fleet_ops (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  date TEXT NOT NULL, shift INTEGER NOT NULL, machine_id INTEGER NOT NULL REFERENCES machines(id),
  site TEXT NOT NULL DEFAULT '',
  open_meter REAL, close_meter REAL, op_hours REAL NOT NULL DEFAULT 0,
  sched_hours REAL NOT NULL DEFAULT 0, pm_hours REAL NOT NULL DEFAULT 0, down_hours REAL NOT NULL DEFAULT 0,
  down_kind TEXT NOT NULL DEFAULT '', reason TEXT NOT NULL DEFAULT '', wo_id INTEGER REFERENCES work_orders(id),
  user_id INTEGER, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  UNIQUE(date, shift, machine_id));
CREATE INDEX IF NOT EXISTS ix_fleet_ops_m ON fleet_ops(machine_id, date, shift);
CREATE INDEX IF NOT EXISTS ix_fleet_ops_d ON fleet_ops(date, site);
'''
SETTINGS = {'fleet_shift1': '06:00-18:00', 'fleet_shift2': '18:00-06:00', 'fleet_maint': '',
            'fleet_target_avail': '90', 'fleet_target_util': '70', 'fleet_site_cfg': '{}'}
DOWN_KINDS = {'breakdown': 'عطل', 'pm': 'صيانة مخططة', 'other': 'توقف آخر'}
CATEGORIES = {'engine': 'محرك', 'transmission': 'ناقل الحركة', 'hydraulic': 'هيدروليك', 'electrical': 'كهرباء', 'brakes': 'فرامل',
              'tyres': 'إطارات / جنازير', 'cooling': 'تبريد', 'structure': 'هيكل / شاصي', 'other': 'أخرى'}
SEVERITY = {'critical': 'حرجة', 'high': 'عالية', 'medium': 'متوسطة', 'low': 'منخفضة'}
CRITICALITY = {'critical': 'حرجة', 'high': 'عالية', 'medium': 'متوسطة', 'low': 'منخفضة'}
WO_STATUS = {'open': 'مفتوح', 'in_progress': 'قيد العمل', 'on_hold': 'بانتظار قطع', 'done': 'منجز', 'cancelled': 'ملغى'}
OPEN_WO = ('open', 'in_progress', 'on_hold')
DOWN_STATUS = 'متوقفة للصيانة'
RUN_STATUS = 'عاملة'
OUT_STATUS = 'خارج الخدمة'


def setup(conn):
    conn.executescript(SCHEMA)

    def add_col(table, col, ddl):
        if col not in [r['name'] for r in all_rows(conn, "SELECT name FROM pragma_table_info('%s')" % table)]:
            conn.execute('ALTER TABLE %s ADD COLUMN %s %s' % (table, col, ddl))
    add_col('machines', 'criticality', "TEXT NOT NULL DEFAULT ''")
    add_col('machines', 'owner', "TEXT NOT NULL DEFAULT ''")
    add_col('machines', 'commission_date', "TEXT NOT NULL DEFAULT ''")
    for c, ddl in (('category', "TEXT NOT NULL DEFAULT ''"), ('severity', "TEXT NOT NULL DEFAULT ''"), ('is_down', 'INTEGER NOT NULL DEFAULT 0'),
                   ('down_start', "TEXT NOT NULL DEFAULT ''"), ('down_end', "TEXT NOT NULL DEFAULT ''"), ('root_cause', "TEXT NOT NULL DEFAULT ''"),
                   ('followup', 'INTEGER NOT NULL DEFAULT 0'), ('followup_date', "TEXT NOT NULL DEFAULT ''"), ('shift', 'INTEGER'),
                   ('remarks', "TEXT NOT NULL DEFAULT ''")):
        add_col('work_orders', c, ddl)
    add_col('comp_templates', 'life_hours', 'REAL')
    add_col('machine_components', 'life_hours', 'REAL')
    add_col('pm_plans', 'months', 'INTEGER NOT NULL DEFAULT 0')
    conn.execute('CREATE INDEX IF NOT EXISTS ix_wo_machine ON work_orders(machine_id, status)')
    for k, v in SETTINGS.items():
        conn.execute('INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)', (k, v))


# ================================================================ الإعدادات والورديات
def _hm(s, field):
    try:
        h, m = str(s).strip().split(':')
        h, m = int(h), int(m)
        if 0 <= h <= 24 and 0 <= m < 60 and h * 60 + m <= 1440:
            return h * 60 + m
    except (ValueError, AttributeError):
        pass
    raise AppError('%s: اكتب الوقت بصيغة 06:00' % field)


def _span(s, field, allow_empty=False):
    """«06:00-18:00» ← (بداية بالدقائق، الطول بالدقائق)"""
    s = (s or '').strip()
    if not s:
        if allow_empty:
            return None
        raise AppError('%s: حدّد وقت البداية والنهاية' % field)
    if '-' not in s:
        raise AppError('%s: اكتب الوقت بصيغة 06:00-18:00' % field)
    a, b = s.split('-', 1)
    st, en = _hm(a, field), _hm(b, field)
    ln = (en - st) % 1440 or 1440
    return st % 1440, ln


def _overlap(a, b):
    """تداخل فترتين يوميتين (بداية، طول) بالدقائق مع الالتفاف حول منتصف الليل"""
    if not a or not b:
        return 0
    tot = 0
    for off in (-1440, 0, 1440):
        s1, e1 = a[0], a[0] + a[1]
        s2, e2 = b[0] + off, b[0] + off + b[1]
        tot += max(0, min(e1, e2) - max(s1, s2))
    return min(tot, a[1])


def _raw_settings(conn):
    out = dict(SETTINGS)
    for r in all_rows(conn, "SELECT key, value FROM settings WHERE key LIKE 'fleet_%'"):
        if r['value'] is not None:
            out[r['key']] = r['value']
    return out


def _site_cfg_map(raw):
    try:
        m = json.loads(raw.get('fleet_site_cfg') or '{}')
        return m if isinstance(m, dict) else {}
    except ValueError:
        return {}


def _f(v, d):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


def site_config(conn, site='', raw=None):
    """أوقات الورديتين ونافذة الصيانة: الإعداد العام، أو تخصيص الخام إن وُجد"""
    raw = raw or _raw_settings(conn)
    cfg = {'shift1': raw['fleet_shift1'], 'shift2': raw['fleet_shift2'], 'maint': raw['fleet_maint'], 'custom': False}
    over = _site_cfg_map(raw).get(site or '') if site else None
    if isinstance(over, dict) and over.get('shift1'):
        cfg.update({k: over.get(k, cfg[k]) or '' for k in ('shift1', 'shift2', 'maint')})
        cfg['custom'] = True
    shifts = []
    mw = _span(cfg['maint'], 'نافذة الصيانة', True) if cfg['maint'] else None
    for k in (1, 2):
        sp = _span(cfg['shift%d' % k], 'الوردية %d' % k, True)
        if not sp:
            continue
        ov = _overlap(sp, mw)
        shifts.append({'no': k, 'span': cfg['shift%d' % k], 'start': sp[0], 'length_h': r6(sp[1] / 60.0),
                       'maint_h': r6(ov / 60.0), 'sched_h': r6((sp[1] - ov) / 60.0)})
    cfg['shifts'] = shifts
    return cfg


def sites(conn):
    s = (scalar(conn, "SELECT value FROM settings WHERE key='work_sites'") or '')
    out = [x.strip() for x in s.split('\n') if x.strip()]
    for r in all_rows(conn, "SELECT DISTINCT site FROM machines WHERE site<>'' AND active=1 ORDER BY site"):
        if r['site'] not in out:
            out.append(r['site'])
    return out


def get_settings(conn):
    raw = _raw_settings(conn)
    over = _site_cfg_map(raw)
    return {'shift1': raw['fleet_shift1'], 'shift2': raw['fleet_shift2'], 'maint': raw['fleet_maint'],
            'target_avail': _f(raw['fleet_target_avail'], 90), 'target_util': _f(raw['fleet_target_util'], 70),
            'sites': [dict({'site': s, 'custom': False, 'shift1': raw['fleet_shift1'], 'shift2': raw['fleet_shift2'], 'maint': raw['fleet_maint']}, **(over.get(s) or {}), site=s) for s in sites(conn)],
            'global': site_config(conn, '', raw)}


def save_settings(conn, user, data):
    need(user, 'maint_settings')
    s1, s2, mw = text(data.get('shift1'), 20), text(data.get('shift2'), 20), text(data.get('maint'), 20)
    _span(s1, 'الوردية الأولى')
    _span(s2, 'الوردية الثانية', True)
    _span(mw, 'نافذة الصيانة', True)
    ta = num(data.get('target_avail') or 90, 'هدف الجاهزية', min_value=1)
    tu = num(data.get('target_util') or 70, 'هدف الاستغلال', min_value=1)
    if ta > 100 or tu > 100:
        raise AppError('الهدف نسبة مئوية من 1 إلى 100')
    over = {}
    for r in data.get('sites') or []:
        site = text((r or {}).get('site'), 100)
        if not site or not text(r.get('shift1'), 20):
            continue
        a, b, m = text(r.get('shift1'), 20), text(r.get('shift2'), 20), text(r.get('maint'), 20)
        _span(a, '%s: الوردية الأولى' % site)
        _span(b, '%s: الوردية الثانية' % site, True)
        _span(m, '%s: نافذة الصيانة' % site, True)
        over[site] = {'custom': True, 'shift1': a, 'shift2': b, 'maint': m}
    for k, v in (('fleet_shift1', s1), ('fleet_shift2', s2), ('fleet_maint', mw), ('fleet_target_avail', str(ta)),
                 ('fleet_target_util', str(tu)), ('fleet_site_cfg', json.dumps(over, ensure_ascii=False))):
        conn.execute('INSERT OR REPLACE INTO settings(key, value) VALUES (?, ?)', (k, v))
    audit(conn, user, 'update', 'settings', None, 'إعدادات بوابة الأسطول: %s / %s، نافذة الصيانة %s' % (s1, s2 or '—', mw or '—'))
    return get_settings(conn)


# ================================================================ أدوات
def _dt(s):
    s = (s or '').strip().replace('T', ' ')
    if not s:
        return None
    try:
        return datetime.datetime.fromisoformat(s[:16])
    except ValueError:
        raise AppError('صيغة الوقت غير صحيحة: %s' % s)


def _dts(d):
    return d.strftime('%Y-%m-%d %H:%M') if d else ''


def _now():
    return datetime.datetime.now().replace(second=0, microsecond=0)


def _shift_window(date, shift):
    st = datetime.datetime.fromisoformat(date + ' 00:00') + datetime.timedelta(minutes=shift['start'])
    return st, st + datetime.timedelta(hours=shift['length_h'])


def _machine(conn, mid):
    m = one(conn, 'SELECT * FROM machines WHERE id=?', (mid,))
    if not m:
        raise AppError('الآلية غير موجودة', 404)
    return m


def _pct(a, b):
    return r6(a / b * 100) if b and b > EPS else None


def _period(q):
    t = q.get('to') or today()
    f = q.get('from') or t[:8] + '01'
    return valid_date(f, 'من تاريخ'), valid_date(t, 'إلى تاريخ')


# ================================================================ التشغيل اليومي
def _prev_close(conn, mid, date, shift):
    r = one(conn, 'SELECT close_meter FROM fleet_ops WHERE machine_id=? AND close_meter IS NOT NULL AND (date<? OR (date=? AND shift<?)) '
                  'ORDER BY date DESC, shift DESC LIMIT 1', (mid, date, date, shift))
    return r['close_meter'] if r else None


def _down_suggest(conn, mid, date, sh):
    """ساعات توقف مقترحة من عطل «الآلية متوقفة» يتداخل مع الوردية"""
    ws, we = _shift_window(date, sh)
    best = None
    for w in all_rows(conn, "SELECT id, no, description, down_start, down_end, status FROM work_orders WHERE machine_id=? AND is_down=1 "
                            "AND status<>'cancelled' AND down_start<>'' AND down_start<?", (mid, _dts(we))):
        s = _dt(w['down_start'])
        e = _dt(w['down_end']) or min(_now(), we)
        h = max(0.0, (min(e, we) - max(s, ws)).total_seconds() / 3600.0)
        if h > EPS and (not best or h > best['hours']):
            best = {'wo_id': w['id'], 'wo_no': w['no'], 'hours': r6(round(h, 2)), 'reason': w['description']}
    return best


def day_sheet(conn, q):
    date = valid_date(q.get('date') or today())
    shift_no = int_or_none(q.get('shift')) or 1
    site = text(q.get('site'), 100)
    cfg = site_config(conn, site)
    sh = next((s for s in cfg['shifts'] if s['no'] == shift_no), None)
    if not sh:
        raise AppError('الوردية %d غير معرّفة في إعدادات بوابة الأسطول' % shift_no)
    p = [OUT_STATUS]
    w = "m.active=1 AND m.status<>?"
    if site:
        w += ' AND m.site=?'
        p.append(site)
    ms = all_rows(conn, 'SELECT id, code, type, model, site, hour_meter, status FROM machines m WHERE %s ORDER BY code' % w, p)
    ops = {r['machine_id']: r for r in all_rows(conn, 'SELECT * FROM fleet_ops WHERE date=? AND shift=?', (date, shift_no))}
    rows = []
    for m in ms:
        o = ops.pop(m['id'], None)
        prev = _prev_close(conn, m['id'], date, shift_no)
        r = {'machine_id': m['id'], 'code': m['code'], 'type': m['type'], 'model': m['model'], 'site': m['site'], 'status': m['status'],
             'open_meter': o['open_meter'] if o else (prev if prev is not None else m['hour_meter']),
             'sched_default': sh['sched_h'], 'saved': bool(o)}
        if o:
            r.update({'id': o['id'], 'close_meter': o['close_meter'], 'op_hours': o['op_hours'], 'sched_hours': r6(o['sched_hours']),
                      'down_hours': o['pm_hours'] if o['down_kind'] == 'pm' else o['down_hours'], 'down_kind': o['down_kind'],
                      'reason': o['reason'], 'wo_id': o['wo_id']})
        else:
            sug = _down_suggest(conn, m['id'], date, sh)
            if sug:
                r['suggest'] = sug
        rows.append(r)
    for o in ops.values():   # سجلات لآليات نُقلت أو خرجت من الخدمة بعد الإدخال
        m = one(conn, 'SELECT code, type, model, site, status FROM machines WHERE id=?', (o['machine_id'],)) or {}
        if site and o['site'] != site:
            continue
        rows.append({'machine_id': o['machine_id'], 'code': m.get('code', ''), 'type': m.get('type', ''), 'model': m.get('model', ''), 'site': o['site'],
                     'status': m.get('status', ''), 'open_meter': o['open_meter'], 'sched_default': sh['sched_h'], 'saved': True, 'id': o['id'],
                     'close_meter': o['close_meter'], 'op_hours': o['op_hours'], 'sched_hours': o['sched_hours'],
                     'down_hours': o['pm_hours'] if o['down_kind'] == 'pm' else o['down_hours'], 'down_kind': o['down_kind'], 'reason': o['reason'], 'wo_id': o['wo_id']})
    return {'date': date, 'shift': sh, 'site': site, 'shifts': cfg['shifts'], 'rows': rows,
            'saved': sum(1 for r in rows if r['saved']), 'kinds': DOWN_KINDS}


def save_day(conn, user, data):
    need(user, 'fleet_entry', 'wo_manage')
    date = valid_date(data.get('date') or today())
    if date > today():
        raise AppError('لا يمكن إدخال تشغيل بتاريخ مستقبلي')
    shift_no = int_or_none(data.get('shift')) or 1
    rows = data.get('rows') or []
    if not isinstance(rows, list) or not rows:
        raise AppError('لا توجد أسطر للحفظ')
    saved = 0
    from . import pm
    for k, r in enumerate(rows, 1):
        mid = int_or_none((r or {}).get('machine_id'))
        if not mid:
            continue
        m = _machine(conn, mid)
        cfg = site_config(conn, m['site'])
        sh = next((s for s in cfg['shifts'] if s['no'] == shift_no), None)
        if not sh:
            raise AppError('الوردية %d غير معرّفة في إعدادات بوابة الأسطول' % shift_no)
        lbl = m['code']
        close = num(r.get('close_meter'), '%s: العداد الختامي' % lbl, allow_none=True, min_value=0)
        dh = num(r.get('down_hours') or 0, '%s: ساعات التوقف' % lbl, min_value=0)
        if close is None and dh <= EPS:
            continue
        old = one(conn, 'SELECT * FROM fleet_ops WHERE date=? AND shift=? AND machine_id=?', (date, shift_no, mid))
        opn = old['open_meter'] if old else None
        if opn is None:
            prev = _prev_close(conn, mid, date, shift_no)
            opn = prev if prev is not None else m['hour_meter']
        if r.get('open_meter') not in (None, ''):
            opn = num(r.get('open_meter'), '%s: العداد الافتتاحي' % lbl, min_value=0)
        if close is None:
            close = opn
        if close + EPS < (opn or 0):
            raise AppError('%s: العداد الختامي %s أقل من الافتتاحي %s' % (lbl, close, opn))
        op = r6(close - (opn or 0))
        sched = num(r.get('sched_hours') if r.get('sched_hours') not in (None, '') else sh['sched_h'], '%s: الساعات المجدولة' % lbl, min_value=0)
        if sched > sh['length_h'] + EPS:
            raise AppError('%s: الساعات المجدولة %s أكبر من طول الوردية %s' % (lbl, sched, sh['length_h']))
        kind = text(r.get('down_kind'), 20) or ('breakdown' if dh > EPS else '')
        if kind and kind not in DOWN_KINDS:
            raise AppError('%s: نوع التوقف غير صحيح' % lbl)
        if op > sh['length_h'] + 0.5:
            raise AppError('%s: ساعات التشغيل %s أكبر من طول الوردية %s — راجع العداد' % (lbl, op, sh['length_h']))
        pm_h = dh if kind == 'pm' else 0
        down = 0 if kind == 'pm' else dh
        if pm_h > sched + EPS:
            raise AppError('%s: الصيانة المخططة %s أكبر من الساعات المجدولة %s' % (lbl, pm_h, sched))
        if down > sched - pm_h + EPS:
            raise AppError('%s: ساعات التوقف %s أكبر من الساعات المجدولة %s' % (lbl, down, sched))
        if op + dh > sh['length_h'] + 0.5:
            raise AppError('%s: التشغيل %s + التوقف %s أكبر من طول الوردية %s' % (lbl, op, dh, sh['length_h']))
        reason = text(r.get('reason'), 200)
        if dh > EPS and not reason and kind != 'pm':
            raise AppError('%s: اكتب سبب التوقف' % lbl)
        wo = int_or_none(r.get('wo_id'))
        now = now_ts()
        if old:
            conn.execute('UPDATE fleet_ops SET open_meter=?, close_meter=?, op_hours=?, sched_hours=?, pm_hours=?, down_hours=?, down_kind=?, reason=?, wo_id=?, '
                         'user_id=?, updated_at=? WHERE id=?', (opn, close, op, sched, pm_h, down, kind, reason, wo, user['id'], now, old['id']))
        else:
            conn.execute('INSERT INTO fleet_ops(date, shift, machine_id, site, open_meter, close_meter, op_hours, sched_hours, pm_hours, down_hours, down_kind, '
                         'reason, wo_id, user_id, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                         (date, shift_no, mid, m['site'], opn, close, op, sched, pm_h, down, kind, reason, wo, user['id'], now, now))
        if close > (m['hour_meter'] or 0) + EPS:
            pm.add_reading(conn, user, mid, close, date, source='fleet', notes='التشغيل اليومي — الوردية %d' % shift_no)
        saved += 1
    if not saved:
        raise AppError('لم يُدخل أي عداد ختامي أو توقف')
    audit(conn, user, 'create', 'fleet_ops', None, 'التشغيل اليومي %s الوردية %d: %d آلية' % (date, shift_no, saved))
    return {'saved': saved}


def delete_op(conn, user, oid):
    need(user, 'fleet_entry', 'wo_manage')
    o = one(conn, 'SELECT o.*, m.code FROM fleet_ops o JOIN machines m ON m.id=o.machine_id WHERE o.id=?', (oid,))
    if not o:
        raise AppError('السجل غير موجود', 404)
    conn.execute('DELETE FROM fleet_ops WHERE id=?', (oid,))
    audit(conn, user, 'delete', 'fleet_ops', oid, 'حذف تشغيل %s %s الوردية %d' % (o['code'], o['date'], o['shift']))
    return {'ok': True}


# ================================================================ الأعطال
def _wo_payload(conn, data, partial=False):
    out = {}
    if 'description' in data or not partial:
        d = text(data.get('description'), 500)
        if not d:
            raise AppError('اكتب وصف العطل')
        out['description'] = d
    for k, allowed, lbl in (('category', CATEGORIES, 'فئة العطل'), ('severity', SEVERITY, 'الخطورة')):
        if k in data or not partial:
            v = text(data.get(k), 20) or ('other' if k == 'category' else 'medium')
            if v not in allowed:
                raise AppError('%s غير صحيحة' % lbl)
            out[k] = v
    for k, n in (('technician', 200), ('root_cause', 500), ('done_notes', 1000), ('remarks', 500)):
        if k in data:
            out[k] = text(data.get(k), n)
    if 'hour_meter' in data:
        out['hour_meter'] = num(data.get('hour_meter'), 'العداد عند العطل', allow_none=True, min_value=0)
    if 'shift' in data:
        out['shift'] = int_or_none(data.get('shift'))
    if 'is_down' in data or not partial:
        out['is_down'] = 1 if data.get('is_down') not in (0, '0', False, None, '') else 0
    if 'down_start' in data:
        out['down_start'] = _dts(_dt(data.get('down_start')))
    if 'followup' in data:
        out['followup'] = 1 if data.get('followup') not in (0, '0', False, None, '') else 0
    if 'followup_date' in data:
        out['followup_date'] = valid_date(data.get('followup_date'), 'تاريخ المتابعة', allow_empty=True) or ''
    for k in ('labor_hours', 'labor_cost', 'external_cost'):
        if k in data:
            out[k] = num(data.get(k) or 0, k, min_value=0)
    if 'external_desc' in data:
        out['external_desc'] = text(data.get('external_desc'), 300)
    return out


def _sync_machine_status(conn, mid):
    m = one(conn, 'SELECT status FROM machines WHERE id=?', (mid,))
    if not m or m['status'] == OUT_STATUS:
        return
    down = scalar(conn, "SELECT COUNT(*) FROM work_orders WHERE machine_id=? AND is_down=1 AND status IN ('open','in_progress','on_hold')", (mid,))
    if down and m['status'] != DOWN_STATUS:
        conn.execute('UPDATE machines SET status=? WHERE id=?', (DOWN_STATUS, mid))
    elif not down and m['status'] == DOWN_STATUS:
        conn.execute('UPDATE machines SET status=? WHERE id=?', (RUN_STATUS, mid))


def create_wo(conn, user, data):
    need(user, 'fleet_entry', 'wo_manage')
    mid = int_or_none(data.get('machine_id'))
    if not mid:
        raise AppError('اختر الآلية')
    m = _machine(conn, mid)
    p = _wo_payload(conn, data)
    if p['is_down'] and not p.get('down_start'):
        p['down_start'] = _dts(_now())
    date_open = valid_date(data.get('date') or (p.get('down_start') or '')[:10] or today())
    no = next_no(conn, 'WO')
    now = now_ts()
    cols = ['no', 'machine_id', 'date_open', 'type', 'priority', 'status', 'site', 'created_by', 'created_at', 'updated_at'] + list(p)
    vals = [no, mid, date_open, 'breakdown', 'urgent' if p.get('severity') == 'critical' else 'normal', 'open', m['site'], user['id'], now, now] + list(p.values())
    wid = conn.execute('INSERT INTO work_orders(%s) VALUES (%s)' % (','.join(cols), ','.join('?' * len(cols))), vals).lastrowid
    if p.get('hour_meter') and p['hour_meter'] > (m['hour_meter'] or 0) + EPS:
        from . import pm
        pm.add_reading(conn, user, mid, p['hour_meter'], date_open, source='fleet', notes='بلاغ عطل %s' % no)
    _sync_machine_status(conn, mid)
    audit(conn, user, 'create', 'work_order', wid, 'بلاغ عطل %s على %s: %s' % (no, m['code'], p['description']))
    return get_wo(conn, wid)


def _wo(conn, wid):
    w = one(conn, 'SELECT * FROM work_orders WHERE id=?', (wid,))
    if not w:
        raise AppError('أمر العمل غير موجود', 404)
    return w


def update_wo(conn, user, wid, data):
    need(user, 'fleet_entry', 'wo_manage')
    w = _wo(conn, wid)
    if w['status'] in ('done', 'cancelled'):
        raise AppError('أمر العمل مغلق — لا يمكن تعديله')
    p = _wo_payload(conn, data, partial=True)
    st = text(data.get('status'), 20)
    if st:
        if st not in OPEN_WO:
            raise AppError('الحالة غير صحيحة')
        p['status'] = st
    if p.get('is_down') and not (p.get('down_start') or w['down_start']):
        p['down_start'] = _dts(_now())
    if p:
        p['updated_at'] = now_ts()
        conn.execute('UPDATE work_orders SET %s WHERE id=?' % ','.join('%s=?' % k for k in p), list(p.values()) + [wid])
    _sync_machine_status(conn, w['machine_id'])
    audit(conn, user, 'update', 'work_order', wid, 'تعديل أمر العمل %s' % w['no'])
    return get_wo(conn, wid)


def close_wo(conn, user, wid, data):
    need(user, 'fleet_entry', 'wo_manage')
    w = _wo(conn, wid)
    if w['status'] in ('done', 'cancelled'):
        raise AppError('أمر العمل مغلق مسبقاً')
    p = _wo_payload(conn, data, partial=True)
    if not (p.get('done_notes') or w['done_notes']):
        raise AppError('اكتب الإجراء التصحيحي (ما الذي أُصلح)')
    end = _dt(data.get('down_end')) or _now()
    start = _dt(p.get('down_start') or w['down_start'])
    downtime = 0.0
    if (p.get('is_down', w['is_down'])) and start:
        if end < start:
            raise AppError('وقت العودة للخدمة قبل بداية التوقف')
        downtime = r6(round((end - start).total_seconds() / 3600.0, 2))
    p.update({'status': 'done', 'date_done': end.date().isoformat(), 'down_end': _dts(end) if start else '', 'downtime_hours': downtime, 'updated_at': now_ts()})
    conn.execute('UPDATE work_orders SET %s WHERE id=?' % ','.join('%s=?' % k for k in p), list(p.values()) + [wid])
    _sync_machine_status(conn, w['machine_id'])
    audit(conn, user, 'update', 'work_order', wid, 'إغلاق العطل %s — توقف %s ساعة' % (w['no'], downtime))
    return get_wo(conn, wid)


def cancel_wo(conn, user, wid, reason):
    need(user, 'wo_manage')
    w = _wo(conn, wid)
    if w['status'] in ('done', 'cancelled'):
        raise AppError('أمر العمل مغلق مسبقاً')
    reason = text(reason, 300)
    if not reason:
        raise AppError('اكتب سبب الإلغاء')
    if scalar(conn, "SELECT COUNT(*) FROM vouchers WHERE wo_id=? AND status='posted'", (wid,)):
        raise AppError('على أمر العمل سندات صرف — ألغِ السندات أولاً أو أغلق العطل')
    conn.execute("UPDATE work_orders SET status='cancelled', remarks=?, updated_at=? WHERE id=?", (reason, now_ts(), wid))
    _sync_machine_status(conn, w['machine_id'])
    audit(conn, user, 'cancel', 'work_order', wid, 'إلغاء أمر العمل %s: %s' % (w['no'], reason))
    return {'ok': True}


def _wo_parts(conn, ids):
    """كلفة وقائمة القطع المصروفة على كل أمر عمل (صرف − إرجاع)"""
    out = {}
    if not ids:
        return out
    q = ('SELECT v.wo_id, v.type, l.qty, l.total, i.part_no FROM vouchers v JOIN voucher_lines l ON l.voucher_id=v.id JOIN items i ON i.id=l.item_id '
         "WHERE v.status='posted' AND v.type IN ('OUT','RET') AND v.wo_id IN (%s) ORDER BY v.id, l.id" % ','.join('?' * len(ids)))
    for r in all_rows(conn, q, list(ids)):
        a = out.setdefault(r['wo_id'], {'parts_cost': 0.0, 'parts': {}})
        sg = 1 if r['type'] == 'OUT' else -1
        a['parts_cost'] += sg * (r['total'] or 0)
        a['parts'][r['part_no']] = a['parts'].get(r['part_no'], 0) + sg * r['qty']
    for a in out.values():
        a['parts_cost'] = r6(a['parts_cost'])
        a['parts_text'] = '، '.join('%s × %s' % (k, ('%g' % v)) for k, v in a['parts'].items() if abs(v) > EPS)
        del a['parts']
    return out


def _wo_row(w, parts, now=None):
    now = now or _now()
    s = _dt(w['down_start']) if w['down_start'] else None
    if w['status'] == 'done':
        dh = w['downtime_hours'] or 0
    elif w['is_down'] and s and w['status'] in OPEN_WO:
        dh = r6(round(max(0.0, (now - s).total_seconds() / 3600.0), 2))
    else:
        dh = 0
    pc = parts.get(w['id'], {})
    w = dict(w)
    w.update({'downtime_now': dh, 'parts_cost': pc.get('parts_cost', 0), 'parts_text': pc.get('parts_text', ''),
              'total_cost': r6(pc.get('parts_cost', 0) + (w['labor_cost'] or 0) + (w['external_cost'] or 0)),
              'status_label': WO_STATUS.get(w['status'], w['status']), 'category_label': CATEGORIES.get(w['category'], w['category']),
              'severity_label': SEVERITY.get(w['severity'], w['severity'])})
    return w


def get_wo(conn, wid):
    w = one(conn, 'SELECT w.*, m.code, m.type AS machine_type, m.site AS machine_site FROM work_orders w JOIN machines m ON m.id=w.machine_id WHERE w.id=?', (wid,))
    if not w:
        raise AppError('أمر العمل غير موجود', 404)
    out = _wo_row(w, _wo_parts(conn, [wid]))
    out['vouchers'] = all_rows(conn, "SELECT id, no, type, date, total FROM vouchers WHERE wo_id=? AND status='posted' ORDER BY id", (wid,))
    return out


def list_wo(conn, q):
    w, p = ['1=1'], []
    st = q.get('status') or ''
    if st == 'open':
        w.append("w.status IN ('open','in_progress','on_hold')")
    elif st in WO_STATUS:
        w.append('w.status=?')
        p.append(st)
    if q.get('from'):
        w.append("(w.date_open>=? OR w.status IN ('open','in_progress','on_hold'))")
        p.append(q['from'])
    if q.get('to'):
        w.append('w.date_open<=?')
        p.append(q['to'])
    if q.get('site'):
        w.append('m.site=?')
        p.append(q['site'])
    if q.get('machine_id'):
        w.append('w.machine_id=?')
        p.append(int(q['machine_id']))
    rows = all_rows(conn, 'SELECT w.*, m.code, m.type AS machine_type, m.site AS machine_site FROM work_orders w JOIN machines m ON m.id=w.machine_id '
                          'WHERE %s ORDER BY CASE WHEN w.status IN (\'open\',\'in_progress\',\'on_hold\') THEN 0 ELSE 1 END, w.date_open DESC, w.id DESC LIMIT 1000' % ' AND '.join(w), p)
    parts = _wo_parts(conn, [r['id'] for r in rows])
    now = _now()
    return [_wo_row(r, parts, now) for r in rows]


def wo_meta():
    return {'categories': CATEGORIES, 'severity': SEVERITY, 'status': WO_STATUS, 'kinds': DOWN_KINDS, 'criticality': CRITICALITY}


# ================================================================ سجل الآليات (أعمدة الشيت الإضافية)
def register(conn, q):
    w, p = ['m.active=1'], []
    if q.get('site'):
        w.append('m.site=?')
        p.append(q['site'])
    rows = all_rows(conn, 'SELECT m.id, m.code, m.type, m.make, m.model, m.serial_no, m.site, m.owner, m.commission_date, m.hour_meter, m.status, m.criticality, '
                          'm.notes, (SELECT MAX(date) FROM meter_readings r WHERE r.machine_id=m.id) AS meter_date FROM machines m WHERE %s ORDER BY m.code' % ' AND '.join(w), p)
    raw = _raw_settings(conn)
    for r in rows:
        r['sched_day'] = r6(sum(s['sched_h'] for s in site_config(conn, r['site'], raw)['shifts']))
    return rows


def save_register(conn, user, mid, data):
    need(user, 'machines_manage', 'maint_settings')
    m = _machine(conn, mid)
    crit = text(data.get('criticality'), 20)
    if crit and crit not in CRITICALITY:
        raise AppError('الأهمية غير صحيحة')
    cd = valid_date(data.get('commission_date'), 'تاريخ بدء التشغيل', allow_empty=True) or ''
    conn.execute('UPDATE machines SET criticality=?, owner=?, commission_date=? WHERE id=?', (crit, text(data.get('owner'), 100), cd, mid))
    audit(conn, user, 'update', 'machine', mid, 'بيانات سجل الأسطول للآلية %s' % m['code'])
    return {'ok': True}


# ================================================================ عمر المكونات
def components(conn, q):
    """كل مكوّن ظاهر: ساعاته منذ آخر تغيير، والعمر المتوقع (للآلية أو لقالب الفئة)، والمتبقي والحالة"""
    w, p = ['m.active=1', 'c.hidden=0'], []
    if q.get('site'):
        w.append('m.site=?')
        p.append(q['site'])
    rows = all_rows(conn, 'SELECT c.id, c.name, c.serial_no, c.life_hours AS own_life, m.id AS machine_id, m.code, m.type, m.site, m.hour_meter, m.equip_class, '
                          't.life_hours AS tpl_life FROM machine_components c JOIN machines m ON m.id=c.machine_id '
                          'LEFT JOIN comp_templates t ON t.equip_class=m.equip_class AND t.name=c.name WHERE %s ORDER BY m.code, c.sort, c.id' % ' AND '.join(w), p)
    from .comp import CHANGE_KINDS
    ck = ','.join("'%s'" % k for k in CHANGE_KINDS)
    for r in rows:
        last = one(conn, 'SELECT date, machine_hm, kind, vendor, cost, part_serial FROM comp_events WHERE component_id=? AND kind IN (%s) '
                         "ORDER BY COALESCE(machine_hm, 0) DESC, date DESC, id DESC LIMIT 1" % ck, (r['id'],))
        fail = one(conn, "SELECT date, machine_hm FROM comp_events WHERE component_id=? AND kind='failure' ORDER BY date DESC, id DESC LIMIT 1", (r['id'],))
        life = r['own_life'] or r['tpl_life']
        hrs = r6(max(0.0, (r['hour_meter'] or 0) - last['machine_hm'])) if last and last['machine_hm'] is not None else None
        rem = r6(life - hrs) if life and hrs is not None else None
        failed = bool(fail and (not last or (fail['date'] or '') > (last['date'] or '')))
        state = 'failed' if failed else '' if rem is None else 'due' if rem <= 0 else 'monitor' if rem <= life * 0.1 else 'good'
        r.update({'life_hours': life, 'installed_hm': last['machine_hm'] if last else None, 'last_date': last['date'] if last else '',
                  'last_kind': last['kind'] if last else '', 'supplier': last['vendor'] if last else '', 'last_cost': last['cost'] if last else None,
                  'part_serial': (last['part_serial'] if last else '') or r['serial_no'], 'comp_hours': hrs, 'remaining': rem, 'state': state})
    return rows


def save_life(conn, user, data):
    need(user, 'maint_settings')
    life = num(data.get('life_hours'), 'العمر المتوقع', allow_none=True, min_value=0) or None
    cid = int_or_none(data.get('component_id'))
    if cid:
        c = one(conn, 'SELECT c.name, m.code FROM machine_components c JOIN machines m ON m.id=c.machine_id WHERE c.id=?', (cid,))
        if not c:
            raise AppError('المكوّن غير موجود', 404)
        conn.execute('UPDATE machine_components SET life_hours=? WHERE id=?', (life, cid))
        audit(conn, user, 'update', 'component', cid, 'العمر المتوقع لـ %s على %s: %s ساعة' % (c['name'], c['code'], life or '—'))
        return {'ok': True}
    cls, name = text(data.get('equip_class'), 30), text(data.get('name'), 100)
    if not cls or not name:
        raise AppError('حدّد فئة الآليات واسم المكوّن')
    n = conn.execute('UPDATE comp_templates SET life_hours=? WHERE equip_class=? AND name=?', (life, cls, name)).rowcount
    if not n:
        raise AppError('المكوّن غير موجود في قائمة الفئة')
    audit(conn, user, 'update', 'comp_template', None, 'العمر المتوقع لـ %s (%s): %s ساعة' % (name, cls, life or '—'))
    return {'ok': True}


def life_templates(conn):
    from .comp import CLASSES
    rows = all_rows(conn, 'SELECT equip_class, name, life_hours FROM comp_templates ORDER BY equip_class, sort, id')
    for r in rows:
        r['class_label'] = CLASSES.get(r['equip_class'], r['equip_class'])
    return rows


# ================================================================ اللوحة
def _ops_rows(conn, f, t, site=''):
    p = [f, t]
    w = 'o.date>=? AND o.date<=?'
    if site:
        w += ' AND o.site=?'
        p.append(site)
    return all_rows(conn, 'SELECT o.* FROM fleet_ops o WHERE %s' % w, p)


def _parts_costs(conn, f, t, mids):
    """كلفة قطع الصيانة = صرف − إرجاع للآلية في الفترة، بدون الإطارات والزيوت (لها تقاريرها)"""
    out = {}
    if not mids:
        return out
    q = ("SELECT v.machine_id AS mid, SUM(CASE WHEN v.type='OUT' THEN l.total ELSE -l.total END) AS c FROM vouchers v "
         'JOIN voucher_lines l ON l.voucher_id=v.id JOIN items i ON i.id=l.item_id LEFT JOIN categories c ON c.id=i.category_id '
         "WHERE v.status='posted' AND v.type IN ('OUT','RET') AND v.date>=? AND v.date<=? AND COALESCE(c.section,'parts') NOT IN ('tires','oils') "
         'AND v.machine_id IN (%s) GROUP BY v.machine_id' % ','.join('?' * len(mids)))
    for r in all_rows(conn, q, [f, t] + list(mids)):
        out[r['mid']] = r['c'] or 0
    return out


def _oil(conn, f, t, mids):
    out = {}
    if not mids:
        return out
    for r in all_rows(conn, "SELECT machine_id AS mid, SUM(cost) AS c, SUM(liters) AS l FROM lube_entries WHERE status='active' AND date>=? AND date<=? "
                            'AND machine_id IN (%s) GROUP BY machine_id' % ','.join('?' * len(mids)), [f, t] + list(mids)):
        out[r['mid']] = (r['c'] or 0, r['l'] or 0)
    return out


def _pm_states(conn, mids):
    from . import pm
    out = {}
    for m in all_rows(conn, 'SELECT id, code, type, model, plate_no, hour_meter FROM machines WHERE id IN (%s)' % ','.join('?' * len(mids)), list(mids)) if mids else []:
        d = pm.machine_due(conn, m)
        if d:
            out[m['id']] = d
    return out


def dashboard(conn, q):
    f, t = _period(q)
    site = text(q.get('site'), 100)
    raw = _raw_settings(conn)
    ta, tu = _f(raw['fleet_target_avail'], 90), _f(raw['fleet_target_util'], 70)
    mw, mp = ['m.active=1'], []
    if site:
        mw.append('m.site=?')
        mp.append(site)
    if q.get('type'):
        mw.append('m.type=?')
        mp.append(q['type'])
    machines = all_rows(conn, 'SELECT id, code, type, model, site, status, hour_meter, criticality FROM machines m WHERE %s ORDER BY code' % ' AND '.join(mw), mp)
    ops = _ops_rows(conn, f, t, site)
    known = {m['id'] for m in machines}
    if q.get('type'):
        ops = [o for o in ops if o['machine_id'] in known]
    else:
        extra = {o['machine_id'] for o in ops} - known
        if extra:
            machines += all_rows(conn, 'SELECT id, code, type, model, site, status, hour_meter, criticality FROM machines WHERE id IN (%s)' % ','.join('?' * len(extra)), list(extra))
    mids = [m['id'] for m in machines]
    agg = {mid: {'sched': 0.0, 'op': 0.0, 'down': 0.0, 'pm': 0.0, 'n': 0} for mid in mids}
    trend = {}
    for o in ops:
        a = agg.setdefault(o['machine_id'], {'sched': 0.0, 'op': 0.0, 'down': 0.0, 'pm': 0.0, 'n': 0})
        eff = max(0.0, o['sched_hours'] - o['pm_hours'])
        a['sched'] += eff
        a['op'] += o['op_hours']
        a['down'] += o['down_hours']
        a['pm'] += o['pm_hours']
        a['n'] += 1
        d = trend.setdefault(o['date'], {'date': o['date'], 'sched': 0.0, 'op': 0.0, 'down': 0.0, 'by_site': {}})
        d['sched'] += eff
        d['op'] += o['op_hours']
        d['down'] += o['down_hours']
        bs = d['by_site'].setdefault(o['site'] or '—', [0.0, 0.0, 0.0])
        bs[0] += eff
        bs[1] += o['op_hours']
        bs[2] += o['down_hours']
    # الأعطال في الفترة (أو المفتوحة)
    wp = [f, t]
    ww = "w.status<>'cancelled' AND ((w.date_open>=? AND w.date_open<=?) OR w.status IN ('open','in_progress','on_hold'))"
    if site:
        ww += ' AND m.site=?'
        wp.append(site)
    wos = all_rows(conn, 'SELECT w.*, m.code, m.site AS machine_site FROM work_orders w JOIN machines m ON m.id=w.machine_id WHERE %s' % ww, wp)
    if q.get('type'):
        wos = [w for w in wos if w['machine_id'] in known]
    now = _now()
    wos = [_wo_row(w, {}, now) for w in wos]
    by_cat, wo_m = {}, {}
    for w in wos:
        if not (f <= w['date_open'] <= t):
            continue
        c = by_cat.setdefault(w['category'] or 'other', {'category': w['category'] or 'other', 'label': CATEGORIES.get(w['category'] or 'other', w['category']), 'count': 0, 'hours': 0.0})
        c['count'] += 1
        c['hours'] = r6(c['hours'] + w['downtime_now'])
        x = wo_m.setdefault(w['machine_id'], {'n': 0, 'down': 0.0, 'closed': 0, 'closed_h': 0.0})
        if w['is_down']:
            x['n'] += 1
            x['down'] += w['downtime_now']
            if w['status'] == 'done':
                x['closed'] += 1
                x['closed_h'] += w['downtime_now']
    parts = _parts_costs(conn, f, t, mids)
    oil = _oil(conn, f, t, mids)
    pms = _pm_states(conn, mids)
    rows = []
    for m in machines:
        a = agg.get(m['id']) or {'sched': 0, 'op': 0, 'down': 0, 'pm': 0, 'n': 0}
        x = wo_m.get(m['id'], {'n': 0, 'down': 0.0, 'closed': 0, 'closed_h': 0.0})
        pc = parts.get(m['id'], 0)
        oc, ol = oil.get(m['id'], (0, 0))
        d = pms.get(m['id'])
        rows.append({'machine_id': m['id'], 'code': m['code'], 'type': m['type'], 'model': m['model'], 'site': m['site'], 'status': m['status'],
                     'criticality': m['criticality'], 'sched_hours': r6(a['sched']), 'op_hours': r6(a['op']), 'down_hours': r6(a['down']),
                     'pm_hours': r6(a['pm']), 'shifts': a['n'], 'avail': _pct(a['sched'] - a['down'], a['sched']), 'util': _pct(a['op'], a['sched']),
                     'failures': x['n'], 'mtbf': r6(a['op'] / x['n']) if x['n'] else None, 'mttr': r6(x['closed_h'] / x['closed']) if x['closed'] else None,
                     'parts_cost': r6(pc), 'oil_cost': r6(oc), 'oil_liters': r6(ol), 'oil_per100': r6(ol / a['op'] * 100) if a['op'] > EPS and ol else None,
                     'parts_cost_per_hour': r6(pc / a['op']) if a['op'] > EPS else None, 'oil_cost_per_hour': r6(oc / a['op']) if a['op'] > EPS else None,
                     'total_cost_per_hour': r6((pc + oc) / a['op']) if a['op'] > EPS else None,
                     'pm_state': d['state'] if d else '', 'pm_left': d['left_hours'] if d else None, 'pm_level': d['next_level'] if d else None,
                     'pm_due_date': d.get('due_date', '') if d else ''})
    tot = {k: r6(sum(r[k] for r in rows)) for k in ('sched_hours', 'op_hours', 'down_hours', 'pm_hours', 'parts_cost', 'oil_cost', 'oil_liters')}
    nfail = sum(r['failures'] for r in rows)
    cl = [w for w in wos if w['status'] == 'done' and w['is_down'] and f <= w['date_open'] <= t]
    tot.update({'avail': _pct(tot['sched_hours'] - tot['down_hours'], tot['sched_hours']), 'util': _pct(tot['op_hours'], tot['sched_hours']),
                'failures': nfail, 'mtbf': r6(tot['op_hours'] / nfail) if nfail else None,
                'mttr': r6(sum(w['downtime_now'] for w in cl) / len(cl)) if cl else None,
                'total_cost_per_hour': r6((tot['parts_cost'] + tot['oil_cost']) / tot['op_hours']) if tot['op_hours'] > EPS else None,
                'parts_cost_per_hour': r6(tot['parts_cost'] / tot['op_hours']) if tot['op_hours'] > EPS else None,
                'oil_per100': r6(tot['oil_liters'] / tot['op_hours'] * 100) if tot['op_hours'] > EPS and tot['oil_liters'] else None})
    open_wos = sorted([w for w in wos if w['status'] in OPEN_WO], key=lambda w: (0 if w['is_down'] else 1, -(w['downtime_now'] or 0)))
    comps = [c for c in components(conn, {'site': site}) if c['state'] in ('due', 'failed', 'monitor') and (not q.get('type') or c['machine_id'] in known)]
    comps.sort(key=lambda c: (0 if c['state'] == 'failed' else 1 if c['state'] == 'due' else 2, c['remaining'] if c['remaining'] is not None else 0))
    status = {}
    for m in machines:
        status[m['status']] = status.get(m['status'], 0) + 1
    kpis = {'machines': len(machines), 'status': status, 'avail': tot['avail'], 'util': tot['util'], 'open_wo': len(open_wos),
            'down_now': sum(1 for w in open_wos if w['is_down']), 'down_now_hours': r6(sum(w['downtime_now'] for w in open_wos if w['is_down'])),
            'pm_overdue': sum(1 for r in rows if r['pm_state'] == 'overdue'), 'pm_due': sum(1 for r in rows if r['pm_state'] in ('due', 'soon')),
            'comp_due': sum(1 for c in comps if c['state'] in ('due', 'failed')), 'comp_monitor': sum(1 for c in comps if c['state'] == 'monitor')}
    tr = []
    for d in sorted(trend.values(), key=lambda x: x['date']):
        tr.append({'date': d['date'], 'avail': _pct(d['sched'] - d['down'], d['sched']), 'util': _pct(d['op'], d['sched']),
                   'by_site': {k: {'avail': _pct(v[0] - v[2], v[0]), 'util': _pct(v[1], v[0])} for k, v in d['by_site'].items()}})
    by_kind = {}
    for o in ops:
        if o['down_hours'] > EPS or o['pm_hours'] > EPS:
            k = o['down_kind'] or 'breakdown'
            by_kind[k] = r6(by_kind.get(k, 0) + o['down_hours'] + o['pm_hours'])
    return {'from': f, 'to': t, 'site': site, 'targets': {'avail': ta, 'util': tu}, 'kpis': kpis, 'totals': tot, 'rows': rows, 'trend': tr,
            'by_category': sorted(by_cat.values(), key=lambda c: -c['hours']), 'by_kind': [{'kind': k, 'label': DOWN_KINDS.get(k, k), 'hours': v} for k, v in by_kind.items()],
            'open_wo': open_wos[:50], 'components': comps[:30], 'kinds': DOWN_KINDS}


def overview(conn, q):
    """النظرة الشاملة: لوحة كل خام + المجموع"""
    ss = sites(conn)
    out = {'sites': [], 'all': dashboard(conn, dict(q, site=''))}
    for s in ss:
        d = dashboard(conn, dict(q, site=s))
        out['sites'].append({'site': s, 'kpis': d['kpis'], 'totals': d['totals']})
    return out


# ================================================================ القطع والتوفر
def parts_availability(conn, q):
    from . import pm
    days = int(q.get('days') or 14)
    fc = pm.forecast(conn, days)
    site = text(q.get('site'), 100)
    if site:
        codes = {r['code'] for r in all_rows(conn, 'SELECT code FROM machines WHERE site=?', (site,))}
        fc['services'] = [s for s in fc['services'] if s['code'] in codes]
    item_ids = [i['item_id'] for i in fc['items']]
    prs = {}
    if item_ids:
        for r in all_rows(conn, 'SELECT l.item_id, p.no, p.id AS pr_id, p.status, l.qty - l.received_qty AS open_qty FROM pr_lines l JOIN purchase_requests p ON p.id=l.pr_id '
                                "WHERE p.status NOT IN ('rejected','cancelled','closed','received') AND l.qty - l.received_qty > 0 AND l.item_id IN (%s)" % ','.join('?' * len(item_ids)), item_ids):
            prs.setdefault(r['item_id'], []).append({'no': r['no'], 'pr_id': r['pr_id'], 'status': r['status'], 'open_qty': r['open_qty']})
    for i in fc['items']:
        i['prs'] = prs.get(i['item_id'], [])
        i['on_order'] = r6(sum(p['open_qty'] for p in i['prs']))
    w = "w.status='on_hold'"
    p = []
    if site:
        w += ' AND m.site=?'
        p.append(site)
    hold = [_wo_row(x, {}) for x in all_rows(conn, 'SELECT w.*, m.code FROM work_orders w JOIN machines m ON m.id=w.machine_id WHERE %s ORDER BY w.date_open' % w, p)]
    for h in hold:
        h['prs'] = all_rows(conn, "SELECT id, no, status FROM purchase_requests WHERE wo_id=? AND status NOT IN ('rejected','cancelled')", (h['id'],))
    fc['waiting'] = hold
    return fc


def meta(conn):
    return dict(wo_meta(), sites=sites(conn), settings=get_settings(conn))


# ================================================================ بيانات تجريبية (للتدريب والمعاينة)
def seed_demo(conn, admin, rnd, end, days=21):
    ms = all_rows(conn, "SELECT id, code, site, hour_meter FROM machines WHERE active=1 AND status<>? AND fleet='heavy' ORDER BY code", (OUT_STATUS,))
    if not ms or scalar(conn, 'SELECT COUNT(*) FROM fleet_ops'):
        return
    now = now_ts()
    reasons = ['تسريب هيدروليك', 'تغيير إطار', 'عطل كهربائي', 'انتظار مشغّل', 'ارتفاع حرارة']
    for m in ms:
        cfg = site_config(conn, m['site'])
        rows = []
        for k in range(days, 0, -1):
            d = (end - datetime.timedelta(days=k)).isoformat()
            for sh in cfg['shifts']:
                sched = sh['sched_h']
                down = round(rnd.choice([0, 0, 0, 0, 0.5, 1, 2, 4]) if rnd.random() < 0.35 else 0, 1)
                pmh = round(rnd.choice([1, 2]), 1) if rnd.random() < 0.05 else 0
                op = round(max(0.0, (sched - down - pmh) * rnd.uniform(0.6, 0.92)), 1)
                rows.append([d, sh['no'], sched, op, down, pmh])
        meter = (m['hour_meter'] or 0) - sum(r[3] for r in rows)
        for d, shn, sched, op, down, pmh in rows:
            kind = 'pm' if pmh else ('breakdown' if down else '')
            conn.execute('INSERT INTO fleet_ops(date, shift, machine_id, site, open_meter, close_meter, op_hours, sched_hours, pm_hours, down_hours, down_kind, reason, '
                         'user_id, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                         (d, shn, m['id'], m['site'], r6(meter), r6(meter + op), op, sched, pmh, down, kind, rnd.choice(reasons) if down else '', admin['id'], now, now))
            meter += op
    cats = list(CATEGORIES)[:7]
    for i, m in enumerate(ms[:8]):
        d = end - datetime.timedelta(days=rnd.randint(1, days - 1))
        st = datetime.datetime.combine(d, datetime.time(rnd.randint(6, 16), 0))
        dur = rnd.choice([2, 3.5, 5, 8, 12])
        no = next_no(conn, 'WO')
        conn.execute("INSERT INTO work_orders(no, machine_id, date_open, type, priority, description, technician, status, hour_meter, date_done, done_notes, "
                     "downtime_hours, created_by, created_at, updated_at, site, category, severity, is_down, down_start, down_end, root_cause) "
                     "VALUES (?,?,?,'breakdown','normal',?,?,'done',?,?,?,?,?,?,?,?,?,?,1,?,?,?)",
                     (no, m['id'], d.isoformat(), reasons[i % len(reasons)], 'فني الورشة', m['hour_meter'], (st + datetime.timedelta(hours=dur)).date().isoformat(),
                      'تم الإصلاح', dur, admin['id'], now, now, m['site'], cats[i % len(cats)], ['high', 'medium', 'critical', 'low'][i % 4],
                      _dts(st), _dts(st + datetime.timedelta(hours=dur)), 'اهتراء'))
