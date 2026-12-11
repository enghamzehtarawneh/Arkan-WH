"""حالة النظام لمؤشر الاتصال أعلى الشاشة: الخادم، والإنترنت على جهاز الخادم، والجهاز الاحتياطي، وآخر نسخة احتياطية.
- خفيف: لا يلمس قاعدة البيانات إلا لقراءة الإعدادات.
- فحص الإنترنت يجري في خيط خلفي كل دقيقة على الأكثر، فلا يتأخر الرد أبداً (أول رد قد يكون «غير معروف بعد»).
- تفاصيل الاحتياطي والنسخ لمن يملك صلاحية sys_status فقط."""
import socket
import threading
import time
import urllib.parse
import urllib.request

from . import backup, core, db, replica

NET_EVERY = 60          # ثانية بين فحصين للإنترنت
BACKUP_WARN_H = 26      # ساعة: بعدها تصبح النسخة «قديمة»
STANDBY_WARN_S = 120    # ثانية: بعدها يُعد الاحتياطي متأخراً

_NET = {'online': None, 'checked': 0.0, 'since': None, 'running': False}
_LOCK = threading.Lock()


def _targets(settings):
    """أهداف الفحص: خادم ntfy إن كان مفعّلاً، والوكيل (proxy) إن وُجد، ثم عناوين IP ثابتة (بلا DNS)"""
    out = []
    if settings.get('ntfy_enabled') == '1':
        u = urllib.parse.urlsplit(settings.get('ntfy_server') or 'https://ntfy.sh')
        if u.hostname:
            out.append((u.hostname, u.port or (443 if u.scheme == 'https' else 80)))
    try:
        px = urllib.request.getproxies().get('https') or ''
    except Exception:
        px = ''
    if px:
        pp = urllib.parse.urlsplit(px if '://' in px else 'http://' + px)
        if pp.hostname:
            out.append((pp.hostname, pp.port or 8080))
    out += [('1.1.1.1', 443), ('8.8.8.8', 443)]
    return out


def _probe(targets):
    ok = False
    for host, port in targets:
        try:
            socket.create_connection((host, port), timeout=3).close()
            ok = True
            break
        except (OSError, socket.timeout):
            continue
    with _LOCK:
        if ok != _NET['online']:
            _NET['since'] = time.time()
        _NET.update(online=ok, checked=time.time(), running=False)


def internet(settings, wait=False):
    """حالة الإنترنت المخزنة، ويبدأ فحصاً جديداً في الخلفية إن مضت دقيقة"""
    with _LOCK:
        due = not _NET['running'] and time.time() - _NET['checked'] >= NET_EVERY
        if due:
            _NET['running'] = True
    if due:
        th = threading.Thread(target=_probe, args=(_targets(settings),), daemon=True)
        th.start()
        if wait:
            th.join(8)
    with _LOCK:
        n = dict(_NET)
    now = time.time()
    return {'online': n['online'], 'checked_ago': round(now - n['checked']) if n['checked'] else None,
            'since_ago': round(now - n['since']) if n['since'] else None}


def _uses(settings):
    """ما الذي يحتاج الإنترنت في هذا النظام"""
    u = []
    if settings.get('ntfy_enabled') == '1':
        u.append('ntfy')
    if (settings.get('ai_provider') or 'none') in ('anthropic', 'gemini'):
        u.append('ai')
    return u


def _replica():
    rs = replica.state()
    if rs['role'] == 'standby':
        ok = replica.RUN['last_ok']
        ago = round(time.time() - ok) if ok else None
        err = (replica.RUN['last_error'] or '')[:160]
        lvl = 'warn' if (err or ago is None or ago > STANDBY_WARN_S) else 'ok'
        return {'role': 'standby', 'enabled': True, 'level': lvl, 'last_sync_ago': ago, 'error': err}
    if not rs['enabled']:
        return {'role': 'primary', 'enabled': False, 'level': 'na'}
    seen = replica.RUN['standby_seen']
    ago = round(time.time() - seen) if seen else None
    return {'role': 'primary', 'enabled': True, 'level': 'warn' if ago is None or ago > STANDBY_WARN_S else 'ok',
            'standby_seen_ago': ago}


def _backup():
    st = backup.STATE
    age = backup.hours_since_last()
    err = st.get('last_error') or ''
    bad = st.get('integrity') == 'bad'
    lvl = 'bad' if bad else ('warn' if err or age is None or age > BACKUP_WARN_H else 'ok')
    return {'level': lvl, 'hours': round(age, 1) if age is not None else None, 'last': st.get('last_backup'),
            'error': err[:200], 'integrity_bad': bad}


def status(user, wait=False):
    with db.read() as conn:
        s = core.get_settings(conn)
    out = {'ok': True, 'ts': int(time.time()), 'standby': replica.is_standby(),
           'internet': dict(internet(s, wait), uses=_uses(s))}
    if core.has(user, 'sys_status'):
        out['replica'] = _replica()
        try:
            out['backup'] = _backup()
        except Exception as e:      # لا يُسقط المؤشر أبداً
            out['backup'] = {'level': 'warn', 'error': str(e)[:200]}
    return out
