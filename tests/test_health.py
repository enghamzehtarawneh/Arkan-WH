# -*- coding: utf-8 -*-
"""مؤشر حالة النظام (بناء .9): /api/health، صلاحية sys_status، مستويات الاحتياطي والنسخ، فحص الإنترنت في الخلفية،
وأن الفحص الدوري لا يمدّد الجلسة.
التشغيل: python3 tests/test_health.py   (stdlib unittest فقط، بلا اتصال بالإنترنت: الفحص يُستبدل بدالة وهمية)"""
import datetime
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402
from app import backup, core, db, health, replica  # noqa: E402

DEV = harness.init_db(demo=False)
SRV = harness.Server()
NOPERM = harness.make_user(['dashboard', 'items_view'], 'hp_plain')
WITH = harness.make_user(['dashboard', 'sys_status'], 'hp_admin')


def reset_net(online=None, checked=0.0):
    health._NET.update(online=online, checked=checked, since=None, running=False)


class Perm(unittest.TestCase):
    def test_perm_registered_and_in_templates(self):
        self.assertIn('sys_status', core.PERMS)
        for t in ('admin', 'manager', 'maint_manager'):
            self.assertIn('sys_status', core.TEMPLATES[t]['perms'], t)
        for t in ('storekeeper', 'store_assistant', 'viewer'):
            self.assertNotIn('sys_status', core.TEMPLATES[t]['perms'], t)

    def test_details_only_with_permission(self):
        reset_net(True, time.time())
        st, r = SRV.client(*NOPERM).call('GET', '/api/health')
        self.assertEqual(st, 200)
        self.assertTrue(r['ok'])
        self.assertIn('internet', r)
        self.assertNotIn('replica', r)
        self.assertNotIn('backup', r)
        st, r = SRV.client(*WITH).call('GET', '/api/health')
        self.assertEqual(st, 200)
        self.assertIn('replica', r)
        self.assertIn('backup', r)

    def test_requires_login(self):
        st, _ = harness.Client(SRV.base).call('GET', '/api/health')
        self.assertEqual(st, 401)


class Internet(unittest.TestCase):
    def setUp(self):
        self.orig = health._probe

    def tearDown(self):
        health._probe = self.orig
        reset_net()

    def test_background_probe_and_cache(self):
        calls = []

        def fake(targets):
            calls.append(targets)
            with health._LOCK:
                health._NET.update(online=False, checked=time.time(), since=time.time() - 90, running=False)
        health._probe = fake
        reset_net()
        r = health.internet({}, wait=True)
        self.assertEqual(len(calls), 1)
        self.assertIs(r['online'], False)
        self.assertGreaterEqual(r['since_ago'], 89)
        health.internet({})                       # خلال الدقيقة: لا فحص جديد
        self.assertEqual(len(calls), 1)

    def test_targets_include_ntfy_and_fixed_ips(self):
        t = health._targets({'ntfy_enabled': '1', 'ntfy_server': 'https://ntfy.example.com'})
        self.assertEqual(t[0], ('ntfy.example.com', 443))
        self.assertIn(('1.1.1.1', 443), t)
        self.assertNotIn(('ntfy.example.com', 443), health._targets({'ntfy_enabled': '0'}))

    def test_uses(self):
        self.assertEqual(health._uses({}), [])
        self.assertEqual(health._uses({'ntfy_enabled': '1', 'ai_provider': 'anthropic'}), ['ntfy', 'ai'])
        self.assertEqual(health._uses({'ai_provider': 'openai'}), [])     # نموذج محلي لا يحتاج الإنترنت


class Levels(unittest.TestCase):
    def test_replica_levels(self):
        orig = replica.state
        try:
            replica.state = lambda: {'role': 'primary', 'enabled': False}
            self.assertEqual(health._replica()['level'], 'na')
            replica.state = lambda: {'role': 'primary', 'enabled': True}
            replica.RUN['standby_seen'] = None
            self.assertEqual(health._replica()['level'], 'warn')
            replica.RUN['standby_seen'] = time.time() - 10
            self.assertEqual(health._replica()['level'], 'ok')
            replica.RUN['standby_seen'] = time.time() - 600
            self.assertEqual(health._replica()['level'], 'warn')
        finally:
            replica.state = orig
            replica.RUN['standby_seen'] = None

    def test_backup_levels(self):
        orig_h, orig_s = backup.hours_since_last, dict(backup.STATE)
        try:
            backup.STATE.update(last_error='', integrity='ok')
            backup.hours_since_last = lambda: 3.0
            self.assertEqual(health._backup()['level'], 'ok')
            backup.hours_since_last = lambda: 30.0
            self.assertEqual(health._backup()['level'], 'warn')
            backup.hours_since_last = lambda: None
            self.assertEqual(health._backup()['level'], 'warn')
            backup.hours_since_last = lambda: 1.0
            backup.STATE['last_error'] = 'فشل النسخ التلقائي: x'
            self.assertEqual(health._backup()['level'], 'warn')
            backup.STATE['integrity'] = 'bad'
            self.assertEqual(health._backup()['level'], 'bad')
        finally:
            backup.hours_since_last = orig_h
            backup.STATE.clear()
            backup.STATE.update(orig_s)


class Session(unittest.TestCase):
    def test_health_poll_does_not_extend_session(self):
        c = SRV.client(*NOPERM)
        with db.read() as conn:
            uid = db.one(conn, "SELECT id FROM users WHERE username='hp_plain'")['id']
        # الجلسة تُحدَّث كل 10 دقائق؛ نجعلها قبل 20 دقيقة ونتأكد أن health لا يحدّثها بينما /api/me يحدّثها
        ts = (core.now() - datetime.timedelta(minutes=20)).strftime('%Y-%m-%d %H:%M:%S')
        with db.tx() as conn:
            conn.execute('UPDATE sessions SET last_seen=? WHERE user_id=?', (ts, uid))
        self.assertEqual(c.call('GET', '/api/health')[0], 200)
        with db.read() as conn:
            self.assertEqual(db.scalar(conn, 'SELECT MAX(last_seen) FROM sessions WHERE user_id=?', (uid,)), ts)
        self.assertEqual(c.call('GET', '/api/me')[0], 200)
        with db.read() as conn:
            self.assertNotEqual(db.scalar(conn, 'SELECT MAX(last_seen) FROM sessions WHERE user_id=?', (uid,)), ts)


if __name__ == '__main__':
    res = unittest.main(exit=False, verbosity=1).result
    print('\nALL PASSED' if res.wasSuccessful() else '\nFAILED')
    sys.exit(0 if res.wasSuccessful() else 1)
