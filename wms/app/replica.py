# -*- coding: utf-8 -*-
"""الجهاز الاحتياطي اللحظي (Hot Standby)

الرئيسي: كل تغيير في أي جدول يُسجَّل بمشغّلات (Triggers) في جدول _repl_log برقم تسلسلي.
الاحتياطي: يسحب التغييرات كل ثانية ويطبّقها بنفس الترتيب، ويسحب ملفات المرفقات ويتحقق من بصمتها،
ويقارن بصمة البيانات دورياً، ويأخذ نسخة كاملة عند أي فجوة أو اختلاف. الاحتياطي للقراءة فقط حتى «ترقيته إلى رئيسي».
حالة الدور والمفتاح محفوظة في ملف replica.json داخل مجلد البيانات (لا تُنسخ مع القاعدة).
"""
import hashlib
import hmac
import http.client
import json
import os
import secrets
import sqlite3
import ssl
import tempfile
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime

from . import config, db

SKIP = {'_repl_log', 'login_fails', 'sqlite_sequence', 'sessions'}   # الجلسات محلية لكل جهاز ولا تُنقل عبر الشبكة
NO_DIGEST = SKIP
PULL_EVERY = 1.0
DIGEST_EVERY = 6 * 3600
KEEP_LOG_HOURS = 72
_STATE_LOCK = threading.Lock()
RUN = {'thread': None, 'stop': False, 'last_ok': None, 'last_error': '', 'lag': None, 'primary_seq': None,
       'last_digest': None, 'digest_ok': None, 'full_syncs': 0, 'files_pending': 0, 'standby_seen': None,
       'standby_ip': '', 'standby_seq': None, 'version_mismatch': ''}


def _path():
    return os.path.join(config.DATA_DIR, 'replica.json')


def state():
    try:
        with open(_path(), encoding='utf-8-sig') as f:
            s = json.load(f)
    except (OSError, ValueError):
        s = {}
    s.setdefault('role', 'primary')
    s.setdefault('enabled', False)
    s.setdefault('token', '')
    s.setdefault('epoch', '')
    s.setdefault('primary_url', '')
    s.setdefault('last_seq', 0)
    return s


def save_state(s):
    with _STATE_LOCK:
        tmp = _path() + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(s, f, ensure_ascii=False, indent=1)
        os.replace(tmp, _path())


def role():
    return state()['role']


def is_standby():
    return role() == 'standby'


def _now():
    return datetime.now().isoformat(timespec='seconds')


# ------------------------------------------------------------------ الرئيسي: المشغّلات وسجل التغييرات
def _tables(conn):
    return [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
            if r[0] not in SKIP]


def _cols(conn, t):
    return [r[1] for r in conn.execute('PRAGMA table_info("%s")' % t).fetchall()]


def drop_triggers(conn):
    for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE '_repl_%'").fetchall():
        conn.execute('DROP TRIGGER IF EXISTS "%s"' % name)


def install_triggers(conn):
    """تُعاد كل مرة عند التشغيل بعد ترقية القاعدة، فتشمل أي جدول أو عمود جديد"""
    conn.execute('CREATE TABLE IF NOT EXISTS _repl_log (seq INTEGER PRIMARY KEY AUTOINCREMENT, tbl TEXT NOT NULL, op TEXT NOT NULL, '
                 'rid INTEGER NOT NULL, data TEXT, ts TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)')
    drop_triggers(conn)
    for t in _tables(conn):
        cols = _cols(conn, t)
        def obj(alias):
            return 'json_object(%s)' % ', '.join("'%s', %s.\"%s\"" % (c, alias, c) for c in cols)
        conn.execute('CREATE TRIGGER "_repl_%s_i" AFTER INSERT ON "%s" BEGIN INSERT INTO _repl_log(tbl, op, rid, data) VALUES (\'%s\', \'U\', NEW.rowid, %s); END'
                     % (t, t, t, obj('NEW')))
        conn.execute('CREATE TRIGGER "_repl_%s_u" AFTER UPDATE ON "%s" BEGIN '
                     'INSERT INTO _repl_log(tbl, op, rid, data) SELECT \'%s\', \'D\', OLD.rowid, NULL WHERE OLD.rowid <> NEW.rowid; '
                     'INSERT INTO _repl_log(tbl, op, rid, data) VALUES (\'%s\', \'U\', NEW.rowid, %s); END' % (t, t, t, t, obj('NEW')))
        conn.execute('CREATE TRIGGER "_repl_%s_d" AFTER DELETE ON "%s" BEGIN INSERT INTO _repl_log(tbl, op, rid, data) VALUES (\'%s\', \'D\', OLD.rowid, %s); END'
                     % (t, t, t, obj('OLD')))


def setup(conn):
    """عند تشغيل الخادم: الرئيسي المفعّل يثبّت المشغّلات، والاحتياطي يزيلها (لا يسجّل شيئاً)"""
    s = state()
    if s['role'] == 'primary' and s['enabled']:
        install_triggers(conn)
    else:
        drop_triggers(conn)


def enable(user):
    if config.TRAINING:
        raise db_error('نسخة التدريب لا تعمل مع جهاز احتياطي')
    s = state()
    if s['role'] != 'primary':
        raise db_error('هذا الجهاز احتياطي — التفعيل يكون على الجهاز الرئيسي')
    s['enabled'] = True
    s['token'] = s.get('token') or secrets.token_urlsafe(24)
    s['epoch'] = secrets.token_hex(6)
    save_state(s)
    with db.tx() as conn:
        install_triggers(conn)
    return status()


def new_token():
    s = state()
    s['token'] = secrets.token_urlsafe(24)
    save_state(s)
    return status()


def disable():
    s = state()
    s['enabled'] = False
    save_state(s)
    with db.tx() as conn:
        drop_triggers(conn)
        conn.execute('DELETE FROM _repl_log') if conn.execute("SELECT 1 FROM sqlite_master WHERE name='_repl_log'").fetchone() else None
    return status()


def after_restore():
    """بعد استعادة نسخة احتياطية على الرئيسي: عهد جديد، فيأخذ الاحتياطي نسخة كاملة"""
    s = state()
    if s['role'] == 'primary' and s['enabled']:
        s['epoch'] = secrets.token_hex(6)
        save_state(s)
        with db.tx() as conn:
            install_triggers(conn)


class db_error(Exception):
    pass


def check_token(tok):
    s = state()
    return bool(s['role'] == 'primary' and s['enabled'] and s['token'] and tok and hmac.compare_digest(str(tok), s['token']))


def _max_seq(conn):
    r = conn.execute("SELECT 1 FROM sqlite_master WHERE name='_repl_log'").fetchone()
    return (conn.execute('SELECT COALESCE(MAX(seq), 0) FROM _repl_log').fetchone()[0]) if r else 0


def changes(since, upto=None, limit=3000, client_ip=''):
    """يُستدعى على الرئيسي من الاحتياطي"""
    s = state()
    with db.read() as conn:
        conn.execute('BEGIN')
        top = _max_seq(conn)
        lo = conn.execute('SELECT MIN(seq) FROM _repl_log').fetchone()[0] if top else None
        gap = bool(since and lo and since < lo - 1) or since > top
        q = 'SELECT seq, tbl, op, rid, data FROM _repl_log WHERE seq > ?' + (' AND seq <= ?' if upto else '') + ' ORDER BY seq LIMIT ?'
        rows = [] if gap else [list(r) for r in conn.execute(q, (since, upto, limit) if upto else (since, limit)).fetchall() if r[1] not in SKIP]
        conn.execute('COMMIT')
    RUN['standby_seen'] = time.time()
    RUN['standby_ip'] = client_ip
    RUN['standby_seq'] = since
    if since and not gap:
        _prune(since)
    return {'epoch': s['epoch'], 'version': config.VERSION, 'top': top, 'gap': gap, 'rows': rows}


def _prune(acked):
    try:
        with db.tx() as conn:
            conn.execute("DELETE FROM _repl_log WHERE seq <= ? AND ts < datetime('now', ?)", (acked, '-%d hours' % KEEP_LOG_HOURS))
    except sqlite3.Error:
        pass


def snapshot_file():
    """نسخة متسقة كاملة من القاعدة مع رقم التسلسل لحظة أخذها"""
    fd, tmp = tempfile.mkstemp(prefix='wms_snap_', suffix='.db')
    os.close(fd)
    with db.WRITE_LOCK:
        src = db.connect()
        try:
            seq = _max_seq(src)
            dst = sqlite3.connect(tmp)
            src.backup(dst)
            for t in ('sessions', 'login_fails'):     # لا تخرج جلسات الدخول من هذا الجهاز
                dst.execute('DELETE FROM "%s"' % t)
            dst.commit()
            dst.close()
        finally:
            src.close()
    with open(tmp, 'rb') as f:
        data = f.read()
    os.remove(tmp)
    return data, seq


def file_bytes(stored):
    name = os.path.basename(stored or '')
    p = os.path.join(config.ATTACH_DIR, name)
    if not name or not os.path.isfile(p):
        return None, ''
    with open(p, 'rb') as f:
        data = f.read()
    return data, hashlib.sha256(data).hexdigest()


def digest(conn):
    """بصمة كل جدول (عدد الصفوف + SHA256 للصفوف مرتبة)"""
    out = {}
    for t in _tables(conn):
        if t in NO_DIGEST:
            continue
        h = hashlib.sha256()
        n = 0
        for r in conn.execute('SELECT rowid, * FROM "%s" ORDER BY rowid' % t):
            h.update(json.dumps(list(r), ensure_ascii=False, default=str).encode('utf-8'))
            n += 1
        out[t] = [n, h.hexdigest()]
    return out


def primary_digest():
    with db.read() as conn:
        conn.execute('BEGIN')
        seq = _max_seq(conn)
        d = digest(conn)
        conn.execute('COMMIT')
    return {'seq': seq, 'epoch': state()['epoch'], 'digest': d}


def status():
    s = state()
    out = {'role': s['role'], 'enabled': s['enabled'], 'version': config.VERSION}
    if s['role'] == 'primary':
        with db.read() as conn:
            top = _max_seq(conn) if s['enabled'] else 0
        seen = RUN['standby_seen']
        out.update({'token': s['token'] if s['enabled'] else '', 'lan_url': config.LAN_URL, 'top': top,
                    'standby_seen_ago': round(time.time() - seen) if seen else None, 'standby_ip': RUN['standby_ip'],
                    'standby_lag': (top - (RUN['standby_seq'] or 0)) if seen else None})
    else:
        ok = RUN['last_ok']
        out.update({'primary_url': s['primary_url'], 'last_seq': s['last_seq'], 'last_sync_ago': round(time.time() - ok) if ok else None,
                    'last_error': RUN['last_error'], 'lag': RUN['lag'], 'last_full': s.get('last_full'), 'full_syncs': RUN['full_syncs'],
                    'last_digest': RUN['last_digest'], 'digest_ok': RUN['digest_ok'], 'files_pending': RUN['files_pending'],
                    'version_mismatch': RUN['version_mismatch'], 'promoted_at': s.get('promoted_at')})
    return out


# ------------------------------------------------------------------ الاحتياطي: السحب والتطبيق
class PinError(Exception):
    pass


def _https_handler(s):
    """HTTPS مع شهادة ذاتية: تُحفظ بصمة شهادة الرئيسي عند الربط أول مرة، ثم تُرفض أي شهادة أخرى قبل إرسال مفتاح الربط"""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    class PinnedConn(http.client.HTTPSConnection):
        def connect(self):
            super().connect()
            fp = hashlib.sha256(self.sock.getpeercert(binary_form=True) or b'').hexdigest()
            pin = s.get('pin') or ''
            if not pin:
                s['pin'] = fp                     # الربط الأول (TOFU)
            elif not hmac.compare_digest(pin, fp):
                self.sock.close()
                raise PinError('شهادة الجهاز الرئيسي تغيّرت عن المسجلة عند الربط. إن كانت الشهادة جُدّدت فعلاً فأعد ربط الاحتياطي من الإعدادات.')

    class Handler(urllib.request.HTTPSHandler):
        def https_open(self, req):
            return self.do_open(PinnedConn, req, context=ctx)
    return Handler()


def _get(path, s, timeout=20, raw=False):
    url = s['primary_url'].rstrip('/') + path
    req = urllib.request.Request(url, headers={'X-Replica-Token': s['token'], 'User-Agent': 'wms-standby/' + config.VERSION})
    opener = urllib.request.build_opener(_https_handler(s)) if url.startswith('https://') else urllib.request.build_opener()
    learned = url.startswith('https://') and not s.get('pin')
    with opener.open(req, timeout=timeout) as r:
        data = r.read()
        if learned and s.get('pin'):
            cur = state()
            if cur['role'] == 'standby' and not cur.get('pin') and cur.get('primary_url') == s.get('primary_url'):
                cur['pin'] = s['pin']           # احتياطي قديم مربوط قبل هذا الإصدار: تُسجَّل البصمة أول مرة
                save_state(cur)
        if raw:
            return data, dict(r.headers)
        return json.loads(data.decode('utf-8'))


def _apply(rows):
    """تطبيق دفعة تغييرات في معاملة واحدة على قاعدة الاحتياطي"""
    files = []
    with db.WRITE_LOCK:
        conn = db.connect()
        try:
            conn.execute('PRAGMA foreign_keys=OFF')
            conn.execute('BEGIN IMMEDIATE')
            colcache = {}
            for seq, tbl, op, rid, data in rows:
                if tbl not in colcache:
                    colcache[tbl] = set(_cols(conn, tbl))
                    if not colcache[tbl]:
                        raise RuntimeError('الجدول %s غير موجود على الاحتياطي — اختلاف في إصدار النظام' % tbl)
                d = json.loads(data) if data else None
                if op == 'D':
                    conn.execute('DELETE FROM "%s" WHERE rowid=?' % tbl, (rid,))
                    if tbl == 'attachments' and d and d.get('stored'):
                        files.append(('del', d['stored']))
                else:
                    keys = [k for k in d if k in colcache[tbl]]
                    conn.execute('INSERT OR REPLACE INTO "%s"(rowid, %s) VALUES (?, %s)' % (tbl, ', '.join('"%s"' % k for k in keys), ', '.join('?' * len(keys))),
                                 [rid] + [d[k] for k in keys])
                    if tbl == 'attachments' and d.get('stored'):
                        files.append(('get', d['stored']))
            conn.execute('COMMIT')
        except BaseException:
            try:
                conn.execute('ROLLBACK')
            except Exception:
                pass
            raise
        finally:
            conn.close()
    return files


def _fetch_file(s, stored):
    name = os.path.basename(stored)
    dst = os.path.join(config.ATTACH_DIR, name)
    data, hdr = _get('/api/replica/file?name=' + urllib.request.quote(name), s, timeout=60, raw=True)
    want = {k.lower(): v for k, v in hdr.items()}.get('x-sha256', '')
    if want and hashlib.sha256(data).hexdigest() != want:
        raise RuntimeError('بصمة المرفق %s غير مطابقة' % name)
    os.makedirs(config.ATTACH_DIR, exist_ok=True)
    tmp = dst + '.part'
    with open(tmp, 'wb') as f:
        f.write(data)
    os.replace(tmp, dst)


def _sync_files(s, files):
    pend = 0
    for op, stored in files:
        p = os.path.join(config.ATTACH_DIR, os.path.basename(stored))
        if op == 'del':
            try:
                os.remove(p)
            except OSError:
                pass
            continue
        if os.path.isfile(p):
            continue
        try:
            _fetch_file(s, stored)
        except urllib.error.HTTPError as e:
            if e.code != 404:
                pend += 1
        except Exception:
            pend += 1
    RUN['files_pending'] = pend


def sweep_files(s):
    with db.read() as conn:
        names = [r[0] for r in conn.execute("SELECT stored FROM attachments").fetchall()]
    _sync_files(s, [('get', n) for n in names])


def full_sync(s=None):
    """نسخة كاملة من الرئيسي: تُطبّق على قاعدة الاحتياطي الحية بأمان (SQLite backup API)"""
    s = s or state()
    data, hdr = _get('/api/replica/snapshot', s, timeout=300, raw=True)
    hdr = {k.lower(): v for k, v in hdr.items()}
    seq = int(hdr.get('x-repl-seq') or 0)
    fd, tmp = tempfile.mkstemp(prefix='wms_full_', suffix='.db')
    os.close(fd)
    try:
        with open(tmp, 'wb') as f:
            f.write(data)
        src = sqlite3.connect(tmp)
        ok = src.execute('PRAGMA quick_check').fetchone()[0]
        if ok != 'ok':
            src.close()
            raise RuntimeError('النسخة الكاملة المستلمة تالفة: %s' % ok)
        with db.WRITE_LOCK:
            dst = db.connect()
            try:
                src.backup(dst)
                drop_triggers(dst)
            finally:
                dst.close()
        src.close()
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    s = state()
    s['last_seq'] = seq
    s['epoch'] = hdr.get('x-repl-epoch', '')
    s['last_full'] = _now()
    save_state(s)
    RUN['full_syncs'] += 1
    sweep_files(s)
    return seq


def pull_once():
    s = state()
    if s['role'] != 'standby' or not s['primary_url'] or not s['token']:
        return 0
    if not s.get('last_full'):
        full_sync(s)
        s = state()
    total = 0
    while True:
        r = _get('/api/replica/changes?since=%d' % s['last_seq'], s)
        if r['version'] != config.VERSION:
            RUN['version_mismatch'] = 'إصدار الرئيسي %s وإصدار الاحتياطي %s — حدّث الجهازين لنفس الإصدار' % (r['version'], config.VERSION)
            raise RuntimeError(RUN['version_mismatch'])
        RUN['version_mismatch'] = ''
        if r['gap'] or (s.get('epoch') and r['epoch'] != s['epoch']):
            full_sync(s)
            s = state()
            continue
        if not r['rows']:
            RUN['primary_seq'] = r['top']
            RUN['lag'] = max(0, r['top'] - s['last_seq'])
            break
        files = _apply(r['rows'])
        s = state()
        s['last_seq'] = r['rows'][-1][0]
        save_state(s)
        total += len(r['rows'])
        if files:
            _sync_files(s, files)
        RUN['lag'] = max(0, r['top'] - s['last_seq'])
    RUN['last_ok'] = time.time()
    RUN['last_error'] = ''
    return total


def verify_digest():
    """يقارن بصمة البيانات عند نفس رقم التسلسل؛ أي اختلاف = نسخة كاملة"""
    s = state()
    p = _get('/api/replica/digest', s, timeout=120)
    while state()['last_seq'] < p['seq']:
        s = state()
        r = _get('/api/replica/changes?since=%d&upto=%d' % (s['last_seq'], p['seq']), s)
        if r['gap'] or not r['rows']:
            break
        files = _apply(r['rows'])
        s['last_seq'] = r['rows'][-1][0]
        save_state(s)
        _sync_files(s, files)
    with db.read() as conn:
        mine = digest(conn)
    bad = sorted(t for t in set(mine) | set(p['digest']) if mine.get(t) != p['digest'].get(t))
    RUN['last_digest'] = _now()
    RUN['digest_ok'] = not bad
    if bad:
        full_sync()
    sweep_files(state())
    return bad


def loop():
    nxt_digest = time.time() + float(os.environ.get('WMS_REPL_DIGEST_DELAY') or 30)
    while not RUN['stop']:
        try:
            if is_standby():
                pull_once()
                if time.time() >= nxt_digest:
                    verify_digest()
                    nxt_digest = time.time() + DIGEST_EVERY
            time.sleep(PULL_EVERY)
        except Exception as e:
            RUN['last_error'] = str(e)[:300]
            time.sleep(5)


def start():
    if RUN['thread'] and RUN['thread'].is_alive():
        return
    RUN['stop'] = False
    RUN['thread'] = threading.Thread(target=loop, daemon=True, name='standby')
    RUN['thread'].start()


def join(primary_url, token):
    """تحويل هذا الجهاز إلى احتياطي لجهاز رئيسي (يمسح بياناته المحلية بنسخة الرئيسي)"""
    if config.TRAINING:
        raise db_error('نسخة التدريب لا تعمل مع جهاز احتياطي')
    url = (primary_url or '').strip().rstrip('/')
    if not url.startswith(('http://', 'https://')):
        url = 'http://' + url
    s = state()
    s.update({'role': 'standby', 'enabled': False, 'primary_url': url, 'token': (token or '').strip(), 'last_seq': 0, 'last_full': None, 'epoch': '', 'pin': ''})
    try:
        _get('/api/replica/ping', s, timeout=8)
    except urllib.error.HTTPError as e:
        raise db_error('الرئيسي رفض الربط (%s) — تأكد من مفتاح الربط' % e.code)
    except Exception as e:
        raise db_error('تعذّر الوصول إلى الجهاز الرئيسي %s: %s' % (url, e))
    save_state(s)
    with db.tx() as conn:
        drop_triggers(conn)
    full_sync(s)
    start()
    return status()


def primary_alive(s=None, timeout=4):
    s = s or state()
    try:
        _get('/api/replica/ping', s, timeout=timeout)
        return True
    except urllib.error.HTTPError:
        return True        # يرد لكنه رفض = ما زال يعمل
    except Exception:
        return False


def promote(force=False):
    s = state()
    if s['role'] != 'standby':
        raise db_error('هذا الجهاز رئيسي أصلاً')
    if not force and primary_alive(s):
        raise db_error('الجهاز الرئيسي ما زال يعمل ويرد على الشبكة. لا تُرقِّ الاحتياطي إلا إذا كان الرئيسي متوقفاً فعلاً — وإلا سيكتب جهازان معاً.')
    try:
        pull_once()          # آخر ما يمكن سحبه
    except Exception:
        pass
    RUN['stop'] = True
    s = state()
    s.update({'role': 'primary', 'enabled': True, 'token': secrets.token_urlsafe(24), 'epoch': secrets.token_hex(6), 'promoted_at': _now(),
              'former_primary': s.get('primary_url'), 'primary_url': ''})
    save_state(s)
    with db.tx() as conn:
        conn.execute('DROP TABLE IF EXISTS _repl_log')
        install_triggers(conn)
    return status()
