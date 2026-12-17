# -*- coding: utf-8 -*-
"""خدمات الواجهة (1.0.0-20261211): «مهامي» والإشعارات، والتقويم التشغيلي، وخطوط الاتجاه للوحة التحكم،
ومذكرة تسليم الوردية، وتفضيلات المستخدم (بطاقات لوحة التحكم).
- كل ما يُرجعه للواجهة مفاتيح وأرقام، والنصوص تكتبها الواجهة (حتى تُترجم).
- كل جزء محكوم بصلاحيات المستخدم: لا يظهر عدّاد لشيء لا يملك فتحه."""
import calendar as _cal
import datetime
import json

from . import health, oils, pm, readiness, tires, tyreflow
from .core import AppError, add_days, has, int_or_none, now_ts, text, today
from .db import all_rows, one, scalar

SCHEMA = """
CREATE TABLE IF NOT EXISTS shift_notes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL,
  author_id INTEGER NOT NULL REFERENCES users(id),
  author_name TEXT NOT NULL DEFAULT '',
  body TEXT NOT NULL,
  priority TEXT NOT NULL DEFAULT 'info',
  to_role TEXT NOT NULL DEFAULT 'all',
  link TEXT NOT NULL DEFAULT '',
  link_label TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'active');
CREATE INDEX IF NOT EXISTS idx_shift_notes_created ON shift_notes(created_at);
CREATE TABLE IF NOT EXISTS shift_note_reads (
  note_id INTEGER NOT NULL REFERENCES shift_notes(id),
  user_id INTEGER NOT NULL REFERENCES users(id),
  read_at TEXT NOT NULL,
  PRIMARY KEY (note_id, user_id));
CREATE TABLE IF NOT EXISTS user_prefs (
  user_id INTEGER NOT NULL REFERENCES users(id),
  key TEXT NOT NULL,
  value TEXT NOT NULL DEFAULT '',
  updated_at TEXT NOT NULL,
  PRIMARY KEY (user_id, key));
"""

PRIORITIES = ('urgent', 'follow', 'info')
NOTE_ROLES = ('all', 'storekeeper', 'mech_engineer', 'maint_manager', 'store_manager', 'admin')
PREF_KEYS = {'dash_widgets', 'tours'}
NOTE_HOURS = 36          # مذكرة الوردية تظهر عند الدخول خلال هذه المدة
OIL_PERMS = ('wo_view', 'wo_manage', 'machines_view', 'machines_manage', 'reports', 'issue_create', 'maint_settings')
PM_PERMS = ('machines_view', 'wo_view', 'wo_manage', 'machines_manage', 'issue_create')


def setup(conn):
    conn.executescript(SCHEMA)


# ================================================================ مهامي + الإشعارات
def tasks(conn, user):
    """عدّادات «مهامي» حسب الصلاحيات، وقائمة إشعارات مختصرة للجرس"""
    out, alerts = [], []
    t = today()
    if has(user, 'wo_manage', 'machines_manage'):
        miss = oils.missing_forms(conn, days=3)
        if miss:
            out.append({'key': 'oil_missing', 'level': 'bad', 'count': len(miss), 'href': '#/oils/entry',
                        'names': sorted({m['point'] for m in miss})[:4], 'dates': sorted({m['date'] for m in miss})})
    if has(user, 'pr_approve'):
        rows = all_rows(conn, "SELECT id, no, priority, notes FROM purchase_requests WHERE status='pending' ORDER BY "
                              "CASE priority WHEN 'urgent' THEN 0 ELSE 1 END, id LIMIT 5")
        n = scalar(conn, "SELECT COUNT(*) FROM purchase_requests WHERE status='pending'") or 0
        if n:
            out.append({'key': 'pr_pending', 'level': 'warn', 'count': n, 'href': '#/prs?status=pending',
                        'names': [r['no'] for r in rows[:3]], 'urgent': sum(1 for r in rows if r['priority'] == 'urgent')})
    if has(user, *PM_PERMS):
        due = [r for r in pm.due_board(conn) if r['state'] in ('overdue', 'due')]
        if due:
            out.append({'key': 'pm_due', 'level': 'warn' if all(r['state'] == 'due' for r in due) else 'bad', 'count': len(due),
                        'href': '#/pm', 'names': [r['code'] for r in due[:4]], 'overdue': sum(1 for r in due if r['state'] == 'overdue')})
            for r in due[:3]:
                alerts.append({'key': 'pm', 'level': 'bad' if r['state'] == 'overdue' else 'warn', 'code': r['code'],
                               'level_h': r['next_level'], 'left': r['left_hours'], 'href': '#/machines/%d' % r['machine_id']})
    if has(user, 'items_view'):
        low = scalar(conn, 'SELECT COUNT(*) FROM items WHERE active=1 AND min_qty>0 AND qty<=min_qty') or 0
        if low:
            out_n = scalar(conn, 'SELECT COUNT(*) FROM items WHERE active=1 AND min_qty>0 AND qty<=0') or 0
            out.append({'key': 'low_stock', 'level': 'bad' if out_n else 'info', 'count': low, 'out': out_n, 'href': '#/reports/low-stock'})
            for r in all_rows(conn, 'SELECT id, part_no, name, qty, min_qty, unit FROM items WHERE active=1 AND min_qty>0 AND qty<=min_qty '
                                    'ORDER BY qty/min_qty, part_no LIMIT 3'):
                alerts.append({'key': 'low', 'level': 'bad' if r['qty'] <= 0 else 'warn', 'part_no': r['part_no'], 'name': r['name'],
                               'qty': r['qty'], 'min': r['min_qty'], 'unit': r['unit'], 'href': '#/items/%d' % r['id']})
    if has(user, 'receipt_create', 'invoices_view', 'invoices_manage'):
        n = scalar(conn, "SELECT COUNT(*) FROM vouchers WHERE type='IN' AND status='posted' AND awaiting_invoice=1") or 0
        if n:
            out.append({'key': 'pending_invoices', 'level': 'info', 'count': n, 'href': '#/pending-invoices'})
    if has(user, 'stocktake', 'stocktake_approve'):
        n = scalar(conn, "SELECT COUNT(*) FROM stocktakes WHERE status='open'") or 0
        if n:
            out.append({'key': 'stocktakes', 'level': 'info', 'count': n, 'href': '#/stocktakes'})
    if has(user, *tires.READ):
        try:
            s = tires.needs(conn, {}).get('summary') or {}
            if s.get('due'):
                out.append({'key': 'tyres_due', 'level': 'warn', 'count': s['due'], 'href': '#/tires'})
                alerts.append({'key': 'tyres', 'level': 'warn', 'count': s['due'], 'href': '#/tires'})
        except Exception:
            pass
        if has(user, 'units_manage', 'wo_manage'):
            n = len(tyreflow.pending(conn))
            if n:
                out.append({'key': 'tyres_fit', 'level': 'warn', 'count': n, 'href': '#/tires'})
    if readiness.card_for(user) and readiness.allowed(user):
        try:
            n = readiness.open_count(conn)
            if n:
                out.append({'key': 'readiness', 'level': 'info', 'count': n, 'href': '#/readiness'})
        except Exception:
            pass
    if has(user, 'sys_status'):
        try:
            b = health._backup()
            out.append({'key': 'backup', 'level': b['level'], 'count': 0, 'hours': b['hours'], 'href': '#/settings?tab=backup'})
        except Exception:
            pass
    unread = len(unread_notes(conn, user))
    if unread:
        alerts.insert(0, {'key': 'shift', 'level': 'info', 'count': unread, 'href': ''})
    order = {'bad': 0, 'warn': 1, 'info': 2, 'ok': 3}
    out.sort(key=lambda r: (order.get(r['level'], 4), r['key'] == 'backup'))
    return {'date': t, 'tasks': out, 'alerts': alerts, 'count': sum(1 for r in out if r['level'] != 'ok')}


# ================================================================ التقويم التشغيلي
def calendar(conn, user, month=None):
    """لكل يوم من الشهر: حالة نموذج الزيوت (مُدخل/ناقص) والصيانات الوقائية المتوقعة"""
    t = today()
    month = text(month) or t[:7]
    try:
        y, m = int(month[:4]), int(month[5:7])
        datetime.date(y, m, 1)
    except (ValueError, TypeError):
        raise AppError('الشهر غير صحيح')
    n = _cal.monthrange(y, m)[1]
    first, last = '%04d-%02d-01' % (y, m), '%04d-%02d-%02d' % (y, m, n)
    days = {('%04d-%02d-%02d' % (y, m, d)): {} for d in range(1, n + 1)}
    out = {'month': '%04d-%02d' % (y, m), 'today': t, 'days': days, 'pm': [], 'oil': has(user, *OIL_PERMS), 'pm_on': has(user, *PM_PERMS)}
    if out['oil']:
        pts = oils.list_points(conn, active_only=True)
        entered = {}
        for r in all_rows(conn, "SELECT DISTINCT date, point_id FROM lube_entries WHERE status='active' AND date BETWEEN ? AND ? "
                                'UNION SELECT DISTINCT date, point_id FROM lube_days WHERE date BETWEEN ? AND ?', (first, last, first, last)):
            entered.setdefault(r['date'], set()).add(r['point_id'])
        end = min(last, add_days(t, -1))
        miss = {}
        if end >= first:
            span = (datetime.date.fromisoformat(end) - datetime.date.fromisoformat(first)).days + 1
            for r in oils.missing_forms(conn, date=end, days=span):
                miss.setdefault(r['date'], []).append(r['point'])
        for d, v in days.items():
            if d > t:
                continue
            e = len(entered.get(d, ()))
            if d in miss:
                v['oil'] = 'miss'
                v['oil_missing'] = miss[d]
            elif e:
                v['oil'] = 'ok'
            v['oil_points'] = e
        out['points'] = len(pts)
    if out['pm_on']:
        for r in pm.due_board(conn):
            d = r['est_date'] if r['state'] not in ('overdue', 'due') else t
            if d and first <= d <= last:
                days[d].setdefault('pm', []).append(r['code'])
            if r['state'] in ('overdue', 'due', 'soon'):
                out['pm'].append({'code': r['code'], 'level': r['next_level'], 'date': d or '', 'state': r['state'],
                                  'left': r['left_hours'], 'machine_id': r['machine_id']})
        out['pm'] = sorted(out['pm'], key=lambda x: (x['date'] or '9999', x['code']))[:6]
    return out


# ================================================================ خطوط الاتجاه للوحة التحكم
def trends(conn, user, days=30):
    """سلاسل يومية لآخر 30 يوماً (من الحركات الفعلية) لخطوط الاتجاه تحت مؤشرات لوحة التحكم"""
    t = today()
    start = add_days(t, -(days - 1))
    keys = [add_days(start, i) for i in range(days)]

    def series(sql, params):
        m = {r['d']: r['v'] or 0 for r in all_rows(conn, sql, params)}
        return [round(m.get(k, 0), 3) for k in keys]
    out = {'days': keys}
    out['issues_value'] = series("SELECT date AS d, SUM(CASE WHEN type='OUT' THEN total ELSE -total END) AS v FROM vouchers "
                                 "WHERE status='posted' AND type IN ('OUT','RET') AND date>=? GROUP BY date", (start,))
    out['issues_count'] = series("SELECT date AS d, COUNT(*) AS v FROM vouchers WHERE status='posted' AND type='OUT' AND date>=? GROUP BY date", (start,))
    out['receipts_count'] = series("SELECT date AS d, COUNT(*) AS v FROM vouchers WHERE status='posted' AND type='IN' AND date>=? GROUP BY date", (start,))
    out['prs_count'] = series("SELECT substr(created_at,1,10) AS d, COUNT(*) AS v FROM purchase_requests WHERE substr(created_at,1,10)>=? GROUP BY d", (start,))
    if not has(user, 'costs_view'):
        out.pop('issues_value')
    return out


# ================================================================ مذكرة تسليم الوردية
def _visible(user):
    return ('all', user['role']) if user['role'] not in ('admin', 'developer') else NOTE_ROLES + ('developer',)


def list_notes(conn, user, hours=24 * 7):
    since = (datetime.datetime.now() - datetime.timedelta(hours=hours)).isoformat(sep=' ', timespec='seconds')
    roles = _visible(user)
    rows = all_rows(conn, "SELECT n.*, (SELECT r.read_at FROM shift_note_reads r WHERE r.note_id=n.id AND r.user_id=?) AS read_at, "
                          "(SELECT COUNT(*) FROM shift_note_reads r WHERE r.note_id=n.id) AS reads FROM shift_notes n "
                          "WHERE n.status='active' AND n.created_at>=? AND (n.to_role IN (%s) OR n.author_id=?) ORDER BY n.id DESC LIMIT 100"
                    % ','.join('?' * len(roles)), (user['id'], since) + tuple(roles) + (user['id'],))
    return rows


def unread_notes(conn, user):
    return [r for r in list_notes(conn, user, NOTE_HOURS) if not r['read_at'] and r['author_id'] != user['id']]


def add_note(conn, user, data):
    body = text(data.get('body'), 4000)
    if not body:
        raise AppError('اكتب نص الملاحظة')
    if len(body) > 600:
        raise AppError('الملاحظة طويلة جداً (600 حرف على الأكثر)')
    pr = text(data.get('priority')) or 'info'
    role = text(data.get('to_role')) or 'all'
    if pr not in PRIORITIES:
        raise AppError('الأهمية غير صحيحة')
    if role not in NOTE_ROLES:
        raise AppError('المستلم غير صحيح')
    link = text(data.get('link'))
    if link and not link.startswith('#/'):
        link = ''
    cur = conn.execute('INSERT INTO shift_notes (created_at, author_id, author_name, body, priority, to_role, link, link_label) VALUES (?,?,?,?,?,?,?,?)',
                       (now_ts(), user['id'], user.get('full_name') or '', body, pr, role, link[:200], text(data.get('link_label'))[:80]))
    return {'id': cur.lastrowid}


def ack_notes(conn, user, data):
    ids = [i for i in (int_or_none(x) for x in (data.get('ids') or [])) if i]
    if not ids:
        raise AppError('لا توجد ملاحظات للتأكيد')
    vis = {r['id'] for r in list_notes(conn, user, 24 * 30)}
    n = 0
    for i in ids:
        if i in vis:
            conn.execute('INSERT OR IGNORE INTO shift_note_reads (note_id, user_id, read_at) VALUES (?,?,?)', (i, user['id'], now_ts()))
            n += 1
    return {'ok': True, 'acked': n}


def cancel_note(conn, user, nid):
    r = one(conn, 'SELECT * FROM shift_notes WHERE id=?', (nid,))
    if not r or r['status'] != 'active':
        raise AppError('الملاحظة غير موجودة', 404)
    if r['author_id'] != user['id'] and user['role'] not in ('admin', 'developer'):
        raise AppError('يحذف الملاحظة كاتبها أو مدير النظام فقط', 403)
    conn.execute("UPDATE shift_notes SET status='cancelled' WHERE id=?", (nid,))
    return {'ok': True}


# ================================================================ تفضيلات المستخدم
def get_pref(conn, user, key):
    if key not in PREF_KEYS:
        raise AppError('مفتاح غير معروف', 404)
    r = one(conn, 'SELECT value FROM user_prefs WHERE user_id=? AND key=?', (user['id'], key))
    try:
        return {'key': key, 'data': json.loads(r['value']) if r else None}
    except ValueError:
        return {'key': key, 'data': None}


def set_pref(conn, user, key, data):
    if key not in PREF_KEYS:
        raise AppError('مفتاح غير معروف', 404)
    v = json.dumps(data.get('data'), ensure_ascii=False)
    if len(v) > 4000:
        raise AppError('القيمة كبيرة جداً')
    conn.execute('INSERT INTO user_prefs (user_id, key, value, updated_at) VALUES (?,?,?,?) '
                 'ON CONFLICT(user_id, key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at', (user['id'], key, v, now_ts()))
    return {'ok': True}
