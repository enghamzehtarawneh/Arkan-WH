# -*- coding: utf-8 -*-
"""
حماية البيانات:
- نسخة احتياطية مضغوطة (zip يحتوي warehouse.db) تُفحص سلامتها بعد إنشائها.
- نسخة Excel كاملة تُفتح بدون النظام.
- نسخة إضافية إلى مجلد يحدده المستخدم (فلاشة / قرص آخر / مجلد OneDrive أو Google Drive).
- احتفاظ: كل نسخ آخر يومين، ثم نسخة لكل يوم لمدة 60 يوماً، ثم نسخة لكل شهر لمدة سنتين.
- استعادة من نسخة محفوظة أو من ملف مرفوع.
"""
import datetime
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import zipfile

from . import config, core, db, xlsx
from .core import VTYPES, AppError

NAME_RE = re.compile(r'^warehouse-(\d{8})-(\d{6})(?:-([a-z\-]+))?\.(zip|xlsx)$')
SPECIAL = ('manual', 'before-restore', 'before-reset')
STATE = {'last_backup': None, 'last_error': '', 'extra_error': '', 'extra_ok': None, 'integrity': 'unknown',
         'integrity_msg': '', 'marker': None}
_LOCK = threading.Lock()


def excel_dir():
    return os.path.join(config.BACKUP_DIR, 'excel')


def _now():
    return datetime.datetime.now()


def _settings():
    with db.read() as conn:
        return core.get_settings(conn)


def extra_dir(settings=None):
    if config.TRAINING:          # نسخة التدريب لا تنسخ إلى المجلد الإضافي أو الأرشيف أبداً
        return ''
    s = settings if settings is not None else _settings()
    return (s.get('backup_dir_extra') or '').strip()


def change_marker():
    with db.read() as conn:
        return (db.scalar(conn, 'SELECT COALESCE(MAX(id),0) FROM audit_log'),
                db.scalar(conn, 'SELECT COUNT(*) FROM audit_log'),
                db.scalar(conn, 'SELECT COALESCE(MAX(id),0) FROM stock_ledger'))


def verify_db(path):
    """فحص سلامة ملف قاعدة بيانات واحتواؤه على جداول النظام"""
    try:
        c = sqlite3.connect(path)
        try:
            res = c.execute('PRAGMA quick_check').fetchone()[0]
            tables = set(r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'"))
        finally:
            c.close()
    except sqlite3.DatabaseError as e:
        return False, 'ليس ملف قاعدة بيانات صالحاً (%s)' % e
    if res != 'ok':
        return False, 'فحص السلامة فشل: %s' % res
    missing = {'items', 'vouchers', 'voucher_lines', 'users', 'machines'} - tables
    if missing:
        return False, 'الملف لا يحتوي جداول النظام (%s)' % '، '.join(sorted(missing))
    return True, 'ok'


def check_integrity():
    if not os.path.exists(config.DB_PATH):
        STATE['integrity'], STATE['integrity_msg'] = 'ok', ''
        return True
    try:
        with db.read() as conn:
            res = conn.execute('PRAGMA quick_check').fetchone()[0]
    except sqlite3.DatabaseError as e:
        res = str(e)
    STATE['integrity'] = 'ok' if res == 'ok' else 'bad'
    STATE['integrity_msg'] = '' if res == 'ok' else res
    return res == 'ok'


def _parse(name):
    m = NAME_RE.match(name)
    if not m:
        return None
    try:
        return datetime.datetime.strptime(m.group(1) + m.group(2), '%Y%m%d%H%M%S'), (m.group(3) or 'auto')
    except ValueError:
        return None


def prune(folder, all_days=2, daily_days=60, monthly_months=24):
    if not os.path.isdir(folder):
        return
    files = []
    for f in os.listdir(folder):
        p = _parse(f)
        if p:
            files.append((p[0], p[1], f))
    files.sort(reverse=True)
    now = _now()
    keep, days, months = set(), set(), set()
    for dt, label, f in files:
        age = (now - dt).total_seconds() / 86400.0
        if age <= all_days or (label in SPECIAL and age <= 365):
            keep.add(f)
        elif age <= daily_days:
            if dt.date() not in days:
                days.add(dt.date())
                keep.add(f)
        elif age <= monthly_months * 31:
            if (dt.year, dt.month) not in months:
                months.add((dt.year, dt.month))
                keep.add(f)
    for dt, label, f in files:
        if f not in keep:
            try:
                os.remove(os.path.join(folder, f))
            except OSError:
                pass


def list_files(folder, ext):
    out = []
    if not os.path.isdir(folder):
        return out
    for f in os.listdir(folder):
        p = _parse(f)
        if p and f.endswith('.' + ext):
            st = os.stat(os.path.join(folder, f))
            out.append({'name': f, 'size': st.st_size, 'date': p[0].strftime('%Y-%m-%d %H:%M'), 'label': p[1]})
    out.sort(key=lambda x: x['name'], reverse=True)
    return out


def file_path(name, kind='zip'):
    p = _parse(name or '')
    if not p or not name.endswith('.' + kind):
        return None
    folder = config.BACKUP_DIR if kind == 'zip' else excel_dir()
    full = os.path.join(folder, name)
    return full if os.path.isfile(full) else None


def _sync_attachments(extra):
    src = config.ATTACH_DIR
    if not os.path.isdir(src):
        return
    dst = os.path.join(extra, 'attachments')
    os.makedirs(dst, exist_ok=True)
    for f in os.listdir(src):
        s, d = os.path.join(src, f), os.path.join(dst, f)
        if os.path.isfile(s) and not os.path.exists(d):
            shutil.copy2(s, d)


def _sync_archive(extra, settings=None):
    """نسخة من أرشيف المستودع (السندات والفواتير وطلبات الشراء وإنجازات العمل) في المجلد الإضافي — الجديد والمعدّل فقط"""
    s = settings or _settings()
    src = (s.get('archive_dir') or '').strip()
    if not src or not os.path.isdir(src):
        return 0
    dst_root = os.path.join(extra, 'أرشيف المستودع')
    if os.path.abspath(dst_root).startswith(os.path.abspath(src)):
        return 0
    n = 0
    for root, _dirs, files in os.walk(src):
        rel = os.path.relpath(root, src)
        dst = os.path.join(dst_root, rel) if rel != '.' else dst_root
        for f in files:
            sp, dp = os.path.join(root, f), os.path.join(dst, f)
            try:
                st = os.stat(sp)
                if os.path.exists(dp):
                    dt = os.stat(dp)
                    if dt.st_size == st.st_size and int(dt.st_mtime) >= int(st.st_mtime):
                        continue
                os.makedirs(dst, exist_ok=True)
                shutil.copy2(sp, dp)
                n += 1
            except OSError:
                continue
    return n


SECRET_SETTINGS = ('ai_api_key', 'ntfy_token')


def strip_secrets(conn):
    """النسخة الاحتياطية تخرج من الجهاز (فلاشة/مجلد مشترك): بلا جلسات دخول ولا مفاتيح خدمات خارجية"""
    conn.execute('DELETE FROM sessions')
    conn.execute("DELETE FROM login_fails") if conn.execute("SELECT 1 FROM sqlite_master WHERE name='login_fails'").fetchone() else None
    conn.execute("UPDATE settings SET value='' WHERE key IN (%s)" % ','.join('?' * len(SECRET_SETTINGS)), SECRET_SETTINGS)
    conn.commit()


def _current_secrets():
    try:
        with db.read() as conn:
            s = core.get_settings(conn)
        return {k: s.get(k) or '' for k in SECRET_SETTINGS}
    except Exception:
        return {}


def make_backup(label='auto', excel=True):
    """ينشئ نسخة مضغوطة مفحوصة + نسخة Excel، وينسخهما إلى المجلد الإضافي إن وُجد"""
    with _LOCK:
        config.ensure_dirs()
        os.makedirs(excel_dir(), exist_ok=True)
        if not os.path.exists(config.DB_PATH):
            return None
        stamp = _now().strftime('%Y%m%d-%H%M%S')
        label = re.sub(r'[^a-z\-]', '', (label or 'auto').lower()) or 'auto'
        base = 'warehouse-%s-%s' % (stamp, label)
        zname = base + '.zip'
        tmpdir = tempfile.mkdtemp(prefix='wms_bk_')
        try:
            tmp_db = os.path.join(tmpdir, 'warehouse.db')
            with db.WRITE_LOCK:
                src = db.connect()
                dst = sqlite3.connect(tmp_db)
                try:
                    src.backup(dst)
                    strip_secrets(dst)
                finally:
                    dst.close()
                    src.close()
            ok, msg = verify_db(tmp_db)
            if not ok:
                STATE['last_error'] = 'النسخة لم تجتز فحص السلامة: %s' % msg
                raise AppError(STATE['last_error'])
            zpath = os.path.join(config.BACKUP_DIR, zname)
            with zipfile.ZipFile(zpath + '.part', 'w', zipfile.ZIP_DEFLATED) as z:
                z.write(tmp_db, 'warehouse.db')
                z.writestr('اقرأني.txt', (
                    'نسخة احتياطية من نظام إدارة المستودع\r\n'
                    'التاريخ: %s\r\n\r\n'
                    'للاستعادة من داخل النظام: الإعدادات ← النسخ الاحتياطي ← استعادة من ملف.\r\n'
                    'للاستعادة يدوياً: أغلق النظام، فك ضغط هذا الملف، وضع warehouse.db مكان الملف الموجود في مجلد data، ثم شغّل النظام.\r\n'
                    % _now().strftime('%Y-%m-%d %H:%M')).encode('utf-8'))
            os.replace(zpath + '.part', zpath)
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
        xname = None
        if excel:
            try:
                data = excel_snapshot()
                xname = base + '.xlsx'
                with open(os.path.join(excel_dir(), xname), 'wb') as f:
                    f.write(data)
            except Exception as e:
                STATE['last_error'] = 'تعذر إنشاء نسخة Excel: %s' % e
                xname = None
        extra = extra_dir()
        if extra:
            try:
                os.makedirs(extra, exist_ok=True)
                shutil.copy2(zpath, os.path.join(extra, zname))
                if xname:
                    os.makedirs(os.path.join(extra, 'excel'), exist_ok=True)
                    shutil.copy2(os.path.join(excel_dir(), xname), os.path.join(extra, 'excel', xname))
                _sync_attachments(extra)
                _sync_archive(extra)
                prune(extra, all_days=1, daily_days=14, monthly_months=12)
                prune(os.path.join(extra, 'excel'), all_days=1, daily_days=14, monthly_months=12)
                STATE['extra_error'], STATE['extra_ok'] = '', _now().strftime('%Y-%m-%d %H:%M')
            except Exception as e:
                STATE['extra_error'] = 'تعذر النسخ إلى المجلد الإضافي (%s): %s' % (extra, e)
        prune(config.BACKUP_DIR)
        prune(excel_dir(), all_days=1, daily_days=30, monthly_months=12)
        STATE['last_backup'] = _now().strftime('%Y-%m-%d %H:%M')
        if not STATE['last_error'].startswith('تعذر إنشاء نسخة Excel') or xname:
            STATE['last_error'] = ''
        try:
            STATE['marker'] = change_marker()
        except Exception:
            pass
        return {'name': zname, 'excel': xname, 'extra': bool(extra) and not STATE['extra_error']}


def hours_since_last():
    files = list_files(config.BACKUP_DIR, 'zip')
    if not files:
        return None
    st = os.stat(os.path.join(config.BACKUP_DIR, files[0]['name']))
    return (time.time() - st.st_mtime) / 3600.0


def scheduler_loop():
    while True:
        time.sleep(600)
        try:
            s = _settings()
            try:
                interval = max(float(s.get('backup_interval_hours') or 4), 0.5)
            except ValueError:
                interval = 4
            age = hours_since_last()
            marker = change_marker()
            if (age is None or age >= interval) and marker != STATE['marker']:
                make_backup('auto')
            elif age is not None and age >= 24 and marker != STATE['marker']:
                make_backup('auto')
        except Exception as e:
            STATE['last_error'] = 'فشل النسخ التلقائي: %s' % e
            try:
                with open(config.LOG_PATH, 'a', encoding='utf-8') as f:
                    f.write('[%s] auto backup: %s\n' % (_now().isoformat(timespec='seconds'), e))
            except Exception:
                pass


def restore(source_path, user):
    """استعادة قاعدة البيانات من ملف zip أو db بعد فحصه، مع أخذ نسخة أمان من الوضع الحالي"""
    tmpdir = tempfile.mkdtemp(prefix='wms_rs_')
    try:
        cand = source_path
        if zipfile.is_zipfile(source_path):
            with zipfile.ZipFile(source_path) as z:
                names = [n for n in z.namelist() if n.lower().endswith('.db')]
                if not names:
                    raise AppError('ملف الـ zip لا يحتوي قاعدة بيانات')
                info = z.getinfo(names[0])
                if info.file_size > 4 * 1024 * 1024 * 1024:
                    raise AppError('الملف كبير جداً')
                cand = os.path.join(tmpdir, 'restore.db')
                with z.open(info) as zf, open(cand, 'wb') as out:
                    shutil.copyfileobj(zf, out)
        ok, msg = verify_db(cand)
        if not ok:
            raise AppError('لا يمكن الاستعادة: %s' % msg)
        keep = _current_secrets()      # النسخ لا تحمل مفاتيح الخدمات: تبقى مفاتيح هذا الجهاز كما هي بعد الاستعادة
        safety = make_backup('before-restore', excel=False)
        with db.WRITE_LOCK:
            src = sqlite3.connect(cand)
            dst = db.connect()
            try:
                src.backup(dst)
            finally:
                src.close()
                dst.close()
        db.init()
        check_integrity()
        with db.tx() as conn:
            for k, v in keep.items():
                if v and not core.get_settings(conn).get(k):
                    core.set_setting(conn, k, v)
            if (user or {}).get('token_key') and conn.execute('SELECT 1 FROM users WHERE id=? AND active=1', (user['id'],)).fetchone():
                conn.execute('INSERT OR IGNORE INTO sessions(token, user_id, created_at, last_seen) VALUES (?,?,?,?)',
                             (user['token_key'], user['id'], core.now_ts(), core.now_ts()))   # من نفّذ الاستعادة يبقى داخل النظام
            core.audit(conn, user, 'restore', 'system', None, 'استعادة قاعدة البيانات — نسخة أمان قبل الاستعادة: %s'
                       % (safety['name'] if safety else '-'))
        STATE['marker'] = None
        try:
            from . import replica
            replica.after_restore()
        except Exception:
            pass
        return {'ok': True, 'safety_backup': safety['name'] if safety else None}
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def open_folder(path):
    os.makedirs(path, exist_ok=True)
    if sys.platform.startswith('win'):
        os.startfile(path)  # noqa
    elif sys.platform == 'darwin':
        subprocess.Popen(['open', path])
    else:
        subprocess.Popen(['xdg-open', path])


def status():
    s = _settings()
    extra = extra_dir(s)
    age = hours_since_last()
    warn = []
    if STATE['integrity'] == 'bad':
        warn.append('فحص سلامة قاعدة البيانات أظهر مشكلة — استعد آخر نسخة سليمة')
    if age is None or age > 48:
        warn.append('لم تُؤخذ نسخة احتياطية منذ أكثر من يومين')
    if STATE['extra_error']:
        warn.append(STATE['extra_error'])
    if STATE['last_error']:
        warn.append(STATE['last_error'])
    if not extra:
        warn.append('لم يُحدد مجلد نسخ إضافي خارج هذا الجهاز (فلاشة أو قرص آخر أو مجلد سحابي)')
    return {'last_backup': STATE['last_backup'], 'hours_since_last': age, 'integrity': STATE['integrity'],
            'integrity_msg': STATE['integrity_msg'], 'extra_dir': extra, 'extra_ok': STATE['extra_ok'],
            'extra_error': STATE['extra_error'], 'last_error': STATE['last_error'], 'warnings': warn,
            'data_dir': config.DATA_DIR, 'db_path': config.DB_PATH, 'backup_dir': config.BACKUP_DIR,
            'excel_dir': excel_dir(), 'interval_hours': s.get('backup_interval_hours') or '4',
            'db_size': os.path.getsize(config.DB_PATH) if os.path.exists(config.DB_PATH) else 0}


# ---------------------------------------------------------------- نسخة Excel الكاملة
def _col(label, t='text'):
    return {'label': label, 'type': t}


def excel_snapshot():
    with db.read() as conn:
        s = core.get_settings(conn)
        head = ' — '.join(x for x in (s.get('company_name'), s.get('project_name')) if x)
        sub = [s.get('company_name_en') or '', 'نسخة Excel كاملة من نظام إدارة المستودع', 'تاريخ النسخة: %s' % _now().strftime('%Y-%m-%d %H:%M')]
        sheets = []

        items = db.all_rows(conn, "SELECT i.part_no, i.name, i.name_en, COALESCE(c.name,'') AS category, i.unit, i.location, i.qty, "
                                  "i.avg_cost, i.qty*i.avg_cost AS value, i.min_qty, i.max_qty, i.last_cost, i.brand, i.models, "
                                  "i.alt_part_nos, CASE WHEN i.active=1 THEN 'فعال' ELSE 'موقوف' END AS st, i.notes FROM items i "
                                  "LEFT JOIN categories c ON c.id=i.category_id ORDER BY i.part_no")
        sheets.append({'name': 'الأصناف والأرصدة', 'title': head or 'الأصناف والأرصدة', 'subtitle': sub,
                       'columns': [_col('رقم القطعة'), _col('اسم الصنف'), _col('الاسم بالإنجليزي'), _col('الفئة'), _col('الوحدة'),
                                   _col('الموقع'), _col('الرصيد', 'qty'), _col('متوسط التكلفة', 'money'), _col('القيمة', 'money'),
                                   _col('حد الطلب', 'qty'), _col('الحد الأعلى', 'qty'), _col('آخر سعر شراء', 'money'), _col('الماركة'),
                                   _col('الموديلات'), _col('أرقام بديلة'), _col('الحالة'), _col('ملاحظات')],
                       'rows': [list(r.values()) for r in items],
                       'footer': ['الإجمالي', '', '', '', '', '', '', '', sum(r['value'] for r in items)]})

        mv = db.all_rows(conn, "SELECT v.no, v.type, v.date, v.time, v.status, COALESCE(m.code, 'نقطة: ' || lp.name, '') AS machine, COALESCE(m.type,'') AS mtype, "
                               "COALESCE(s.name,'') AS supplier, COALESCE(inv.invoice_no,'') AS inv, i.part_no, i.name, "
                               "CASE WHEN v.type='RET' THEN -vl.qty ELSE vl.qty END AS qty, i.unit, vl.unit_cost, "
                               "CASE WHEN v.type='RET' THEN -vl.total ELSE vl.total END AS total, COALESCE(u.full_name,'') AS by_user, "
                               "v.receiver_name, COALESCE(p.no,'') AS pr, v.hour_meter, v.reason, v.notes, "
                               "v.created_at, COALESCE(cu.full_name,'') AS cancelled_by, v.cancel_reason "
                               "FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id JOIN items i ON i.id=vl.item_id "
                               "LEFT JOIN machines m ON m.id=v.machine_id LEFT JOIN lube_points lp ON lp.id=v.lube_point_id "
                               "LEFT JOIN suppliers s ON s.id=v.supplier_id "
                               "LEFT JOIN invoices inv ON inv.id=v.invoice_id LEFT JOIN users u ON u.id=v.created_by "
                               "LEFT JOIN users cu ON cu.id=v.cancelled_by "
                               "LEFT JOIN purchase_requests p ON p.id=v.pr_id ORDER BY v.date, v.time, v.id, vl.id")
        for r in mv:
            r['type'] = VTYPES.get(r['type'], r['type'])
            r['status'] = 'مرحّل' if r['status'] == 'posted' else 'ملغى'
        sheets.append({'name': 'كل الحركات', 'title': 'كل حركات المستودع (إدخال، صرف، إرجاع، تسوية)', 'subtitle': sub,
                       'columns': [_col('رقم السند'), _col('النوع'), _col('التاريخ'), _col('الوقت'), _col('الحالة'), _col('الآلية / النقطة'),
                                   _col('نوع الآلية'), _col('المورد'), _col('رقم الفاتورة'), _col('رقم القطعة'), _col('الصنف'),
                                   _col('الكمية', 'qty'), _col('الوحدة'), _col('تكلفة الوحدة', 'money'), _col('الإجمالي', 'money'),
                                   _col('بواسطة'), _col('المستلم'), _col('طلب الشراء'), _col('عداد الساعات', 'number'),
                                   _col('السبب'), _col('ملاحظات'), _col('وقت التسجيل الفعلي'), _col('ألغاه'), _col('سبب الإلغاء')],
                       'rows': [list(r.values()) for r in mv]})

        # مصاريف الآليات حسب الشهر
        mc = db.all_rows(conn, "SELECT m.code, m.type, m.model, substr(v.date,1,7) AS month, "
                               "SUM(CASE WHEN v.type='OUT' THEN v.total ELSE -v.total END) AS total FROM vouchers v "
                               "JOIN machines m ON m.id=v.machine_id WHERE v.status='posted' AND v.type IN ('OUT','RET') "
                               "GROUP BY m.id, month ORDER BY m.code, month")
        months = sorted(set(r['month'] for r in mc))
        piv = {}
        for r in mc:
            row = piv.setdefault(r['code'], {'type': r['type'], 'model': r['model'], 'm': {}})
            row['m'][r['month']] = r['total']
        prow = [[code, v['type'], v['model']] + [v['m'].get(mo, 0) for mo in months] + [sum(v['m'].values())]
                for code, v in sorted(piv.items())]
        sheets.append({'name': 'مصاريف الآليات شهرياً', 'title': 'صافي تكلفة المواد المصروفة لكل آلية حسب الشهر', 'subtitle': sub,
                       'columns': [_col('رقم الآلية'), _col('النوع'), _col('الموديل')] + [_col(mo, 'money') for mo in months]
                                  + [_col('الإجمالي', 'money')],
                       'rows': prow,
                       'footer': ['الإجمالي', '', ''] + [sum(r[3 + i] for r in prow) for i in range(len(months))]
                                 + [sum(r[-1] for r in prow)]})

        ms = db.all_rows(conn, "SELECT code, CASE fleet WHEN 'support' THEN 'مساندة وسيارات' WHEN 'cost_center' THEN 'مركز كلفة' ELSE 'ثقيلة' END, "
                               "type, make, model, plate_no, serial_no, site, year, hour_meter, CASE meter_unit WHEN 'km' THEN 'كم' ELSE 'ساعة' END, "
                               "status, notes, CASE WHEN active=1 THEN 'فعالة' ELSE 'موقوفة' END FROM machines ORDER BY fleet, code")
        sheets.append({'name': 'الآليات', 'title': 'الآليات والسيارات ومراكز الكلفة', 'columns': [
            _col('رقم الآلية'), _col('المجموعة'), _col('النوع'), _col('الشركة الصانعة'), _col('الموديل'), _col('رقم اللوحة'),
            _col('الرقم التسلسلي'), _col('الموقع'), _col('سنة الصنع', 'number'), _col('العداد', 'number'), _col('وحدة العداد'),
            _col('الحالة'), _col('ملاحظات'), _col('فعالة')], 'rows': [list(r.values()) for r in ms]})

        from . import units as um
        tr = um.list_units(conn, {'kind': 'tire', 'limit': 5000})
        sheets.append({'name': 'سجل الإطارات', 'title': 'سجل الإطارات (لكل إطار رقمه التسلسلي)', 'columns': [
            _col('رقم السجل'), _col('S/N'), _col('المقاس'), _col('النوع/الماركة'), _col('سنة الصنع'), _col('الحالة'), _col('الوضع'),
            _col('الآلية الحالية'), _col('الموقع على الآلية'), _col('تاريخ التركيب'), _col('عداد التركيب', 'number'),
            _col('ساعات العمل الكلية', 'number'), _col('التكلفة', 'money'), _col('تكلفة الإصلاحات', 'money'), _col('تكلفة الساعة', 'money')],
            'rows': [[r['no'], r['serial_no'], r['size'], r['brand'], r['mfg_year'], um.UNIT_STATUS.get(r['status']),
                      um.CONDITIONS.get(r['condition']), r['machine_code'] or '', r['position'], r['mount_date'], r['mount_hour_meter'],
                      r['life_hours'], r['cost'], r['repair_cost'], r['cost_per_hour']] for r in tr]})
        pr_ = um.list_units(conn, {'kind': 'part', 'limit': 5000})
        sheets.append({'name': 'القطع المستعملة', 'title': 'القطع المستعملة', 'columns': [
            _col('رقم السجل'), _col('رقم القطعة'), _col('الوصف'), _col('S/N'), _col('مفكوكة من'), _col('تاريخ التسجيل'),
            _col('السبب'), _col('الحالة'), _col('الوضع'), _col('الآلية الحالية'), _col('تكلفة الإصلاحات', 'money')],
            'rows': [[r['no'], r['part_no'], r['description'], r['serial_no'], r['source_machine'] or '', r['reg_date'], r['reg_reason'],
                      um.UNIT_STATUS.get(r['status']), um.CONDITIONS.get(r['condition']), r['machine_code'] or '', r['repair_cost']] for r in pr_]})
        rp = um.repairs(conn, {})['rows']
        sheets.append({'name': 'الإصلاحات', 'title': 'سجل الإصلاحات وجودتها', 'columns': [
            _col('رقم الإصلاح'), _col('القطعة/الإطار'), _col('S/N'), _col('الورشة'), _col('تاريخ الإرسال'), _col('الحالة'),
            _col('تاريخ العودة'), _col('رقم إنجاز العمل'), _col('رقم الفاتورة'), _col('التكلفة', 'money'), _col('رُكّبت على'),
            _col('عداد التركيب', 'number'), _col('عداد العطل التالي', 'number'), _col('عمر الإصلاح (ساعة)', 'number')],
            'rows': [[r['ref_no'], r['part_no'] or r['description'], r['serial_no'], r['vendor_name'], r['date'],
                      um.REPAIR_STATUS.get(r['status']), r['return_date'], r['job_no'], r['invoice_no'], r['cost'],
                      r['install_machine'] or '', r['install_hm'], r['fail_hm'], r['life_hours']] for r in rp]})

        prs = db.all_rows(conn, "SELECT p.no, p.date, p.status, p.priority, p.requested_by, COALESCE(m.code,'') AS machine, "
                                "COALESCE(s.name,'') AS supplier, pl.part_no, pl.description, pl.qty, pl.unit, pl.received_qty, pl.est_price, p.notes "
                                "FROM purchase_requests p JOIN pr_lines pl ON pl.pr_id=p.id LEFT JOIN machines m ON m.id=p.machine_id "
                                "LEFT JOIN suppliers s ON s.id=p.supplier_id ORDER BY p.date, p.id, pl.id")
        for r in prs:
            r['status'] = core.PR_STATUS.get(r['status'], r['status'])
            r['priority'] = core.PRIORITIES.get(r['priority'], r['priority'])
        sheets.append({'name': 'طلبات الشراء', 'title': 'طلبات الشراء (سطر لكل صنف)', 'columns': [
            _col('رقم الطلب'), _col('التاريخ'), _col('الحالة'), _col('الأولوية'), _col('طلب بواسطة'), _col('الآلية'), _col('المورد'),
            _col('رقم القطعة'), _col('الوصف'), _col('الكمية', 'qty'), _col('الوحدة'), _col('المستلم منها', 'qty'),
            _col('سعر تقديري', 'money'), _col('ملاحظات')], 'rows': [list(r.values()) for r in prs]})

        invs = db.all_rows(conn, "SELECT s.name, i.invoice_no, i.date, CASE WHEN i.status='cancelled' THEN 'ملغاة' ELSE '' END, i.amount, i.tax, i.total, "
                                 "COALESCE(p.no,'') AS pr, "
                                 "(SELECT COALESCE(SUM(total),0) FROM vouchers WHERE invoice_id=i.id AND status='posted') AS received, i.notes "
                                 "FROM invoices i JOIN suppliers s ON s.id=i.supplier_id LEFT JOIN purchase_requests p ON p.id=i.pr_id "
                                 "ORDER BY i.date, i.id")
        sheets.append({'name': 'الفواتير', 'title': 'فواتير الموردين', 'columns': [
            _col('المورد'), _col('رقم الفاتورة'), _col('التاريخ'), _col('الحالة'), _col('القيمة قبل الضريبة', 'money'),
            _col('الضريبة', 'money'), _col('الإجمالي', 'money'), _col('طلب الشراء'),
            _col('قيمة المواد المستلمة', 'money'), _col('ملاحظات')], 'rows': [list(r.values()) for r in invs]})

        emps = db.all_rows(conn, "SELECT name, job_title, department, phone, CASE WHEN active=1 THEN 'فعال' ELSE 'موقوف' END FROM employees ORDER BY name")
        sheets.append({'name': 'الموظفون', 'title': 'الموظفون والفنيون', 'columns': [
            _col('الاسم'), _col('المسمى'), _col('القسم'), _col('الهاتف'), _col('الحالة')], 'rows': [list(r.values()) for r in emps]})
        sups = db.all_rows(conn, "SELECT name, contact, phone, email, address, notes FROM suppliers ORDER BY name")
        sheets.append({'name': 'الموردون', 'title': 'الموردون', 'columns': [
            _col('المورد'), _col('جهة الاتصال'), _col('الهاتف'), _col('البريد'), _col('العنوان'), _col('ملاحظات')],
            'rows': [list(r.values()) for r in sups]})

        # الزيوت: النموذج اليومي وسحب الزيت العادم (أرشيف مقروء خارج قاعدة البيانات)
        le = db.all_rows(conn, "SELECT e.date, COALESCE(pt.name,'') AS point, m.code, e.hour_meter, e.compartment, f.name AS fluid, e.kind, e.liters, "
                               "e.waste_liters, e.cost, e.reason, e.status, e.cancel_reason, COALESCE(u.full_name,'') AS by_user "
                               "FROM lube_entries e JOIN machines m ON m.id=e.machine_id JOIN fluids f ON f.id=e.fluid_id "
                               "LEFT JOIN lube_points pt ON pt.id=e.point_id LEFT JOIN users u ON u.id=e.user_id ORDER BY e.date, e.id")
        kinds = {'change': 'غيار دوري', 'repair': 'إصلاح', 'flush': 'فلاشنغ', 'topup': 'إضافة'}
        for r in le:
            r['kind'] = kinds.get(r['kind'], r['kind'])
            r['status'] = 'فعّال' if r['status'] == 'active' else 'ملغى'
        sheets.append({'name': 'الزيوت اليومية', 'title': 'نماذج الزيوت اليومية (لتر لكل آلية وحجرة)', 'columns': [
            _col('التاريخ'), _col('نقطة التزويد'), _col('الآلية'), _col('العداد', 'number'), _col('الحجرة'), _col('السائل'), _col('النوع'),
            _col('لتر', 'number'), _col('عادم لتر', 'number'), _col('الكلفة', 'money'), _col('السبب'), _col('الحالة'), _col('سبب الإلغاء'), _col('أدخله')],
            'rows': [list(r.values()) for r in le]})
        wp = db.all_rows(conn, "SELECT p.date, p.site, p.tank, p.liters, p.weight_kg, p.liters_eff, p.est_before, p.full_empty, p.party, p.ref, p.notes, "
                               "p.status, p.cancel_reason FROM waste_pickups p ORDER BY p.date, p.id")
        for r in wp:
            r['tank'] = 'أسود (زيت محرك)' if r['tank'] == 'black' else 'غير أسود'
            r['full_empty'] = 'تفريغ كامل' if r['full_empty'] else 'سحب جزئي'
            r['status'] = 'فعّال' if r['status'] == 'active' else 'ملغى'
        sheets.append({'name': 'سحب الزيت العادم', 'title': 'سحب وتفريغ خزانات الزيت العادم', 'columns': [
            _col('التاريخ'), _col('الخام'), _col('الخزان'), _col('لتر', 'number'), _col('كغ', 'number'), _col('المعتمد لتر', 'number'),
            _col('التقدير قبل السحب', 'number'), _col('النوع'), _col('الجهة المستلمة'), _col('المرجع'), _col('ملاحظات'), _col('الحالة'), _col('سبب الإلغاء')],
            'rows': [list(r.values()) for r in wp]})
        atts = db.all_rows(conn, 'SELECT a.entity, a.entity_id, a.filename, a.stored, a.size, a.uploaded_at, COALESCE(u.full_name,\'\') '
                                 'FROM attachments a LEFT JOIN users u ON u.id=a.uploaded_by ORDER BY a.id')
        names = {'voucher': 'سند', 'pr': 'طلب شراء', 'invoice': 'فاتورة', 'wo': 'أمر عمل'}
        for r in atts:
            r['entity'] = names.get(r['entity'], r['entity'])
        sheets.append({'name': 'المرفقات', 'title': 'المرفقات — الملفات محفوظة في مجلد data/attachments بالاسم المخزن', 'columns': [
            _col('الجهة'), _col('رقم السجل', 'number'), _col('اسم الملف الأصلي'), _col('اسم الملف المخزن'), _col('الحجم (بايت)', 'number'),
            _col('تاريخ الرفع'), _col('رفعه')], 'rows': [list(r.values()) for r in atts]})
    return xlsx.build(sheets)
