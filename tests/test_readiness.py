# -*- coding: utf-8 -*-
"""جاهزية البيانات (بناء 1.0.0-20261217.4): معاينة استيراد الأصناف قبل الترحيل، وصفحة الثغرات (قراءة فقط)،
والتجاهل في مفتاح إعدادات، وبطاقة «مهام اليوم». بيانات تجريبية فقط.
التشغيل: python3 tests/test_readiness.py   (stdlib unittest فقط)"""
import base64
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402
from app import core, db, readiness  # noqa: E402

harness.init_db(demo=True)
DEV = ('dev', 'dev1234567')
SRV = harness.Server()
ITEMS_MGR = harness.make_user(['dashboard', 'items_view', 'items_manage', 'costs_view'], 'rd_items')
MACH_MGR = harness.make_user(['dashboard', 'machines_view', 'machines_manage'], 'rd_mach')
VIEWER = harness.make_user(['dashboard', 'items_view', 'machines_view'], 'rd_view')
with db.tx() as _c:
    core.save_user(_c, harness.init_db(), {'username': 'rd_mm', 'full_name': 'rd_mm', 'password': 'pass12345', 'role': 'maint_manager',
                                           'perms': core.TEMPLATES['maint_manager']['perms'], 'active': 1})
MAINT_MGR = ('rd_mm', 'pass12345')

CSV = ('رقم القطعة,اسم الصنف,الفئة,الوحدة,الموقع,حد الطلب,الكمية,التكلفة\n'
       'RD-Z1,صنف بتكلفة صفر,فلاتر,حبة,A-9-1,2,5,0\n'
       'RD-L1,صنف بلا موقع,فلاتر,حبة,,1,,\n'
       'RD-M1,صنف بلا حد طلب,فلاتر,حبة,A-9-2,,3,7.5\n')


def b64(s):
    return base64.b64encode(s.encode('utf-8-sig')).decode()


def ok(c, method, path, body=None):
    st, r = c.call(method, path, body)
    assert st == 200, (st, r)
    return r


def count(sql, params=()):
    with db.read() as c:
        return db.scalar(c, sql, params)


def item_id(part_no):
    with db.read() as c:
        r = db.one(c, 'SELECT id FROM items WHERE part_no=?', (part_no,))
    return r and r['id']


def section(rep, key):
    return next(s for s in rep['sections'] if s['key'] == key)


def ids(rep, key):
    return {r['id'] for r in section(rep, key)['rows']}


class A_Preview(unittest.TestCase):
    def test_1_preview_posts_nothing_and_warns(self):
        c = SRV.client(*ITEMS_MGR)
        v0 = count("SELECT COUNT(*) FROM vouchers WHERE type='OPEN'")
        i0 = count('SELECT COUNT(*) FROM items')
        a0 = count('SELECT COUNT(*) FROM audit_log') if count("SELECT COUNT(*) FROM sqlite_master WHERE name='audit_log'") else None
        p = ok(c, 'POST', '/api/import/items/preview', {'filename': 'rd.csv', 'data': b64(CSV)})
        self.assertTrue(p['preview'])
        self.assertEqual((p['created'], p['opening_lines']), (3, 2))
        # الترتيب: تكلفة صفر، ثم بلا موقع، ثم بلا حد طلب
        self.assertEqual(list(p['warnings']), ['unpriced', 'no_loc', 'no_min'])
        self.assertEqual([r['part_no'] for r in p['warnings']['unpriced']], ['RD-Z1'])
        self.assertEqual(p['warnings']['unpriced'][0]['qty'], 5)
        self.assertEqual(p['warnings']['unpriced'][0]['row'], 2)
        self.assertEqual([r['part_no'] for r in p['warnings']['no_loc']], ['RD-L1'])
        self.assertEqual([r['part_no'] for r in p['warnings']['no_min']], ['RD-M1'])
        self.assertEqual(p['warning_counts'], {'unpriced': 1, 'no_loc': 1, 'no_min': 1})
        self.assertAlmostEqual(p['opening_value'], 22.5)
        # لا ترحيل ولا حفظ قبل الموافقة
        self.assertEqual(count("SELECT COUNT(*) FROM vouchers WHERE type='OPEN'"), v0)
        self.assertEqual(count('SELECT COUNT(*) FROM items'), i0)
        self.assertIsNone(item_id('RD-Z1'))
        if a0 is not None:
            self.assertEqual(count('SELECT COUNT(*) FROM audit_log'), a0)

    def test_2_preview_existing_rows_and_permissions(self):
        st, _ = SRV.client(*MACH_MGR).call('POST', '/api/import/items/preview', {'filename': 'rd.csv', 'data': b64(CSV)})
        self.assertEqual(st, 403)
        st, r = SRV.client(*ITEMS_MGR).call('POST', '/api/import/items/preview', {'filename': 'x.csv', 'data': b64('a,b\n1,2\n')})
        self.assertEqual(st, 400, r)

    def test_3_confirm_posts_after_approval(self):
        c = SRV.client(*ITEMS_MGR)
        v0 = count("SELECT COUNT(*) FROM vouchers WHERE type='OPEN'")
        r = ok(c, 'POST', '/api/import/items', {'filename': 'rd.csv', 'data': b64(CSV)})
        self.assertEqual((r['created'], r['opening_lines']), (3, 2))
        self.assertEqual(count("SELECT COUNT(*) FROM vouchers WHERE type='OPEN'"), v0 + 1)
        with db.read() as cn:
            z = db.one(cn, "SELECT qty, avg_cost FROM items WHERE part_no='RD-Z1'")
        self.assertEqual((z['qty'], z['avg_cost']), (5, 0))
        # إعادة المعاينة بعد الترحيل: الأصناف موجودة فتُحدَّث، ولا رصيد افتتاحي جديد ولا تحذير تكلفة
        p = ok(c, 'POST', '/api/import/items/preview', {'filename': 'rd.csv', 'data': b64(CSV)})
        self.assertEqual((p['created'], p['updated'], p['opening_lines']), (0, 3, 0))
        self.assertEqual(p['warning_counts']['unpriced'], 0)
        self.assertEqual([r['part_no'] for r in p['warnings']['no_loc']], ['RD-L1'])


class B_Readiness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not item_id('RD-Z1'):
            ok(SRV.client(*ITEMS_MGR), 'POST', '/api/import/items', {'filename': 'rd.csv', 'data': b64(CSV)})
        with db.tx() as c:
            for code, model, fleet in (('RD-MC1', '', 'heavy'), ('RD-MC2', '777D', 'heavy'), ('RD-CC1', '', 'cost_center')):
                if not db.one(c, 'SELECT id FROM machines WHERE code=?', (code,)):
                    c.execute('INSERT INTO machines(code, type, model, fleet, created_at) VALUES (?,?,?,?,?)',
                              (code, 'شاحنة', model, fleet, core.now_ts()))
            cls.mc1 = db.one(c, "SELECT id FROM machines WHERE code='RD-MC1'")['id']
            cls.mc2 = db.one(c, "SELECT id FROM machines WHERE code='RD-MC2'")['id']
            cls.cc1 = db.one(c, "SELECT id FROM machines WHERE code='RD-CC1'")['id']

    def test_1_each_check(self):
        rep = ok(SRV.client(*ITEMS_MGR), 'GET', '/api/readiness')
        self.assertEqual([s['key'] for s in rep['sections']], ['unpriced', 'no_min', 'no_plan', 'no_model_rate', 'no_loc'])
        for s in rep['sections']:
            self.assertEqual(s['count'], len(s['rows']) if not s['truncated'] else s['count'])
        self.assertEqual(rep['total'], sum(s['count'] for s in rep['sections']))
        z, l, m = item_id('RD-Z1'), item_id('RD-L1'), item_id('RD-M1')
        self.assertIn(z, ids(rep, 'unpriced'))
        self.assertNotIn(m, ids(rep, 'unpriced'))          # بكلفة 7.5
        self.assertNotIn(l, ids(rep, 'unpriced'))          # بلا رصيد
        self.assertIn(m, ids(rep, 'no_min'))
        self.assertNotIn(z, ids(rep, 'no_min'))
        self.assertIn(l, ids(rep, 'no_loc'))
        self.assertNotIn(z, ids(rep, 'no_loc'))
        self.assertIn(self.mc1, ids(rep, 'no_plan'))
        self.assertIn(self.mc2, ids(rep, 'no_plan'))
        self.assertNotIn(self.cc1, ids(rep, 'no_plan'))   # مركز كلفة ليس آلية
        mr = {r['id']: r for r in section(rep, 'no_model_rate')['rows']}
        self.assertTrue(mr[self.mc1]['no_model'] and mr[self.mc1]['no_rate'])
        self.assertFalse(mr[self.mc2]['no_model'])
        self.assertTrue(mr[self.mc2]['no_rate'])
        self.assertNotIn(self.cc1, mr)
        self.assertEqual(section(rep, 'unpriced')['kind'], 'item')
        self.assertEqual(section(rep, 'no_plan')['kind'], 'machine')

    def test_2_fixing_data_removes_row(self):
        m = item_id('RD-M1')
        with db.tx() as c:
            c.execute('UPDATE items SET min_qty=4 WHERE id=?', (m,))
            c.execute("INSERT INTO pm_plans(machine_id, interval, active) VALUES (?, 250, 1)", (self.mc2,))
            for d, h in ((core.add_days(core.today(), -16), 100), (core.add_days(core.today(), -7), 180)):
                c.execute('INSERT INTO meter_readings(machine_id, date, reading, created_at) VALUES (?,?,?,?)', (self.mc2, d, h, core.now_ts()))
        rep = ok(SRV.client(*ITEMS_MGR), 'GET', '/api/readiness')
        self.assertNotIn(m, ids(rep, 'no_min'))
        self.assertNotIn(self.mc2, ids(rep, 'no_plan'))
        self.assertNotIn(self.mc2, ids(rep, 'no_model_rate'))
        self.assertIn(self.mc1, ids(rep, 'no_model_rate'))

    def test_3_read_only(self):
        tables = count("SELECT COUNT(*) FROM sqlite_master")
        before = count('SELECT COUNT(*) FROM items'), count('SELECT SUM(qty) FROM items'), count('SELECT COUNT(*) FROM machines')
        ok(SRV.client(*ITEMS_MGR), 'GET', '/api/readiness?ignored=1')
        after = count('SELECT COUNT(*) FROM items'), count('SELECT SUM(qty) FROM items'), count('SELECT COUNT(*) FROM machines')
        self.assertEqual(before, after)
        self.assertEqual(tables, count("SELECT COUNT(*) FROM sqlite_master"))

    def test_4_permissions(self):
        for who in (VIEWER,):
            c = SRV.client(*who)
            self.assertEqual(c.call('GET', '/api/readiness')[0], 403)
            self.assertEqual(c.call('POST', '/api/readiness/ignore', {'check': 'no_loc', 'id': item_id('RD-L1')})[0], 403)
        for who in (ITEMS_MGR, MACH_MGR, MAINT_MGR, DEV):
            self.assertEqual(SRV.client(*who).call('GET', '/api/readiness')[0], 200, who)


class C_Ignore(unittest.TestCase):
    def test_1_ignore_and_unignore(self):
        c = SRV.client(*ITEMS_MGR)
        tables = count("SELECT COUNT(*) FROM sqlite_master")
        lid = item_id('RD-L1')
        rep0 = ok(c, 'GET', '/api/readiness')
        n0 = section(rep0, 'no_loc')['count']
        r = ok(c, 'POST', '/api/readiness/ignore', {'check': 'no_loc', 'id': lid, 'ignored': 1})
        self.assertTrue(r['ignored'])
        rep = ok(c, 'GET', '/api/readiness')
        self.assertEqual(section(rep, 'no_loc')['count'], n0 - 1)
        self.assertEqual(section(rep, 'no_loc')['ignored_count'], 1)
        self.assertNotIn(lid, ids(rep, 'no_loc'))
        self.assertEqual(rep['total'], rep0['total'] - 1)
        # التجاهل لهذا البند فقط: الصنف نفسه ما زال في «بلا حد طلب»؟ (له حد 1، فلا) — والبنود الأخرى لا تتأثر
        self.assertEqual(section(rep, 'no_min')['count'], section(rep0, 'no_min')['count'])
        rep_i = ok(c, 'GET', '/api/readiness?ignored=1')
        row = next(x for x in section(rep_i, 'no_loc')['rows'] if x['id'] == lid)
        self.assertTrue(row.get('ignored'))
        # يُحفظ في مفتاح إعدادات، بلا جدول جديد
        with db.read() as cn:
            saved = json.loads(core.get_settings(cn)[readiness.SETTING])
        self.assertEqual(saved.get('no_loc'), [lid])
        self.assertEqual(tables, count("SELECT COUNT(*) FROM sqlite_master"))
        # إلغاء التجاهل
        ok(c, 'POST', '/api/readiness/ignore', {'check': 'no_loc', 'id': lid, 'ignored': 0})
        rep = ok(c, 'GET', '/api/readiness')
        self.assertEqual(section(rep, 'no_loc')['count'], n0)
        self.assertIn(lid, ids(rep, 'no_loc'))

    def test_2_fixed_rows_leave_ignore_list(self):
        c = SRV.client(*MACH_MGR)
        lid = item_id('RD-L1')
        ok(c, 'POST', '/api/readiness/ignore', {'check': 'no_loc', 'id': lid, 'ignored': 1})
        with db.tx() as cn:
            cn.execute("UPDATE items SET location='B-1-1' WHERE id=?", (lid,))
        with db.read() as cn:
            mid = db.one(cn, "SELECT id FROM machines WHERE code='RD-MC1'")['id']
        ok(c, 'POST', '/api/readiness/ignore', {'check': 'no_plan', 'id': mid, 'ignored': 1})
        with db.read() as cn:
            saved = json.loads(core.get_settings(cn)[readiness.SETTING])
        self.assertNotIn(lid, saved.get('no_loc', []))
        self.assertEqual(saved.get('no_plan'), [mid])
        # الصنف يعود ثغرة: يظهر من جديد لأن تجاهله القديم حُذف
        with db.tx() as cn:
            cn.execute("UPDATE items SET location='' WHERE id=?", (lid,))
        self.assertIn(lid, ids(ok(c, 'GET', '/api/readiness'), 'no_loc'))
        ok(c, 'POST', '/api/readiness/ignore', {'check': 'no_plan', 'id': mid, 'ignored': 0})

    def test_3_bad_input(self):
        c = SRV.client(*ITEMS_MGR)
        self.assertEqual(c.call('POST', '/api/readiness/ignore', {'check': 'nope', 'id': 1})[0], 400)
        self.assertEqual(c.call('POST', '/api/readiness/ignore', {'check': 'no_loc'})[0], 400)
        self.assertEqual(c.call('POST', '/api/readiness/ignore', {'check': 'no_loc', 'id': 999999})[0], 404)
        with db.tx() as cn:
            core.set_setting(cn, readiness.SETTING, 'not json')
        self.assertEqual(c.call('GET', '/api/readiness')[0], 200)      # إعداد تالف لا يكسر الصفحة


class D_TodayCard(unittest.TestCase):
    def tasks(self, who):
        r = ok(SRV.client(*who), 'GET', '/api/ux/tasks')
        return {t['key']: t for t in r['tasks']}

    def test_1_card_for_items_manage_and_maint_manager(self):
        total = ok(SRV.client(*DEV), 'GET', '/api/readiness')['total']
        self.assertGreater(total, 0)
        for who in (ITEMS_MGR, MAINT_MGR, DEV):
            t = self.tasks(who)
            self.assertIn('readiness', t, who)
            self.assertEqual(t['readiness']['count'], total)
            self.assertEqual(t['readiness']['href'], '#/readiness')
        self.assertNotIn('readiness', self.tasks(MACH_MGR))     # إدارة الآليات وحدها: الصفحة نعم، البطاقة لا
        self.assertNotIn('readiness', self.tasks(VIEWER))

    def test_2_card_hidden_when_all_ignored(self):
        with db.read() as cn:
            raw = readiness._raw(cn)
        saved = {k: sorted({r['id'] for r in rows}) for k, rows in raw.items() if rows}
        with db.tx() as cn:
            core.set_setting(cn, readiness.SETTING, json.dumps(saved))
        try:
            self.assertEqual(ok(SRV.client(*DEV), 'GET', '/api/readiness')['total'], 0)
            self.assertNotIn('readiness', self.tasks(ITEMS_MGR))
            self.assertNotIn('readiness', self.tasks(MAINT_MGR))
        finally:
            with db.tx() as cn:
                core.set_setting(cn, readiness.SETTING, '{}')
        self.assertIn('readiness', self.tasks(ITEMS_MGR))


if __name__ == '__main__':
    r = unittest.main(exit=False, verbosity=1).result
    print('ALL PASSED' if r.wasSuccessful() else 'FAILED')
    sys.exit(0 if r.wasSuccessful() else 1)
