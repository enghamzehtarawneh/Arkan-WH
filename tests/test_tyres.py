# -*- coding: utf-8 -*-
"""الإطارات على خطوتين (بناء .8): المستودع يصرف بـ S/N، والمهندس يؤكد التركيب، الاعتراض والإرجاع، النقل المباشر،
المُصلَّح والمستعمل، إلغاء السند، سبب الفك الإلزامي، التقرير وتصدير Excel متعدد الأوراق.
التشغيل: python3 tests/test_tyres.py   (stdlib unittest فقط)"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402
from app import core, db, tyreflow, units, tires, notify  # noqa: E402
from app.core import AppError  # noqa: E402

DEV = harness.init_db(demo=True)
_seq = [0]


def as_role(role):
    u = dict(DEV)
    u.update(role='custom', perms=json.dumps(core.TEMPLATES[role]['perms']), _perms=None)
    u.pop('_perms')
    return u


STORE, ENG = as_role('storekeeper'), as_role('mech_engineer')


def sn():
    _seq[0] += 1
    return 'TT%05d' % _seq[0]


def tyre_item(c):
    return db.one(c, "SELECT * FROM items WHERE part_no='TYR-2700R49'")


def truck(c, code='777D-03'):
    return db.one(c, 'SELECT * FROM machines WHERE code=?', (code,))


def stock_in(c, it, n=4):
    core.create_voucher(c, DEV, {'type': 'IN', 'lines': [{'item_id': it['id'], 'qty': n, 'unit_cost': 9000}], 'reason': 'اختبار'}, internal=True)


def issue_new(c, m, it, serials, user=None):
    return core.create_voucher(c, user or STORE, {'type': 'OUT', 'machine_id': m['id'], 'receiver_name': 'فني', 'date': core.today(),
                                                  'lines': [{'item_id': it['id'], 'qty': len(serials),
                                                             'tyres': [{'serial_no': s, 'brand': 'Goodyear RL-4H', 'size': '27.00R49', 'spec': 'L5'} for s in serials]}]},
                               internal=False)


def unit_by_sn(c, s):
    return db.one(c, "SELECT * FROM units WHERE serial_no=?", (s,))


def free_pos(c, m):
    used = {r['position'] for r in db.all_rows(c, "SELECT position FROM units WHERE machine_id=? AND status='mounted'", (m['id'],))}
    return [p for p in tires.positions_for(m) if p not in used and p != 'احتياط']


class IssueAndFit(unittest.TestCase):
    def test_voucher_requires_serial_per_tyre(self):
        with db.tx() as c:
            it, m = tyre_item(c), truck(c)
            stock_in(c, it)
            with self.assertRaises(AppError):
                core.create_voucher(c, STORE, {'type': 'OUT', 'machine_id': m['id'], 'receiver_name': 'x', 'lines': [{'item_id': it['id'], 'qty': 2}]})
            with self.assertRaises(AppError):
                issue_new(c, m, it, ['DUP1', 'DUP1'])
            with self.assertRaises(AppError):
                core.create_voucher(c, STORE, {'type': 'OUT', 'machine_id': m['id'], 'receiver_name': 'x',
                                               'lines': [{'item_id': it['id'], 'qty': 1.5, 'tyres': [{'serial_no': 'A'}]}]})

    def test_issue_then_engineer_fits(self):
        with db.tx() as c:
            it, m = tyre_item(c), truck(c)
            stock_in(c, it)
            s = sn()
            v = issue_new(c, m, it, [s])
            u = unit_by_sn(c, s)
            self.assertEqual((u['status'], u['machine_id'], u['spec'], u['origin']), ('issued', m['id'], 'L5', 'new'))
            self.assertGreater(u['cost'], 0)
            p = tyreflow.pending(c)
            row = [r for r in p['rows'] if r['id'] == u['id']][0]
            self.assertEqual((row['voucher_no'], row['kind_label'], row['late']), (v['no'], 'جديد', False))
            # المستودع لا يؤكد التركيب، والمهندس لا يصرف
            with self.assertRaises(AppError):
                tyreflow.fit(c, as_role('store_assistant'), u['id'], {'confirm': 1, 'hour_meter': m['hour_meter'] + 5, 'position': 'احتياط'})
            with self.assertRaises(AppError):
                core.create_voucher(c, ENG, {'type': 'OUT', 'machine_id': m['id'], 'receiver_name': 'x', 'lines': [{'item_id': it['id'], 'qty': 1}]})
            with self.assertRaises(AppError):        # بلا تأكيد
                tyreflow.fit(c, ENG, u['id'], {'hour_meter': m['hour_meter'] + 5, 'position': 'احتياط'})
            with self.assertRaises(AppError):        # بلا عداد
                tyreflow.fit(c, ENG, u['id'], {'confirm': 1, 'position': 'احتياط'})
            with self.assertRaises(AppError):        # موقع غير موجود على القلاب
                tyreflow.fit(c, ENG, u['id'], {'confirm': 1, 'hour_meter': m['hour_meter'] + 5, 'position': 'خلفي يمين أمامي'})
            hm = m['hour_meter'] + 5
            pos = tires.positions_for(m)[0]
            busy = db.one(c, "SELECT * FROM units WHERE machine_id=? AND status='mounted' AND position=?", (m['id'], pos))
            if busy:
                with self.assertRaises(AppError):    # الموقع مشغول بلا سبب فك
                    tyreflow.fit(c, ENG, u['id'], {'confirm': 1, 'hour_meter': hm, 'position': pos})
            r = tyreflow.fit(c, ENG, u['id'], {'confirm': 1, 'hour_meter': hm, 'position': pos, 'depth': 75, 'reason': 'بديل لإطار مفكوك',
                                               'replace': {'reason': 'قطع / جرح', 'condition': 'scrap', 'depth': 14}})
            u = unit_by_sn(c, s)
            self.assertEqual((u['status'], u['position'], u['mount_hour_meter']), ('mounted', pos, hm))
            if busy:
                old = db.one(c, 'SELECT * FROM units WHERE id=?', (busy['id'],))
                self.assertEqual((old['status'], r['dismounted']['id']), ('in_stock', busy['id']))
                ev = db.one(c, "SELECT * FROM unit_events WHERE unit_id=? AND type='dismount' ORDER BY id DESC LIMIT 1", (busy['id'],))
                self.assertEqual(ev['reason'], 'قطع / جرح')
            mev = db.one(c, "SELECT * FROM unit_events WHERE unit_id=? AND type='mount'", (u['id'],))
            self.assertEqual(mev['voucher_id'], v['id'])        # الكلفة من سند الصرف، لا كلفة إضافية على الآلية
            self.assertEqual(db.scalar(c, 'SELECT COUNT(*) FROM tire_depths WHERE unit_id=?', (u['id'],)), 1)
            # يظهر في التقرير وخريطة الآلية
            rep = tyreflow.report(c, {'scope': 'machine', 'machine_id': m['id']})
            self.assertTrue(any(x['serial_no'] == s and x['spec'] == 'L5' for x in rep['current']))
            self.assertTrue(any(h['serial_no'] == s and h['type'] == 'issue' for h in rep['history']))
            self.assertEqual(len(rep['map']), 1)

    def test_reject_and_unissue_returns_to_stock(self):
        with db.tx() as c:
            it, m = tyre_item(c), truck(c, '777D-02')
            stock_in(c, it)
            q0 = db.scalar(c, 'SELECT qty FROM items WHERE id=?', (it['id'],))
            s = sn()
            issue_new(c, m, it, [s])
            u = unit_by_sn(c, s)
            with self.assertRaises(AppError):
                tyreflow.reject(c, ENG, u['id'], {})
            tyreflow.reject(c, ENG, u['id'], {'notes': 'الإطار رُكّب على 777D-01'})
            row = [r for r in tyreflow.pending(c)['rows'] if r['id'] == u['id']][0]
            self.assertEqual((row['issue_flag'], row['reject_note']), ('rejected', 'الإطار رُكّب على 777D-01'))
            with self.assertRaises(AppError):
                tyreflow.unissue(c, ENG, u['id'], {})
            r = tyreflow.unissue(c, STORE, u['id'], {})
            u = unit_by_sn(c, s)
            self.assertEqual((u['status'], u['machine_id'], u['never_mounted']), ('in_stock', None, 1))
            self.assertTrue(r['voucher_no'].startswith('RET'))
            self.assertAlmostEqual(db.scalar(c, 'SELECT qty FROM items WHERE id=?', (it['id'],)), q0)
            # يُصرف من جديد برقمه على الآلية الصحيحة (سند صرف تلقائي)
            m1 = truck(c, '777D-01')
            r2 = tyreflow.issue_registered(c, STORE, u['id'], {'machine_id': m1['id']})
            self.assertTrue(r2['voucher_no'])
            self.assertEqual(unit_by_sn(c, s)['status'], 'issued')
            self.assertAlmostEqual(db.scalar(c, 'SELECT qty FROM items WHERE id=?', (it['id'],)), q0 - 1)

    def test_cancel_voucher_before_and_after_fit(self):
        with db.tx() as c:
            it, m = tyre_item(c), truck(c, '777C-04')
            stock_in(c, it)
            s1, s2 = sn(), sn()
            v = issue_new(c, m, it, [s1])
            core.cancel_voucher(c, DEV, v['id'], 'خطأ')
            self.assertEqual((unit_by_sn(c, s1)['status'], unit_by_sn(c, s1)['never_mounted']), ('in_stock', 1))
            v2 = issue_new(c, m, it, [s2])
            tyreflow.fit(c, ENG, unit_by_sn(c, s2)['id'], {'confirm': 1, 'hour_meter': m['hour_meter'] + 1, 'position': 'احتياط'})
            with self.assertRaises(AppError):
                core.cancel_voucher(c, DEV, v2['id'], 'خطأ')
            # الرقم المسجّل مسبقاً في المستودع يُعاد استخدامه في سند جديد
            v3 = issue_new(c, m, it, [s1])
            self.assertEqual(unit_by_sn(c, s1)['status'], 'issued')
            self.assertEqual(db.scalar(c, "SELECT COUNT(*) FROM units WHERE serial_no=?", (s1,)), 1)
            self.assertTrue(v3['id'])


class RepairedUsedTransfer(unittest.TestCase):
    def _mounted(self, c, m):
        it = tyre_item(c)
        stock_in(c, it)
        s = sn()
        issue_new(c, m, it, [s])
        u = unit_by_sn(c, s)
        tyreflow.fit(c, ENG, u['id'], {'confirm': 1, 'hour_meter': m['hour_meter'] + 10, 'position': 'احتياط', 'depth': 70})
        return unit_by_sn(c, s)

    def test_used_and_repaired_costs(self):
        with db.tx() as c:
            m, m2 = truck(c, '777D-01'), truck(c, '777D-02')
            u = self._mounted(c, m)
            hm0 = db.scalar(c, 'SELECT hour_meter FROM machines WHERE id=?', (m['id'],))
            with self.assertRaises(AppError):         # سبب الفك إلزامي للإطار
                units.dismount(c, ENG, u['id'], {'hour_meter': hm0 + 100})
            units.dismount(c, ENG, u['id'], {'hour_meter': hm0 + 100, 'reason': 'فصل نقل لآلية أخرى', 'condition': 'good', 'depth': 60})
            # مستعمل: الصرف بلا سند وبلا كلفة
            r = tyreflow.issue_registered(c, STORE, u['id'], {'machine_id': m2['id']})
            self.assertIsNone(r['voucher_id'])
            row = [x for x in tyreflow.pending(c)['rows'] if x['id'] == u['id']][0]
            self.assertEqual(row['kind_label'], 'مستعمل')
            hm2 = db.scalar(c, 'SELECT hour_meter FROM machines WHERE id=?', (m2['id'],))
            tyreflow.fit(c, ENG, u['id'], {'confirm': 1, 'hour_meter': hm2 + 1, 'position': 'احتياط'})
            mev = db.one(c, "SELECT * FROM unit_events WHERE unit_id=? AND type='mount' ORDER BY id DESC LIMIT 1", (u['id'],))
            self.assertEqual((mev['cost'], mev['voucher_id'], mev['machine_id']), (0, None, m2['id']))
            self.assertAlmostEqual(unit_by_sn(c, u['serial_no'])['total_hours'], 100)
            # مُصلَّح: كلفة الإصلاح تُحمَّل على الآلية عند التركيب
            units.dismount(c, ENG, u['id'], {'hour_meter': hm2 + 50, 'reason': 'قطع / جرح', 'condition': 'repair'})
            with self.assertRaises(AppError):         # يحتاج إصلاح: لا يُصرف
                tyreflow.issue_registered(c, STORE, u['id'], {'machine_id': m['id']})
            sup = db.one(c, 'SELECT id FROM suppliers LIMIT 1')['id']
            ev = units.send_repair(c, DEV, u['id'], {'supplier_id': sup, 'reason': 'رقعة'})
            units.receive_repair(c, DEV, ev['id'], {'cost': 185})
            tyreflow.issue_registered(c, STORE, u['id'], {'machine_id': m['id']})
            row = [x for x in tyreflow.pending(c)['rows'] if x['id'] == u['id']][0]
            self.assertEqual(row['kind_label'], 'مُصلَّح')
            hm = db.scalar(c, 'SELECT hour_meter FROM machines WHERE id=?', (m['id'],))
            tyreflow.fit(c, ENG, u['id'], {'confirm': 1, 'hour_meter': hm + 1, 'position': 'احتياط'})
            mev = db.one(c, "SELECT * FROM unit_events WHERE unit_id=? AND type='mount' ORDER BY id DESC LIMIT 1", (u['id'],))
            self.assertAlmostEqual(mev['cost'], 185)
            self.assertTrue(any(abs(x['cost'] - 185) < 1e-6 for x in units.machine_charges(c, m['id'])))

    def test_direct_transfer_keeps_history_no_cost(self):
        with db.tx() as c:
            m, m2 = truck(c, '777D-01'), truck(c, '777D-03')
            u = self._mounted(c, m)
            hm, hm2 = db.scalar(c, 'SELECT hour_meter FROM machines WHERE id=?', (m['id'],)), db.scalar(c, 'SELECT hour_meter FROM machines WHERE id=?', (m2['id'],))
            with self.assertRaises(AppError):         # سبب النقل إلزامي
                tyreflow.transfer(c, ENG, u['id'], {'machine_id': m2['id'], 'from_hour_meter': hm + 40, 'hour_meter': hm2 + 1, 'position': 'احتياط'})
            tyreflow.transfer(c, ENG, u['id'], {'machine_id': m2['id'], 'from_hour_meter': hm + 40, 'hour_meter': hm2 + 1, 'position': 'احتياط',
                                                'reason': 'توحيد المقاسات', 'depth': 66})
            x = unit_by_sn(c, u['serial_no'])
            self.assertEqual((x['status'], x['machine_id'], x['mount_hour_meter'], x['id']), ('mounted', m2['id'], hm2 + 1, u['id']))
            self.assertAlmostEqual(x['total_hours'], 40)
            mev = db.one(c, "SELECT * FROM unit_events WHERE unit_id=? AND type='mount' ORDER BY id DESC LIMIT 1", (u['id'],))
            self.assertEqual((mev['cost'], mev['voucher_id']), (0, None))
            self.assertEqual(db.scalar(c, 'SELECT COUNT(*) FROM tire_depths WHERE unit_id=?', (u['id'],)), 3)
            dm = db.one(c, "SELECT * FROM unit_events WHERE unit_id=? AND type='dismount' ORDER BY id DESC LIMIT 1", (u['id'],))
            self.assertIn('توحيد المقاسات', dm['reason'])
            # تبديل موقع على نفس الآلية
            fp = free_pos(c, m2)
            if fp:
                tyreflow.transfer(c, ENG, u['id'], {'machine_id': m2['id'], 'hour_meter': hm2 + 5, 'position': fp[0], 'reason': 'تدوير'})
                self.assertEqual(unit_by_sn(c, u['serial_no'])['position'], fp[0])


class ReportsAlerts(unittest.TestCase):
    def test_scopes_and_late_alert(self):
        with db.tx() as c:
            rc = tyreflow.report(c, {'scope': 'class', 'class': 'dump_truck'})
            self.assertTrue(rc['current'] and all(tires.class_of(m) == 'dump_truck' for m in rc['machines']))
            ra = tyreflow.report(c, {'scope': 'all'})
            self.assertGreaterEqual(len(ra['current']), len(rc['current']))
            with self.assertRaises(AppError):
                tyreflow.report(c, {'scope': 'class', 'class': 'x'})
            it, m = tyre_item(c), truck(c, '777D-02')
            stock_in(c, it)
            s = sn()
            issue_new(c, m, it, [s])
            u = unit_by_sn(c, s)
            c.execute("UPDATE unit_events SET created_at='2020-01-01 08:00:00' WHERE unit_id=? AND type='issue'", (u['id'],))
            self.assertTrue(any(a['id'] == u['id'] for a in tyreflow.alerts(c)))
            out = notify.collect(c)
            self.assertTrue(any(k.startswith('tyre-pend:%d:' % u['id']) for k, *_ in out['tires']))

    def test_depth_reading_needs_meter(self):
        with db.tx() as c:
            t = db.one(c, "SELECT * FROM units WHERE kind='tire' AND status='mounted' LIMIT 1")
            with self.assertRaises(AppError):
                tires.add_depths(c, ENG, {'machine_id': t['machine_id'], 'readings': [{'unit_id': t['id'], 'depth': 30}]})


class HttpExport(unittest.TestCase):
    def test_routes_and_multi_sheet_export(self):
        h = harness.Server()
        try:
            a = h.client('dev', 'dev1234567')
            st, p = a.call('GET', '/api/tires/pending')
            self.assertEqual(st, 200)
            self.assertIn('rows', p)
            st, r = a.call('GET', '/api/tires/report?scope=all')
            self.assertEqual((st, r['scope']), (200, 'all'))
            u, pw = harness.make_user(core.TEMPLATES['mech_engineer']['perms'], 'tyre_eng')
            e = h.client(u, pw)
            st, _ = e.call('POST', '/api/tyres/1/issue', {'machine_id': 1})
            self.assertEqual(st, 403)                      # المهندس لا يصرف
            st, raw = a.call('POST', '/api/export', {'title': 'تقرير', 'sheets': [
                {'title': 'الإطارات الحالية', 'columns': [{'label': 'S/N'}], 'rows': [['A1']]},
                {'title': 'سجل التركيب والفك', 'columns': [{'label': 'S/N'}], 'rows': [['A1']]},
                {'title': 'قراءات العمق', 'columns': [{'label': 'S/N'}], 'rows': []}]})
            self.assertEqual(st, 200)
            import io
            import zipfile
            z = zipfile.ZipFile(io.BytesIO(raw))
            self.assertEqual(len([n for n in z.namelist() if n.startswith('xl/worksheets/sheet')]), 3)
        finally:
            h.stop()


if __name__ == '__main__':
    r = unittest.main(exit=False, verbosity=1).result
    print('ALL PASSED' if r.wasSuccessful() else 'FAILED')
    sys.exit(0 if r.wasSuccessful() else 1)
