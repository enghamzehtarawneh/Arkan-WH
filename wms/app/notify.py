# -*- coding: utf-8 -*-
"""تنبيهات الهاتف عبر ntfy — تصل والتطبيق مغلق (Android و iOS)

- كل مستخدم له «قناة» (topic) سرية عشوائية يشترك بها من تطبيق ntfy على هاتفه.
- الخادم يفحص كل فترة ما يخص كل مستخدم حسب صلاحياته، ويرسل الجديد فقط (بلا تكرار)،
  مع تذكير كل 24 ساعة لما بقي قائماً.
- الرسائل بالحد الأدنى: رقم الآلية والقطعة والحالة — بلا أسعار ولا تكاليف.
- يعمل على الجهاز الرئيسي فقط؛ الجهاز الاحتياطي لا يرسل.
"""
import hashlib
import json
import secrets
import threading
import time
import urllib.request
from datetime import datetime, timedelta

from . import config, db
from .core import AppError, SUPER, all_rows, audit, get_settings, has, one, scalar, set_setting, text, today

KINDS = {
    # المفتاح: (العنوان عربي، إنجليزي، الصلاحيات المطلوبة — أي واحدة منها)
    'pm': ('الصيانة الوقائية: القادمة والمتأخرة', 'Preventive maintenance: upcoming & overdue', ('wo_manage', 'machines_manage')),
    'sos': ('عينات الزيت S.O.S', 'S.O.S oil samples', ('wo_manage', 'machines_manage')),
    'meters': ('عدادات لم تُحدَّث', 'Hour meters not updated', ('machines_manage', 'wo_manage', 'issue_create')),
    'tires': ('الإطارات: مستحقة الاستبدال، وصُرفت ولم يُؤكَّد تركيبها', 'Tires: due for replacement, issued but not fitted', ('units_view', 'units_manage')),
    'get': ('أدوات القطع GET قاربت نهاية عمرها', 'GET near end of life', ('units_view', 'units_manage', 'machines_manage')),
    'stock': ('أصناف تحت حد الطلب', 'Items below reorder level', ('items_manage', 'pr_create')),
    'repairs': ('قطع متأخرة في الإصلاح', 'Overdue repairs', ('units_manage',)),
    'invoices': ('استلامات وإصلاحات بانتظار الفاتورة', 'Receipts & repairs awaiting invoice', ('receipt_create', 'invoices_manage', 'units_manage')),
    'pr': ('طلبات شراء بانتظار الاعتماد', 'Purchase requests awaiting approval', ('pr_approve',)),
    'oils': ('الزيوت: نماذج يومية ناقصة، احتياج الشهر، تزويدات غير مبررة', 'Oils: missing daily forms, monthly need, abnormal top-ups',
             ('wo_manage', 'machines_manage', 'maint_settings')),
    'system': ('النظام: الجهاز الاحتياطي والنسخ الاحتياطي', 'System: standby & backups', ('__super__',)),
    'daily': ('ملخص يومي', 'Daily summary', ('dashboard',)),
}
DEFAULTS = {'ntfy_enabled': '0', 'ntfy_server': 'https://ntfy.sh', 'ntfy_token': '', 'ntfy_public_url': '',
            'ntfy_interval_min': '15', 'ntfy_daily_hour': '7', 'ntfy_pm_ahead': '50', 'ntfy_meter_days': '2', 'ntfy_sos_days': '10', 'ntfy_inv_days': '15'}
REMIND_HOURS = 24
STATE = {'last_run': None, 'last_error': '', 'sent': 0, 'failed': 0}
RUN = {'stop': False, 'thread': None}
_LOCK = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS notify_subs (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL UNIQUE REFERENCES users(id),
  topic TEXT NOT NULL UNIQUE, kinds TEXT NOT NULL DEFAULT '[]', quiet_from TEXT NOT NULL DEFAULT '', quiet_to TEXT NOT NULL DEFAULT '',
  lang TEXT NOT NULL DEFAULT 'ar', active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS notify_sent (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, key TEXT NOT NULL, ts REAL NOT NULL,
  UNIQUE(user_id, key));
"""


def setup(conn):
    conn.executescript(SCHEMA)
    for k, v in DEFAULTS.items():
        conn.execute('INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)', (k, v))


def _cfg(conn):
    s = get_settings(conn)
    return {k: s.get(k, v) for k, v in DEFAULTS.items()}


def _new_topic():
    return 'arkan-' + secrets.token_hex(10)


def allowed_kinds(user):
    out = []
    for k, (_, _, perms) in KINDS.items():
        if perms == ('__super__',):
            if user.get('role') in SUPER:
                out.append(k)
        elif has(user, *perms):
            out.append(k)
    return out


def _hm(s):
    s = text(s)
    if not s:
        return ''
    try:
        h, m = s.split(':')
        h, m = int(h), int(m)
        assert 0 <= h < 24 and 0 <= m < 60
        return '%02d:%02d' % (h, m)
    except Exception:
        raise AppError('صيغة الوقت غير صحيحة (مثال 22:00)')


# ------------------------------------------------------------------ إعدادات المستخدم
def my(conn, user):
    cfg = _cfg(conn)
    sub = one(conn, 'SELECT * FROM notify_subs WHERE user_id=?', (user['id'],))
    allowed = allowed_kinds(user)
    kinds = [k for k in json.loads(sub['kinds']) if k in allowed] if sub else []
    return {'enabled': cfg['ntfy_enabled'] == '1', 'server': cfg['ntfy_server'].rstrip('/'), 'subscribed': bool(sub),
            'topic': sub['topic'] if sub else '', 'active': bool(sub['active']) if sub else False, 'kinds': kinds,
            'quiet_from': sub['quiet_from'] if sub else '22:00', 'quiet_to': sub['quiet_to'] if sub else '06:00',
            'lang': sub['lang'] if sub else 'ar',
            'available': [{'key': k, 'label': KINDS[k][0], 'label_en': KINDS[k][1]} for k in allowed]}


def save_my(conn, user, data):
    allowed = allowed_kinds(user)
    kinds = [k for k in (data.get('kinds') or []) if k in allowed]
    qf, qt = _hm(data.get('quiet_from')), _hm(data.get('quiet_to'))
    lang = 'en' if data.get('lang') == 'en' else 'ar'
    active = 0 if data.get('active') in (False, 0, '0') else 1
    sub = one(conn, 'SELECT id FROM notify_subs WHERE user_id=?', (user['id'],))
    ts = datetime.now().isoformat(timespec='seconds')
    if sub:
        conn.execute('UPDATE notify_subs SET kinds=?, quiet_from=?, quiet_to=?, lang=?, active=?, updated_at=? WHERE id=?',
                     (json.dumps(kinds), qf, qt, lang, active, ts, sub['id']))
    else:
        conn.execute('INSERT INTO notify_subs(user_id, topic, kinds, quiet_from, quiet_to, lang, active, created_at, updated_at) '
                     'VALUES (?,?,?,?,?,?,?,?,?)', (user['id'], _new_topic(), json.dumps(kinds), qf, qt, lang, active, ts, ts))
    audit(conn, user, 'update', 'notify', user['id'], 'إعدادات تنبيهات الهاتف')
    return my(conn, user)


def reset_topic(conn, user):
    if not one(conn, 'SELECT id FROM notify_subs WHERE user_id=?', (user['id'],)):
        raise AppError('فعّل التنبيهات أولاً')
    conn.execute('UPDATE notify_subs SET topic=?, updated_at=? WHERE user_id=?',
                 (_new_topic(), datetime.now().isoformat(timespec='seconds'), user['id']))
    conn.execute('DELETE FROM notify_sent WHERE user_id=?', (user['id'],))
    audit(conn, user, 'update', 'notify', user['id'], 'تغيير رمز قناة التنبيهات')
    return my(conn, user)


# ------------------------------------------------------------------ إعدادات المدير
def admin_get(conn):
    cfg = _cfg(conn)
    tok = cfg.pop('ntfy_token')
    cfg['token_set'] = bool(tok)
    cfg['subscribers'] = scalar(conn, 'SELECT COUNT(*) FROM notify_subs WHERE active=1') or 0
    cfg['state'] = dict(STATE)
    return cfg


def admin_save(conn, user, data):
    srv = text(data.get('ntfy_server')).rstrip('/') or DEFAULTS['ntfy_server']
    if not srv.startswith(('http://', 'https://')):
        raise AppError('عنوان خادم ntfy يجب أن يبدأ بـ http:// أو https://')
    pub = text(data.get('ntfy_public_url')).rstrip('/')
    if pub and not pub.startswith(('http://', 'https://')):
        raise AppError('رابط فتح النظام يجب أن يبدأ بـ http:// أو https://')
    try:
        iv = int(float(data.get('ntfy_interval_min') or 15))
        hr = int(float(data.get('ntfy_daily_hour') if data.get('ntfy_daily_hour') not in (None, '') else 7))
    except (TypeError, ValueError):
        raise AppError('قيمة رقمية غير صحيحة')
    if not 5 <= iv <= 240:
        raise AppError('فترة الفحص بين 5 و 240 دقيقة')
    if not 0 <= hr <= 23:
        raise AppError('ساعة الملخص اليومي بين 0 و 23')
    set_setting(conn, 'ntfy_enabled', '1' if data.get('ntfy_enabled') in (True, 1, '1') else '0')
    set_setting(conn, 'ntfy_server', srv)
    set_setting(conn, 'ntfy_public_url', pub)
    set_setting(conn, 'ntfy_interval_min', iv)
    set_setting(conn, 'ntfy_daily_hour', hr)
    for k, lo, hi, lbl in (('ntfy_pm_ahead', 0, 1000, 'ساعات التنبيه المبكر للصيانة'), ('ntfy_meter_days', 1, 60, 'أيام تأخر العدادات'),
                           ('ntfy_sos_days', 1, 90, 'أيام تأخر العينات'), ('ntfy_inv_days', 1, 180, 'أيام انتظار الفاتورة')):
        if data.get(k) in (None, ''):
            continue
        try:
            v = int(float(data[k]))
        except (TypeError, ValueError):
            raise AppError('قيمة رقمية غير صحيحة')
        if not lo <= v <= hi:
            raise AppError('%s بين %d و %d' % (lbl, lo, hi))
        set_setting(conn, k, v)
    if data.get('ntfy_token') is not None and data.get('ntfy_token') != '':
        set_setting(conn, 'ntfy_token', '' if data['ntfy_token'] == '-' else text(data['ntfy_token']))
    audit(conn, user, 'update', 'settings', None, 'إعدادات تنبيهات الهاتف')
    return admin_get(conn)


# ------------------------------------------------------------------ الإرسال
def publish(cfg, topic, title, message, priority=3, click='', tags=None):
    if config.TRAINING:
        raise AppError('نسخة التدريب لا ترسل تنبيهات إلى الهواتف')
    body = {'topic': topic, 'title': title[:200], 'message': message[:3500], 'priority': int(priority)}
    if click:
        body['click'] = click
    if tags:
        body['tags'] = tags
    req = urllib.request.Request(cfg['ntfy_server'].rstrip('/') + '/', data=json.dumps(body, ensure_ascii=False).encode('utf-8'),
                                 headers={'Content-Type': 'application/json; charset=utf-8', 'User-Agent': 'ArkanWMS/' + config.VERSION},
                                 method='POST')
    if cfg.get('ntfy_token'):
        req.add_header('Authorization', 'Bearer ' + cfg['ntfy_token'])
    with urllib.request.urlopen(req, timeout=15) as r:
        if r.status >= 300:
            raise OSError('HTTP %s' % r.status)


def send_test(conn, user):
    cfg = _cfg(conn)
    sub = one(conn, 'SELECT * FROM notify_subs WHERE user_id=?', (user['id'],))
    if not sub:
        raise AppError('فعّل التنبيهات أولاً')
    en = sub['lang'] == 'en'
    try:
        publish(cfg, sub['topic'], 'ARKAN WMS ✅', ('Test notification — your phone is linked to %s.' if en else
                                                   'تنبيه تجريبي — هاتفك مربوط بنظام المستودع (%s).') % user['full_name'],
                click=cfg['ntfy_public_url'])
    except Exception as e:
        raise AppError('تعذّر الإرسال إلى خادم التنبيهات: %s' % str(e)[:160])
    return {'ok': True}


# ------------------------------------------------------------------ جمع التنبيهات
def _L(en, ar_txt, en_txt):
    return en_txt if en else ar_txt


def collect(conn, now=None):
    """كل التنبيهات القائمة الآن: {kind: [(key, line_ar, line_en, priority)]}"""
    from . import pm, tires, getools, backup, replica
    out = {k: [] for k in KINDS}
    cfg = _cfg(conn)
    ahead = float(cfg['ntfy_pm_ahead'] or 50)
    meter_days = int(float(cfg['ntfy_meter_days'] or 2))
    sos_days = int(float(cfg['ntfy_sos_days'] or 10))
    td = datetime.fromisoformat(today()).date()
    for d in pm.due_board(conn):
        left = d['left_hours']
        if left > ahead:
            continue
        late = left < 0
        kit = pm.kit(conn, d['machine_id'], d['next_level'])
        short = [(k['part_no'], k['qty'] - (k['stock_qty'] or 0)) for k in kit if (k['stock_qty'] or 0) + 1e-9 < k['qty']]
        from . import oils
        short += [('%s %s' % (f['fluid'], 'لتر'), f['liters'] - (f['stock_liters'] or 0)) for f in oils.pm_fluids(conn, d['machine_id'], d['next_level'])
                  if f['available'] is False]
        if not kit:
            mat_ar, mat_en = 'لم تُحدَّد مواد لهذه الصيانة', 'no kit defined'
        elif short:
            sl = '، '.join('%s ×%g' % (p, round(q, 2)) for p, q in short[:4]) + ('…' if len(short) > 4 else '')
            mat_ar, mat_en = '⚠️ ناقص: ' + sl, '⚠️ short: ' + sl.replace('، ', ', ')
        else:
            mat_ar, mat_en = '✅ المواد متوفرة', '✅ materials in stock'
        if late:
            when_ar, when_en = 'متأخرة %s ساعة' % round(-left), 'OVERDUE by %s h' % round(-left)
        elif left < 1:
            when_ar, when_en = 'مستحقة الآن', 'due now'
        else:
            when_ar = 'بعد %s ساعة' % round(left) + (' (≈ %s)' % d['est_date'] if d['est_date'] else '')
            when_en = 'in %s h' % round(left) + (' (~%s)' % d['est_date'] if d['est_date'] else '')
        out['pm'].append(('pm:%s:%s:%s:%s' % (d['machine_id'], d['due_at'], 'late' if late else 'ahead', 'short' if short else 'ok'),
                          '%s — صيانة %d %s — %s' % (d['code'], d['next_level'], when_ar, mat_ar),
                          '%s — %d-hr service %s — %s' % (d['code'], d['next_level'], when_en, mat_en), 4 if late or short else 3))
    # عدادات لم تُحدَّث (للآليات التي لها برنامج صيانة)
    for m in all_rows(conn, 'SELECT m.id, m.code, (SELECT MAX(date) FROM meter_readings r WHERE r.machine_id=m.id) AS last FROM machines m '
                            'WHERE m.active=1 AND EXISTS (SELECT 1 FROM pm_plans p WHERE p.machine_id=m.id AND p.active=1) ORDER BY m.code'):
        last = (m['last'] or '')[:10]
        age = (td - datetime.fromisoformat(last).date()).days if last else None
        if age is None or age >= meter_days:
            out['meters'].append(('meter:%s:%s' % (m['id'], last or 'none'),
                                  '%s — %s' % (m['code'], ('آخر عداد %s (منذ %d يوم)' % (last, age)) if last else 'لا توجد قراءة عداد'),
                                  '%s — %s' % (m['code'], ('last reading %s (%d days ago)' % (last, age)) if last else 'no meter reading'), 3))
    # عينات الزيت: نتيجة متأخرة، أو صيانة بلا عينة
    for s in pm.list_samples(conn, {}):
        if s['status'] == 'action':
            out['sos'].append(('sos:act:%s' % s['id'], '%s — عينة %s تتطلب إجراء' % (s['code'], s['compartment_label']),
                               '%s — %s sample needs action' % (s['code'], s['compartment']), 4))
        elif s['status'] == 'pending' and s.get('waiting_days') is not None and s['waiting_days'] >= sos_days:
            out['sos'].append(('sos:late:%s' % s['id'], '%s — عينة %s بانتظار النتيجة منذ %s يوم' % (s['code'], s['compartment_label'], s['waiting_days']),
                               '%s — %s sample result pending for %s days' % (s['code'], s['compartment'], s['waiting_days']), 3))
    since = (td - timedelta(days=60)).isoformat()
    for v in all_rows(conn, "SELECT s.id, s.no, s.date, s.level, m.code FROM pm_services s JOIN machines m ON m.id=s.machine_id WHERE s.status='active' "
                            "AND s.date>=? AND s.date<=? AND NOT EXISTS (SELECT 1 FROM oil_samples o WHERE o.machine_id=s.machine_id AND o.date>=s.date) "
                            "AND s.id=(SELECT s2.id FROM pm_services s2 WHERE s2.machine_id=s.machine_id AND s2.status='active' ORDER BY s2.date DESC, s2.id DESC LIMIT 1)",
                            (since, (td - timedelta(days=sos_days)).isoformat())):
        out['sos'].append(('sos:none:%s' % v['id'], '%s — لم تُسجَّل عينة زيت منذ صيانة %s (%s)' % (v['code'], v['level'], v['date']),
                           '%s — no oil sample since the %s-hr service (%s)' % (v['code'], v['level'], v['date']), 3))
    for t in tires._mounted(conn):
        if t['state'] == 'due':
            sn = t.get('serial_no') or t.get('no')
            out['tires'].append(('tire:%s:%s' % (t['id'], t.get('machine_id')),
                                 '%s %s — إطار %s عمقه %s مم' % (t['machine_code'], t.get('position') or '', sn, t['depth']),
                                 '%s %s — tire %s at %s mm' % (t['machine_code'], t.get('position') or '', sn, t['depth']), 3))
    from . import tyreflow
    for t in tyreflow.alerts(conn):      # إطار صُرف ولم يُؤكَّد تركيبه خلال 48 ساعة
        out['tires'].append(('tyre-pend:%s:%s' % (t['id'], t['issue_date']),
                             '%s — إطار %s صُرف %s ولم يُؤكَّد تركيبه' % (t['machine_code'], t['serial_no'], t['issue_date']),
                             '%s — tire %s issued %s, fitting not confirmed' % (t['machine_code'], t['serial_no'], t['issue_date']), 3))
    for g in getools.active(conn, {}):
        if g.get('alert'):
            out['get'].append(('get:%s' % g['id'], '%s — %s بلغ %s%% من متوسط العمر' % (g['code'], g['kind_label'], g['pct']),
                               '%s — %s at %s%% of average life' % (g['code'], g['kind'], g['pct']), 3))
    for it in all_rows(conn, 'SELECT id, part_no, name, qty, min_qty FROM items WHERE active=1 AND min_qty>0 AND qty<=min_qty ORDER BY qty<=0 DESC, part_no'):
        zero = it['qty'] <= 0
        out['stock'].append(('stock:%s:%s' % (it['id'], 'zero' if zero else 'low'),
                             '%s %s — %s %g (الحد %g)' % (it['part_no'], it['name'][:40], 'نفد' if zero else 'الرصيد', it['qty'], it['min_qty']),
                             '%s %s — %s %g (min %g)' % (it['part_no'], it['name'][:40], 'OUT' if zero else 'qty', it['qty'], it['min_qty']),
                             4 if zero else 3))
    for r in all_rows(conn, "SELECT e.id, e.expected_date, u.no, u.description FROM unit_events e JOIN units u ON u.id=e.unit_id "
                            "WHERE e.type='repair_send' AND e.status='open' AND e.expected_date<>'' AND e.expected_date<? ORDER BY e.expected_date", (today(),)):
        out['repairs'].append(('rep:%s' % r['id'], '%s %s — كان متوقعاً %s' % (r['no'], (r['description'] or '')[:40], r['expected_date']),
                               '%s %s — expected %s' % (r['no'], (r['description'] or '')[:40], r['expected_date']), 3))
    from .core import pending_invoices
    inv_days = int(float(cfg['ntfy_inv_days'] or 15))
    pi = pending_invoices(conn)
    for r in pi['receipts']:
        if r['days'] is not None and r['days'] >= inv_days:
            out['invoices'].append(('inv:rec:%s' % r['id'], 'سند إدخال %s%s — بلا فاتورة منذ %d يوم' % (r['no'], (' (طلب %s)' % r['pr_no']) if r['pr_no'] else '', r['days']),
                                    'Receipt %s%s — no invoice for %d days' % (r['no'], (' (PR %s)' % r['pr_no']) if r['pr_no'] else '', r['days']), 3))
    for r in pi['repairs']:
        if r['days'] is not None and r['days'] >= inv_days:
            out['invoices'].append(('inv:rep:%s' % r['id'], 'إصلاح %s %s%s — بلا فاتورة منذ %d يوم' % (r['ref_no'], r['part_no'] or r['description'] or '', (' (إنجاز عمل %s)' % r['wc_no']) if r['wc_no'] else '', r['days']),
                                    'Repair %s %s — no invoice for %d days' % (r['ref_no'], r['part_no'] or '', r['days']), 3))
    for p in all_rows(conn, "SELECT id, no, priority FROM purchase_requests WHERE status='pending' ORDER BY id"):
        out['pr'].append(('pr:%s' % p['id'], 'طلب شراء %s بانتظار الاعتماد%s' % (p['no'], ' (عاجل)' if p['priority'] == 'urgent' else ''),
                          'PR %s awaiting approval%s' % (p['no'], ' (URGENT)' if p['priority'] == 'urgent' else ''), 4 if p['priority'] == 'urgent' else 3))
    rs = replica.state()
    if rs.get('enabled') and rs.get('role') == 'primary':
        seen = replica.RUN.get('standby_seen')
        if seen and time.time() - seen > 600:
            out['system'].append(('sys:standby:%s' % int(seen), 'الجهاز الاحتياطي منقطع منذ %d دقيقة' % ((time.time() - seen) // 60),
                                  'Standby disconnected for %d min' % ((time.time() - seen) // 60), 5))
    if backup.STATE.get('last_error'):
        out['system'].append(('sys:backup:%s' % hashlib.md5(backup.STATE['last_error'].encode('utf-8')).hexdigest()[:10], backup.STATE['last_error'][:150], 'Backup failed: ' + backup.STATE['last_error'][:120], 5))
    if backup.STATE.get('integrity') == 'bad':
        out['system'].append(('sys:integrity', 'فحص سلامة قاعدة البيانات أظهر مشكلة', 'Database integrity check failed', 5))
    _collect_oils(conn, out, now or datetime.now())
    return out


def _collect_oils(conn, out, now):
    """نموذج الزيوت المفقود: كل 3 ساعات من 7 صباحاً حتى 7 مساءً (يتغير المفتاح كل فترة فيُعاد التذكير)؛
    توقع احتياج الشهر: يومياً من 20 إلى 25؛ التزويدات غير المبررة: مرة لكل آلية/حجرة في الشهر"""
    from . import oils
    if 7 <= now.hour <= 19:
        slot = (now.hour - 7) // 3
        for m in oils.missing_forms(conn, (now.date() - timedelta(days=1)).isoformat(), days=3):
            pr = 5 if m['late_days'] >= 3 else 4
            out['oils'].append(('oilform:%s:%s:%s:%d' % (m['point_id'], m['date'], now.date().isoformat(), slot),
                                'نموذج زيوت %s غير مُدخل: %s%s' % (m['date'], m['point'], ' — متأخر %d أيام' % m['late_days'] if m['late_days'] >= 3 else ''),
                                'Oils form %s missing: %s' % (m['date'], m['point']), pr))
    if 20 <= now.day <= 25:
        fc = oils.forecast(conn, 30)
        if fc['shortages']:
            sl = '، '.join('%s ×%d' % (r['fluid'], r['short_barrels']) for r in fc['shortages'][:5])
            out['oils'].append(('oilfc:%s' % now.date().isoformat(), 'احتياج الشهر القادم — عجز براميل: ' + sl,
                                'Next month oils shortage (barrels): ' + sl.replace('، ', ', '), 4))
    for w in oils.waste_overview(conn)['tanks']:          # خزان زيت عادم امتلأ 90% فأكثر (تقديرياً): مرة يومياً
        if w['pct'] is not None and w['pct'] >= 90:
            out['oils'].append(('oilwt:%s:%s:%s' % (w['site'], w['tank'], now.date().isoformat()),
                                'خزان الزيت العادم ممتلئ تقريباً: %s — %s (%d%%، %d لتر)' % (w['site'], w['label'], w['pct'], w['level_l']),
                                'Waste oil tank nearly full: %s %s (%d%%)' % (w['site'], w['tank'], w['pct']), 4))
    for a in oils.abnormal(conn, now.date().isoformat())[:10]:
        out['oils'].append(('oilab:%s:%s:%s' % (a['machine_id'], a['compartment'], now.strftime('%Y-%m')),
                            'تزويد غير مبرر: %s %s %s — %g لتر/100 ساعة (%s)' % (a['code'], a['compartment'], a['fluid'], a['rate'], a['why']),
                            'Abnormal top-up: %s %s — %g L/100h' % (a['code'], a['compartment'], a['rate']), 4))


ROUTES = {'pm': '#/pm', 'meters': '#/pm/meters', 'sos': '#/pm/sos', 'tires': '#/tires', 'get': '#/get', 'stock': '#/items?low=1', 'repairs': '#/repairs',
          'invoices': '#/pending-invoices', 'pr': '#/prs', 'oils': '#/oils', 'system': '#/settings', 'daily': '#/dashboard'}
TAGS = {'pm': ['wrench'], 'meters': ['stopwatch'], 'sos': ['test_tube'], 'tires': ['wheel'], 'get': ['hammer'], 'stock': ['package'], 'repairs': ['tools'],
        'invoices': ['receipt'], 'pr': ['memo'], 'oils': ['oil_drum'], 'system': ['warning'], 'daily': ['clipboard']}


def _in_quiet(sub, now):
    a, b = sub['quiet_from'], sub['quiet_to']
    if not a or not b or a == b:
        return False
    t = now.strftime('%H:%M')
    return a <= t < b if a < b else (t >= a or t < b)


def run_once(force_daily=False, now=None):
    """فحص واحد وإرسال ما استجد — يعيد عدد الرسائل المرسلة"""
    from . import replica
    if replica.is_standby() or config.TRAINING:      # نسخة التدريب لا ترسل تنبيهات
        return 0
    with _LOCK:
        now = now or datetime.now()
        with db.read() as conn:
            cfg = _cfg(conn)
            if cfg['ntfy_enabled'] != '1':
                return 0
            subs = all_rows(conn, 'SELECT s.*, u.role, u.perms, u.full_name, u.active AS u_active FROM notify_subs s JOIN users u ON u.id=s.user_id '
                                  'WHERE s.active=1 AND u.active=1')
            if not subs:
                return 0
            alerts = collect(conn, now)
            sent_map = {(r['user_id'], r['key']): r['ts'] for r in all_rows(conn, 'SELECT user_id, key, ts FROM notify_sent')}
            daily_hour = int(cfg['ntfy_daily_hour'] or 7)
        base = cfg['ntfy_public_url']
        nowts = time.time()
        marks, count, failed = [], 0, False
        for sub in subs:
            user = {'id': sub['user_id'], 'role': sub['role'], 'perms': sub['perms']}
            kinds = [k for k in json.loads(sub['kinds'] or '[]') if k in allowed_kinds(user)]
            en = sub['lang'] == 'en'
            quiet = _in_quiet(sub, now)
            for k in kinds:
                if k == 'daily':
                    continue
                fresh = [a for a in alerts[k] if nowts - sent_map.get((sub['user_id'], a[0]), 0) >= REMIND_HOURS * 3600]
                if not fresh:
                    continue
                prio = max(a[3] for a in fresh)
                if quiet and prio < 5:
                    continue
                lines = [a[2] if en else a[1] for a in fresh[:8]]
                more = len(fresh) - len(lines)
                if more > 0:
                    lines.append(('+ %d more' if en else 'و %d أخرى') % more)
                title = KINDS[k][1] if en else KINDS[k][0]
                if len(alerts[k]) > 1:
                    title += ' (%d)' % len(alerts[k])
                try:
                    publish(cfg, sub['topic'], title, '\n'.join('• ' + x for x in lines), prio, (base + '/' + ROUTES[k]) if base else '', TAGS[k])
                    count += 1
                    marks += [(sub['user_id'], a[0], nowts) for a in fresh]
                except Exception as e:
                    failed = True
                    STATE['failed'] += 1
                    STATE['last_error'] = '%s: %s' % (datetime.now().strftime('%Y-%m-%d %H:%M'), str(e)[:200])
            if 'daily' in kinds and not quiet:
                dkey = 'daily:%s' % now.date().isoformat()
                if (force_daily or now.hour >= daily_hour) and (sub['user_id'], dkey) not in sent_map:
                    parts = []
                    for k in kinds:
                        if k != 'daily' and alerts[k]:
                            parts.append('%s: %d' % (KINDS[k][1] if en else KINDS[k][0], len(alerts[k])))
                    msg = '\n'.join('• ' + p for p in parts) or ('All clear — nothing pending.' if en else 'لا شيء معلّق — كل شيء على ما يرام.')
                    try:
                        publish(cfg, sub['topic'], ('Daily summary %s' if en else 'الملخص اليومي %s') % now.date().isoformat(), msg, 3,
                                (base + '/' + ROUTES['daily']) if base else '', TAGS['daily'])
                        count += 1
                        marks.append((sub['user_id'], dkey, nowts))
                    except Exception as e:
                        failed = True
                        STATE['failed'] += 1
                        STATE['last_error'] = '%s: %s' % (datetime.now().strftime('%Y-%m-%d %H:%M'), str(e)[:200])
        if marks:
            with db.tx() as conn:
                conn.executemany('INSERT INTO notify_sent(user_id, key, ts) VALUES (?,?,?) ON CONFLICT(user_id, key) DO UPDATE SET ts=excluded.ts', marks)
                conn.execute('DELETE FROM notify_sent WHERE ts < ?', (nowts - 40 * 86400,))
        STATE['sent'] += count
        STATE['last_run'] = datetime.now().isoformat(timespec='seconds')
        if count and not failed:
            STATE['last_error'] = ''
        return count


def loop():
    time.sleep(float(__import__('os').environ.get('WMS_NOTIFY_DELAY') or 60))
    while not RUN['stop']:
        try:
            run_once()
        except Exception as e:
            STATE['last_error'] = '%s: %s' % (datetime.now().strftime('%Y-%m-%d %H:%M'), str(e)[:200])
        try:
            with db.read() as conn:
                iv = int(float(get_settings(conn).get('ntfy_interval_min') or 15))
        except Exception:
            iv = 15
        for _ in range(max(5, iv) * 6):
            if RUN['stop']:
                return
            time.sleep(10)


def start():
    if RUN['thread'] and RUN['thread'].is_alive():
        return
    RUN['thread'] = threading.Thread(target=loop, daemon=True, name='notify')
    RUN['thread'].start()
