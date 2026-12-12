# -*- coding: utf-8 -*-
"""نسخة التدريب المستقلة (mode = training): الإعداد الأول يحمّل البيانات التجريبية وحسابات التدريب،
الدخول ببطاقة الدور، إعادة الضبط إلى نقطة البداية، وإيقاف التنبيهات والجهاز الاحتياطي والنسخ الإضافي،
وأن النسخة العادية لا تعرض شيئاً من ذلك.
التشغيل: python3 tests/test_training.py   (stdlib unittest فقط)"""
import os
import sys
import unittest

os.environ['WMS_MODE'] = 'training'          # قبل أي import من app
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402
from app import backup, config, db, notify, replica, training  # noqa: E402
from app.core import AppError  # noqa: E402

SRV = harness.Server()
ADMIN = None


def setUpModule():
    global ADMIN
    db.init()
    c = harness.Client(SRV.base)
    st, r = c.call('POST', '/api/setup', dict(harness.DEV))      # بلا demo: نسخة التدريب تحمّلها دائماً
    assert st == 200, r
    ADMIN = c


class Training(unittest.TestCase):
    def test_1_setup_loads_demo_accounts_and_base(self):
        self.assertTrue(config.TRAINING)
        with db.read() as conn:
            self.assertGreater(db.scalar(conn, 'SELECT COUNT(*) FROM items'), 20)
            self.assertEqual(db.scalar(conn, "SELECT COUNT(*) FROM users WHERE username IN ('store.t','mech.t','mgr.t') AND active=1"), 3)
        self.assertTrue(os.path.isfile(training.base_path()))
        st = harness.Client(SRV.base).get('/api/status')
        self.assertTrue(st['training'])
        self.assertEqual([r['role'] for r in st['training_roles']], ['storekeeper', 'mech_engineer', 'maint_manager'])

    def test_2_role_login(self):
        c = harness.Client(SRV.base)
        st, r = c.call('POST', '/api/training/login', {'role': 'storekeeper'})
        self.assertEqual(st, 200, r)
        self.assertEqual(r['user']['username'], 'store.t')
        self.assertEqual(c.get('/api/me')['user']['role'], 'storekeeper')
        self.assertEqual(harness.Client(SRV.base).call('POST', '/api/training/login', {'role': 'admin'})[0], 400)
        self.assertEqual(harness.Client(SRV.base).call('POST', '/api/training/login', {'role': 'developer'})[0], 400)

    def test_3_any_device_can_write(self):
        """لا قيود «الجهاز المعتمد»: المتدرّب يصرف من أي جهاز"""
        c = harness.Client(SRV.base)
        c.call('POST', '/api/training/login', {'role': 'storekeeper'})
        st, r = c.call('POST', '/api/vouchers', {'type': 'OUT'})
        self.assertNotEqual(st, 403, r)

    def test_4_outbound_disabled(self):
        self.assertEqual(backup.extra_dir({'backup_dir_extra': r'\\server\share'}), '')
        self.assertEqual(notify.run_once(force_daily=True), 0)
        with self.assertRaises(AppError):
            notify.publish({'server': 'https://ntfy.sh'}, 't', 'x', 'y')
        with self.assertRaises(Exception):
            replica.enable({'id': 1})
        with self.assertRaises(Exception):
            replica.join('http://10.0.0.1:8080', 'tok')

    def test_5_reset_restores_base(self):
        with db.tx() as conn:
            conn.execute("UPDATE items SET name='تغيير المتدرب' WHERE id=(SELECT MIN(id) FROM items)")
            conn.execute("UPDATE users SET active=0 WHERE username='mech.t'")
        os.makedirs(config.ATTACH_DIR, exist_ok=True)
        with open(os.path.join(config.ATTACH_DIR, 'x.jpg'), 'wb') as f:
            f.write(b'x')
        store = harness.Client(SRV.base)
        store.call('POST', '/api/training/login', {'role': 'storekeeper'})
        self.assertEqual(store.call('POST', '/api/training/reset')[0], 403)          # المتدرّب لا يعيد الضبط
        st, r = ADMIN.call('POST', '/api/training/reset')
        self.assertEqual(st, 200, r)
        with db.read() as conn:
            self.assertEqual(db.scalar(conn, "SELECT COUNT(*) FROM items WHERE name='تغيير المتدرب'"), 0)
            self.assertEqual(db.scalar(conn, "SELECT active FROM users WHERE username='mech.t'"), 1)
            self.assertEqual(db.scalar(conn, 'SELECT COUNT(*) FROM sessions'), 0)                # الجميع خرج
        self.assertEqual(os.listdir(config.ATTACH_DIR), [])
        self.assertEqual(harness.Client(SRV.base).call('POST', '/api/training/login', {'role': 'mech_engineer'})[0], 200)

    def test_6_normal_mode_has_none_of_it(self):
        config.TRAINING = False
        try:
            st = harness.Client(SRV.base).get('/api/status')
            self.assertFalse(st['training'])
            self.assertEqual(st['training_roles'], [])
            self.assertEqual(harness.Client(SRV.base).call('POST', '/api/training/login', {'role': 'storekeeper'})[0], 404)
            self.assertEqual(backup.extra_dir({'backup_dir_extra': r'\\server\share'}), r'\\server\share')
        finally:
            config.TRAINING = True


if __name__ == '__main__':
    res = unittest.main(exit=False, verbosity=1).result
    print('\nALL PASSED' if res.wasSuccessful() else '\nFAILED')
    sys.exit(0 if res.wasSuccessful() else 1)
