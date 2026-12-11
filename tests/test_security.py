# -*- coding: utf-8 -*-
"""اختبارات الإصلاحات الأمنية (1.0.0-20261210.4): الجلسات، النسخ الاحتياطية، الاحتياطي اللحظي، كلمات المرور، الإعداد الأول، القفل، الأخطاء.
التشغيل: python3 tests/test_security.py   (stdlib unittest فقط؛ اختبار تثبيت الشهادة يحتاج openssl ويُتخطّى بدونه)"""
import http.server
import io
import json
import os
import shutil
import sqlite3
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402
from app import backup, config, core, db, replica  # noqa: E402
from app.core import AppError  # noqa: E402

DEV = harness.init_db(demo=False)
SRV = harness.Server()


def raw(method, path, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(SRV.base + path, data=data, method=method, headers=headers or {})
    if data is not None:
        req.add_header('Content-Type', 'application/json')
    try:
        r = urllib.request.urlopen(req)
        return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


class Sessions(unittest.TestCase):
    def test_only_hash_stored(self):
        with db.tx() as c:
            tok = core.create_session(c, DEV['id'])
            self.assertIsNone(db.one(c, 'SELECT 1 FROM sessions WHERE token=?', (tok,)), 'raw token must not be stored')
            self.assertIsNotNone(db.one(c, 'SELECT 1 FROM sessions WHERE token=?', (core.session_key(tok),)))
            self.assertEqual(core.session_user(c, tok)['id'], DEV['id'])
            self.assertIsNone(core.session_user(c, core.session_key(tok)), 'the stored hash itself must not work as a cookie')

    def test_old_plaintext_sessions_dropped_on_upgrade(self):
        with db.tx() as c:
            c.execute("INSERT INTO sessions(token, user_id, created_at, last_seen) VALUES ('oldPlainToken_abc-123', ?, ?, ?)",
                      (DEV['id'], core.now_ts(), core.now_ts()))
        db.init()
        with db.read() as c:
            self.assertIsNone(db.one(c, "SELECT 1 FROM sessions WHERE token='oldPlainToken_abc-123'"))

    def test_password_change_ends_other_sessions(self):
        u, p = harness.make_user(['dashboard'], 'sec_pw', 'Start12345x')
        a, b = SRV.client(u, p), SRV.client(u, p)
        st, _ = a.call('POST', '/api/me/password', {'old': p, 'new': 'Changed-9876'})
        self.assertEqual(st, 200)
        self.assertEqual(a.call('GET', '/api/me')[0], 200, 'the session that changed the password stays')
        self.assertEqual(b.call('GET', '/api/me')[0], 401, 'other sessions are ended')

    def test_logout_deletes_session(self):
        u, p = harness.make_user(['dashboard'], 'sec_lo', 'Logout12345')
        a = SRV.client(u, p)
        self.assertEqual(a.call('POST', '/api/logout', {})[0], 200)
        self.assertEqual(a.call('GET', '/api/me')[0], 401)


class Passwords(unittest.TestCase):
    def test_policy(self):
        for bad in ('short1', '12345678', 'password', 'aaaaaaaaaa', 'abcdefgh'):
            with self.assertRaises(AppError, msg=bad):
                core.check_new_password(bad, 'someone')
        with self.assertRaises(AppError):
            core.check_new_password('someone1', 'someone1')
        with self.assertRaises(AppError):
            core.check_new_password('Dev12345', 'dev', developer=True)      # 8 < 10
        core.check_new_password('Store-2026', 'store')
        core.check_new_password('Hasa-Maint-26', 'dev', developer=True)

    def test_new_hash_strength_and_old_hash_upgrade(self):
        h, s = core.hash_pw('Anything123')
        self.assertTrue(s.startswith('%d$' % core.PBKDF2_ITERS))
        self.assertTrue(core.check_pw('Anything123', h, s))
        u, p = harness.make_user(['dashboard'], 'sec_old', 'OldHash12345')
        import hashlib
        import secrets as _s
        salt = _s.token_hex(16)
        old = hashlib.pbkdf2_hmac('sha256', p.encode(), bytes.fromhex(salt), core.PBKDF2_OLD).hex()
        with db.tx() as c:
            c.execute('UPDATE users SET pw_hash=?, pw_salt=? WHERE username=?', (old, salt, u))
        SRV.client(u, p)                                      # old 120k hash still accepted
        with db.read() as c:
            row = db.one(c, 'SELECT pw_hash, pw_salt FROM users WHERE username=?', (u,))
        self.assertTrue(row['pw_salt'].startswith('%d$' % core.PBKDF2_ITERS), 'upgraded silently at login')
        SRV.client(u, p)

    def test_api_rejects_weak_password(self):
        admin = SRV.client('dev', 'dev1234567')
        st, r = admin.call('POST', '/api/users', {'username': 'weak1', 'full_name': 'x', 'role': 'viewer', 'password': 'abc1'})
        self.assertEqual(st, 400)


class Backups(unittest.TestCase):
    def test_backup_has_no_sessions_or_secrets_and_restore_keeps_them(self):
        with db.tx() as c:
            core.set_setting(c, 'ai_api_key', 'sk-test-SECRET')
            core.set_setting(c, 'ntfy_token', 'tk_SECRET')
            core.create_session(c, DEV['id'])
        res = backup.make_backup('manual', excel=False)
        zp = os.path.join(config.BACKUP_DIR, res['name'])
        tmp = tempfile.mkdtemp()
        with zipfile.ZipFile(zp) as z:
            z.extract('warehouse.db', tmp)
        c = sqlite3.connect(os.path.join(tmp, 'warehouse.db'))
        self.assertEqual(c.execute('SELECT COUNT(*) FROM sessions').fetchone()[0], 0)
        vals = dict(c.execute("SELECT key, value FROM settings WHERE key IN ('ai_api_key','ntfy_token')").fetchall())
        c.close()
        shutil.rmtree(tmp)
        self.assertEqual(vals, {'ai_api_key': '', 'ntfy_token': ''})
        me = dict(DEV, token_key=core.session_key('restorer-token'))
        with db.tx() as c:
            c.execute('INSERT INTO sessions(token, user_id, created_at, last_seen) VALUES (?,?,?,?)',
                      (me['token_key'], DEV['id'], core.now_ts(), core.now_ts()))
        backup.restore(zp, me)
        with db.read() as c:
            s = core.get_settings(c)
            self.assertEqual((s['ai_api_key'], s['ntfy_token']), ('sk-test-SECRET', 'tk_SECRET'), 'this machine keeps its keys after restore')
            self.assertIsNotNone(core.session_user(c, 'restorer-token'), 'the user who restored stays logged in')


class Replica(unittest.TestCase):
    def test_sessions_never_replicated(self):
        self.assertIn('sessions', replica.SKIP)
        with db.tx() as c:
            replica.install_triggers(c)
            core.create_session(c, DEV['id'])
            n = c.execute("SELECT COUNT(*) FROM _repl_log WHERE tbl='sessions'").fetchone()[0]
            c.execute("INSERT INTO _repl_log(tbl, op, rid, data) VALUES ('sessions', 'U', 1, '{}')")   # سجل قديم قبل الترقية
            replica.drop_triggers(c)
        self.assertEqual(n, 0)
        s = replica.state(); s.update(enabled=True, epoch='t'); replica.save_state(s)
        try:
            out = replica.changes(0)
            self.assertFalse([r for r in out['rows'] if r[1] == 'sessions'])
            data, _ = replica.snapshot_file()
            tmp = tempfile.mktemp(suffix='.db')
            with open(tmp, 'wb') as f:
                f.write(data)
            c = sqlite3.connect(tmp)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM sessions').fetchone()[0], 0)
            c.close()
            os.remove(tmp)
        finally:
            s = replica.state(); s.update(enabled=False); replica.save_state(s)

    @unittest.skipUnless(shutil.which('openssl'), 'openssl not available')
    def test_https_certificate_pinning(self):
        d = tempfile.mkdtemp()

        def cert(name):
            subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2', '-subj', '/CN=' + name,
                            '-keyout', os.path.join(d, name + '.key'), '-out', os.path.join(d, name + '.pem')],
                           check=True, capture_output=True)
            return os.path.join(d, name + '.pem'), os.path.join(d, name + '.key')

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                b = json.dumps({'ok': True, 'tok': self.headers.get('X-Replica-Token')}).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(b)))
                self.end_headers()
                self.wfile.write(b)

        def serve(pem, key):
            srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
            srv.handle_error = lambda *a: None          # العميل يقطع الاتصال عمداً عند رفض الشهادة
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(pem, key)
            srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            return srv

        a = serve(*cert('primary'))
        s = {'role': 'standby', 'primary_url': 'https://127.0.0.1:%d' % a.server_address[1], 'token': 'T0K', 'pin': ''}
        self.assertTrue(replica._get('/api/replica/ping', s)['ok'])
        pin = s['pin']
        self.assertEqual(len(pin), 64, 'pin learned on first contact')
        self.assertTrue(replica._get('/api/replica/ping', s)['ok'], 'same certificate accepted')
        a.shutdown(); a.server_close()
        b = serve(*cert('impostor'))
        s['primary_url'] = 'https://127.0.0.1:%d' % b.server_address[1]
        with self.assertRaises(Exception) as cm:
            replica._get('/api/replica/ping', s)
        self.assertIn('شهادة', str(cm.exception))
        self.assertEqual(s['pin'], pin)
        b.shutdown(); b.server_close()
        shutil.rmtree(d)


class Web(unittest.TestCase):
    def test_setup_only_from_server_machine(self):
        st, _, body = raw('POST', '/api/setup', {'full_name': 'x', 'username': 'y', 'password': 'Whatever-123'},
                          {'X-Forwarded-For': '192.168.1.50'})
        self.assertEqual(st, 403)
        st, _, _ = raw('POST', '/api/setup', {'full_name': 'x', 'username': 'y', 'password': 'Whatever-123'})
        self.assertEqual(st, 400, 'local request reaches the normal "already set up" check')

    def test_lockout_is_per_device(self):
        with db.tx() as c:
            for _ in range(core.LOGIN_MAX_FAILS):
                c.execute('INSERT INTO login_fails(username, ip, ts) VALUES (?,?,?)', ('dev', '10.0.0.66', core.now_ts()))
            self.assertGreater(core.login_locked(c, 'dev', '10.0.0.66'), 0, 'the guessing device is locked')
            self.assertEqual(core.login_locked(c, 'dev', '10.0.0.7'), 0, 'the real admin on another device is not locked out')
            c.execute("DELETE FROM login_fails WHERE ip='10.0.0.66'")

    def test_headers_and_generic_errors(self):
        st, h, _ = raw('GET', '/api/status')
        self.assertEqual(h.get('X-Content-Type-Options'), 'nosniff')
        st, h, _ = raw('GET', '/index.html')
        self.assertEqual(h.get_all('X-Content-Type-Options'), ['nosniff'])
        from app import web
        web.ROUTES.insert(0, ('GET', __import__('re').compile('^/api/_boom$'), 'public', lambda ctx: 1 / 0))
        try:
            st, _, body = raw('GET', '/api/_boom')
        finally:
            web.ROUTES.pop(0)
        self.assertEqual(st, 500)
        self.assertNotIn('division', body.decode('utf-8'))
        self.assertIn('المرجع', json.loads(body)['error'])


if __name__ == '__main__':
    r = unittest.main(exit=False, verbosity=1).result
    print('\nALL PASSED' if r.wasSuccessful() else '\nFAILED')
    sys.exit(0 if r.wasSuccessful() else 1)
