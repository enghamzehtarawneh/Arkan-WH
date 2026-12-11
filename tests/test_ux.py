# -*- coding: utf-8 -*-
"""تجربة الاستخدام (بناء 1.0.0-20261211): مهامي حسب الصلاحيات، التقويم التشغيلي، خطوط الاتجاه،
مذكرة تسليم الوردية (إضافة، قراءة، تأكيد، حذف)، وتفضيلات ترتيب لوحة التحكم.
التشغيل: python3 tests/test_ux.py   (stdlib unittest فقط)"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402
from app import core, db  # noqa: E402

harness.init_db(demo=True)
DEV = ('dev', 'dev1234567')
SRV = harness.Server()
STORE = harness.make_user(['dashboard', 'items_view', 'receipt_create'], 'ux_store')
PLAIN = harness.make_user(['dashboard'], 'ux_plain')
APPROVER = harness.make_user(['dashboard', 'pr_approve', 'pr_view'], 'ux_appr')
MECH = harness.make_user(['dashboard', 'wo_manage', 'machines_view'], 'ux_mech')
NODASH = harness.make_user(['items_view'], 'ux_nodash')


def keys(c):
    st, r = c.call('GET', '/api/ux/tasks')
    assert st == 200, r
    return {t['key'] for t in r['tasks']}, r


class Tasks(unittest.TestCase):
    def test_tasks_follow_permissions(self):
        k, r = keys(SRV.client(*STORE))
        self.assertIn('low_stock', k)
        self.assertNotIn('pr_pending', k)
        self.assertNotIn('backup', k)
        self.assertNotIn('oil_missing', k)
        k, _ = keys(SRV.client(*PLAIN))
        self.assertEqual(k, set())
        k, _ = keys(SRV.client(*APPROVER))
        self.assertIn('pr_pending', k)
        self.assertNotIn('low_stock', k)

    def test_count_excludes_ok(self):
        _, r = keys(SRV.client(*DEV))
        self.assertEqual(r['count'], sum(1 for t in r['tasks'] if t['level'] != 'ok'))
        levels = [t['level'] for t in r['tasks']]
        order = {'bad': 0, 'warn': 1, 'info': 2, 'ok': 3}
        self.assertEqual(levels, sorted(levels, key=lambda x: order[x]))

    def test_requires_login(self):
        self.assertEqual(harness.Client(SRV.base).call('GET', '/api/ux/tasks')[0], 401)


class Calendar(unittest.TestCase):
    def test_month_shape(self):
        st, r = SRV.client(*DEV).call('GET', '/api/ux/calendar')
        self.assertEqual(st, 200)
        self.assertEqual(r['month'], core.today()[:7])
        self.assertTrue(28 <= len(r['days']) <= 31)
        self.assertTrue(r['oil'] and r['pm_on'])
        future = [d for d, v in r['days'].items() if d > r['today'] and v.get('oil')]
        self.assertEqual(future, [])

    def test_no_oil_or_pm_without_permission(self):
        st, r = SRV.client(*PLAIN).call('GET', '/api/ux/calendar')
        self.assertEqual(st, 200)
        self.assertFalse(r['oil'])
        self.assertFalse(r['pm_on'])
        self.assertFalse(any(v for v in r['days'].values()))

    def test_bad_month(self):
        st, r = SRV.client(*DEV).call('GET', '/api/ux/calendar?month=2026-13')
        self.assertEqual(st, 400)


class Trends(unittest.TestCase):
    def test_30_days_and_cost_hidden(self):
        st, r = SRV.client(*DEV).call('GET', '/api/ux/trends')
        self.assertEqual(st, 200)
        self.assertEqual(len(r['days']), 30)
        self.assertEqual(r['days'][-1], core.today())
        for k in ('issues_value', 'issues_count', 'receipts_count', 'prs_count'):
            self.assertEqual(len(r[k]), 30, k)
        st, r = SRV.client(*STORE).call('GET', '/api/ux/trends')
        self.assertEqual(st, 200)
        self.assertNotIn('issues_value', r)

    def test_needs_dashboard(self):
        self.assertEqual(SRV.client(*NODASH).call('GET', '/api/ux/trends')[0], 403)


class ShiftNotes(unittest.TestCase):
    def test_add_read_ack_cycle(self):
        a, b = SRV.client(*STORE), SRV.client(*MECH)
        st, r = a.call('POST', '/api/shift-notes', {'body': 'برميلان لنقطة خام 46', 'priority': 'urgent', 'to_role': 'all', 'link': '#/oils'})
        self.assertEqual(st, 200, r)
        nid = r['id']
        st, rows = b.call('GET', '/api/shift-notes?unread=1')
        self.assertIn(nid, [x['id'] for x in rows])
        st, rows = a.call('GET', '/api/shift-notes?unread=1')
        self.assertNotIn(nid, [x['id'] for x in rows])           # كاتبها لا يراها كغير مقروءة
        _, t = keys(b)
        self.assertTrue(any(x['key'] == 'shift' for x in t['alerts']))
        st, r = b.call('POST', '/api/shift-notes/ack', {'ids': [nid]})
        self.assertEqual((st, r['acked']), (200, 1))
        st, rows = b.call('GET', '/api/shift-notes?unread=1')
        self.assertNotIn(nid, [x['id'] for x in rows])
        st, rows = a.call('GET', '/api/shift-notes')
        self.assertEqual([x['reads'] for x in rows if x['id'] == nid], [1])

    def test_validation_and_link_sanitized(self):
        c = SRV.client(*STORE)
        self.assertEqual(c.call('POST', '/api/shift-notes', {'body': ''})[0], 400)
        self.assertEqual(c.call('POST', '/api/shift-notes', {'body': 'x' * 601})[0], 400)
        self.assertEqual(c.call('POST', '/api/shift-notes', {'body': 'x', 'priority': 'boom'})[0], 400)
        self.assertEqual(c.call('POST', '/api/shift-notes', {'body': 'x', 'to_role': 'hacker'})[0], 400)
        st, r = c.call('POST', '/api/shift-notes', {'body': 'رابط خارجي', 'link': 'javascript:alert(1)'})
        self.assertEqual(st, 200)
        with db.read() as conn:
            self.assertEqual(db.scalar(conn, 'SELECT link FROM shift_notes WHERE id=?', (r['id'],)), '')

    def test_role_targeting(self):
        st, r = SRV.client(*DEV).call('POST', '/api/shift-notes', {'body': 'لأمين المستودع فقط', 'to_role': 'storekeeper'})
        self.assertEqual(st, 200)
        st, rows = SRV.client(*MECH).call('GET', '/api/shift-notes')
        self.assertNotIn(r['id'], [x['id'] for x in rows])

    def test_delete_only_author_or_admin(self):
        a, b = SRV.client(*STORE), SRV.client(*MECH)
        nid = a.call('POST', '/api/shift-notes', {'body': 'للحذف'})[1]['id']
        self.assertEqual(b.call('DELETE', '/api/shift-notes/%d' % nid)[0], 403)
        self.assertEqual(a.call('DELETE', '/api/shift-notes/%d' % nid)[0], 200)
        self.assertNotIn(nid, [x['id'] for x in b.call('GET', '/api/shift-notes')[1]])
        nid = a.call('POST', '/api/shift-notes', {'body': 'يحذفها المدير'})[1]['id']
        self.assertEqual(SRV.client(*DEV).call('DELETE', '/api/shift-notes/%d' % nid)[0], 200)

    def test_ack_ignores_invisible(self):
        nid = SRV.client(*DEV).call('POST', '/api/shift-notes', {'body': 'مخفية', 'to_role': 'storekeeper'})[1]['id']
        st, r = SRV.client(*MECH).call('POST', '/api/shift-notes/ack', {'ids': [nid]})
        self.assertEqual((st, r['acked']), (200, 0))
        self.assertEqual(SRV.client(*MECH).call('POST', '/api/shift-notes/ack', {'ids': []})[0], 400)


class Prefs(unittest.TestCase):
    def test_roundtrip_per_user(self):
        a, b = SRV.client(*STORE), SRV.client(*MECH)
        self.assertEqual(a.call('GET', '/api/me/prefs/dash_widgets')[1].get('data'), None)
        v = {'order': ['kpis', 'tasks'], 'hidden': ['charts']}
        self.assertEqual(a.call('PUT', '/api/me/prefs/dash_widgets', {'data': v})[0], 200)
        self.assertEqual(a.call('GET', '/api/me/prefs/dash_widgets')[1]['data'], v)
        self.assertEqual(b.call('GET', '/api/me/prefs/dash_widgets')[1].get('data'), None)

    def test_tours_state_per_user(self):
        """حالة الجولات التعليمية: لكل مستخدم وحده، ومسموحة من أي جهاز"""
        a, b = SRV.client(*STORE), SRV.client(*MECH)
        self.assertEqual(a.call('GET', '/api/me/prefs/tours')[1].get('data'), None)
        v = {'done': {'out': 1797019976442}, 'seen': 1}
        self.assertEqual(a.call('PUT', '/api/me/prefs/tours', {'data': v})[0], 200)
        self.assertEqual(a.call('GET', '/api/me/prefs/tours')[1]['data'], v)
        self.assertEqual(b.call('GET', '/api/me/prefs/tours')[1].get('data'), None)
        from app import web
        self.assertIn('/api/me/prefs/tours', web.DEVICE_FREE)

    def test_unknown_key_and_size(self):
        c = SRV.client(*STORE)
        self.assertEqual(c.call('GET', '/api/me/prefs/evil')[0], 404)
        self.assertEqual(c.call('PUT', '/api/me/prefs/evil', {'data': 1})[0], 404)
        self.assertEqual(c.call('PUT', '/api/me/prefs/dash_widgets', {'data': 'x' * 5000})[0], 400)


if __name__ == '__main__':
    res = unittest.main(exit=False, verbosity=1).result
    print('\nALL PASSED' if res.wasSuccessful() else '\nFAILED')
    sys.exit(0 if res.wasSuccessful() else 1)
