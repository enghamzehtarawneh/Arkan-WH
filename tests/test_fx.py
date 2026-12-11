# -*- coding: utf-8 -*-
"""فواتير الاستيراد بعملة أجنبية: التحويل للدينار، توزيع تكاليف الاستيراد على الأسطر، وتصحيح كلفة ما صُرف.
التشغيل: python3 tests/test_fx.py   (stdlib unittest فقط)"""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402
from app import core, db  # noqa: E402
from app.core import AppError  # noqa: E402

DEV = harness.init_db(demo=True)
_seq = [0]


def new_item(c):
    _seq[0] += 1
    cat = db.one(c, 'SELECT id FROM categories LIMIT 1')['id']
    return core.create_item(c, DEV, {'part_no': 'FX-%d' % _seq[0], 'name': 'اختبار عملة', 'unit': 'pc', 'category_id': cat})['id']


def supplier(c):
    s = db.one(c, "SELECT id FROM suppliers WHERE name='مورد الهند'")
    return s['id'] if s else core.save_simple(c, DEV, 'suppliers', {'name': 'مورد الهند'})['id']


def machine(c):
    m = db.one(c, "SELECT id FROM machines WHERE code='FX-M1'")
    return m['id'] if m else core.save_machine(c, DEV, {'code': 'FX-M1', 'name': 'آلية اختبار', 'fleet': 'heavy'})['id']


def receive(c, lines, inv_no, currency='INR', rate=0.008, **kw):
    d = {'type': 'IN', 'supplier_id': supplier(c), 'invoice_no': inv_no, 'currency': currency, 'fx_rate': rate, 'fx_date': '2026-12-01',
         'lines': [{'item_id': i, 'qty': q, 'unit_cost': p} for i, q, p in lines]}
    d.update(kw)
    return core.create_voucher(c, DEV, d, internal=True)


def issue(c, item, qty):
    return core.create_voucher(c, DEV, {'type': 'OUT', 'machine_id': machine(c), 'receiver_name': 'م', 'lines': [{'item_id': item, 'qty': qty}]},
                               internal=True)['id']


def line(c, vid, item):
    return db.one(c, 'SELECT * FROM voucher_lines WHERE voucher_id=? AND item_id=?', (vid, item))


def inv(c, inv_id):
    return db.one(c, 'SELECT * FROM invoices WHERE id=?', (inv_id,))


def value_gap(c, item):
    rows = db.all_rows(c, "SELECT v.type, vl.total FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id "
                          "WHERE vl.item_id=? AND v.status='posted'", (item,))
    posted = sum(r['total'] if r['type'] in ('IN', 'OPEN', 'RET', 'ADJ') else -r['total'] for r in rows)
    it = db.one(c, 'SELECT qty, avg_cost FROM items WHERE id=?', (item,))
    return abs(posted - it['qty'] * it['avg_cost'])


class WorkedExample(unittest.TestCase):
    """مثال العيّنة: 21,000 روبية × 0.008 = 168 د.أ + شحن 25 + جمارك 20 + تخليص 15 = 228 د.أ"""

    def test_inr_invoice_with_landed_costs(self):
        with db.tx() as c:
            seal, filt = new_item(c), new_item(c)
            r = receive(c, [(seal, 10, 1200), (filt, 20, 450)], 'IND-001')
            iid = r['invoice_id']
            i = inv(c, iid)
            self.assertEqual((i['currency'], i['fx_rate'], i['fx_date']), ('INR', 0.008, '2026-12-01'))
            self.assertAlmostEqual(i['fx_amount'], 21000, places=6)
            self.assertAlmostEqual(i['amount'], 168.0, places=6)
            ls = line(c, r['id'], seal)
            self.assertAlmostEqual(ls['fx_price'], 1200)
            self.assertAlmostEqual(ls['unit_cost'], 9.6, places=6)
            for kind, amt in (('freight', 25), ('customs', 20), ('clearance', 15)):
                core.add_invoice_charge(c, DEV, iid, {'kind': kind, 'amount': amt, 'ref': 'X'})
            ls, lf = line(c, r['id'], seal), line(c, r['id'], filt)
            self.assertAlmostEqual(ls['landed_share'], 34.285714, places=5)
            self.assertAlmostEqual(lf['landed_share'], 25.714286, places=5)
            self.assertAlmostEqual(ls['unit_cost'], 13.028571, places=5)
            self.assertAlmostEqual(lf['unit_cost'], 4.885714, places=5)
            self.assertAlmostEqual(ls['total'] + lf['total'], 228.0, places=6)
            self.assertAlmostEqual(db.one(c, 'SELECT total FROM vouchers WHERE id=?', (r['id'],))['total'], 228.0, places=6)
            i = inv(c, iid)
            self.assertAlmostEqual(i['amount'], 168.0, places=6, msg='قيمة المورد لا تشمل الشحن والجمارك')
            det = core.get_invoice_detail(c, iid)
            self.assertEqual(len(det['charges']), 3)
            self.assertAlmostEqual(det['landed_applied'], 60.0, places=6)
            self.assertEqual(len(det['fx_lines']), 2)
            self.assertAlmostEqual(db.one(c, 'SELECT avg_cost FROM items WHERE id=?', (seal,))['avg_cost'], 13.028571, places=5)
            self.assertLess(value_gap(c, seal), 0.001)

    def test_import_tax_recoverable_toggle(self):
        with db.tx() as c:
            seal, filt = new_item(c), new_item(c)
            r = receive(c, [(seal, 10, 1200), (filt, 20, 450)], 'IND-TAX')
            iid = r['invoice_id']
            core.add_invoice_charge(c, DEV, iid, {'kind': 'freight', 'amount': 60})
            core.add_invoice_charge(c, DEV, iid, {'kind': 'import_tax', 'amount': 36})
            tot = lambda: db.one(c, 'SELECT total FROM vouchers WHERE id=?', (r['id'],))['total']
            self.assertAlmostEqual(tot(), 228.0, places=6, msg='الضريبة المستردة لا تدخل الكلفة')
            core.set_invoice_fx(c, DEV, iid, {'fx_rate': 0.008, 'tax_recoverable': 0})
            self.assertAlmostEqual(tot(), 264.0, places=6)
            core.set_invoice_fx(c, DEV, iid, {'fx_rate': 0.008, 'tax_recoverable': 1})
            self.assertAlmostEqual(tot(), 228.0, places=6)


class Recost(unittest.TestCase):
    def test_late_charge_recosts_issued(self):
        with db.tx() as c:
            it = new_item(c)
            r = receive(c, [(it, 10, 1000)], 'IND-LATE')          # 8 د.أ للوحدة
            out = issue(c, it, 4)
            self.assertAlmostEqual(line(c, out, it)['unit_cost'], 8.0, places=6)
            res = core.add_invoice_charge(c, DEV, r['invoice_id'], {'kind': 'clearance', 'amount': 20})   # +2 للوحدة
            self.assertEqual(res['recosted_vouchers'], 1)
            self.assertAlmostEqual(line(c, out, it)['unit_cost'], 10.0, places=6)
            self.assertAlmostEqual(db.one(c, 'SELECT total FROM vouchers WHERE id=?', (out,))['total'], 40.0, places=6)
            core.delete_invoice_charge(c, DEV, db.one(c, 'SELECT id FROM invoice_charges WHERE invoice_id=?', (r['invoice_id'],))['id'])
            self.assertAlmostEqual(line(c, out, it)['unit_cost'], 8.0, places=6)
            self.assertLess(value_gap(c, it), 0.001)

    def test_rate_correction(self):
        with db.tx() as c:
            it = new_item(c)
            r = receive(c, [(it, 5, 1000)], 'IND-RATE')
            out = issue(c, it, 5)
            core.set_invoice_fx(c, DEV, r['invoice_id'], {'fx_rate': 0.0085, 'fx_date': '2026-12-05'})
            self.assertAlmostEqual(line(c, r['id'], it)['unit_cost'], 8.5, places=6)
            self.assertAlmostEqual(line(c, out, it)['unit_cost'], 8.5, places=6)
            i = inv(c, r['invoice_id'])
            self.assertAlmostEqual(i['amount'], 42.5, places=6)
            self.assertEqual(i['fx_date'], '2026-12-05')

    def test_two_receipts_one_invoice_and_cancel(self):
        with db.tx() as c:
            a, b = new_item(c), new_item(c)
            r1 = receive(c, [(a, 10, 1000)], 'IND-2R')               # 80 د.أ
            r2 = receive(c, [(b, 10, 1000)], 'IND-2R')               # 80 د.أ
            self.assertEqual(r1['invoice_id'], r2['invoice_id'])
            core.add_invoice_charge(c, DEV, r1['invoice_id'], {'kind': 'freight', 'amount': 40})
            self.assertAlmostEqual(line(c, r1['id'], a)['landed_share'], 20, places=6)
            core.cancel_voucher(c, DEV, r2['id'], 'خطأ')
            self.assertAlmostEqual(line(c, r1['id'], a)['landed_share'], 40, places=6, msg='الشحن كله على ما بقي')
            self.assertAlmostEqual(line(c, r1['id'], a)['unit_cost'], 12.0, places=6)
            self.assertAlmostEqual(inv(c, r1['invoice_id'])['amount'], 80.0, places=6)


class Validation(unittest.TestCase):
    def test_rejects(self):
        with db.tx() as c:
            it = new_item(c)
            for kw, msg in (({'rate': 0}, 'سعر الصرف'), ({'rate': ''}, 'سعر الصرف'), ({'currency': 'RUPEE'}, 'رمز العملة')):
                args = {'currency': 'INR', 'rate': 0.008}
                args.update(kw)
                with self.assertRaises(AppError) as e:
                    receive(c, [(it, 1, 100)], 'IND-BAD', **args)
                self.assertIn(msg, e.exception.message)
            with self.assertRaises(AppError) as e:
                core.create_voucher(c, DEV, {'type': 'IN', 'supplier_id': supplier(c), 'currency': 'INR', 'fx_rate': 0.008,
                                             'lines': [{'item_id': it, 'qty': 1, 'unit_cost': 100}]}, internal=True)
            self.assertIn('رقم الفاتورة', e.exception.message)
            receive(c, [(it, 1, 100)], 'IND-MIX')
            with self.assertRaises(AppError) as e:
                receive(c, [(it, 1, 1)], 'IND-MIX', currency='JOD')
            self.assertIn('بعملة', e.exception.message)
            with self.assertRaises(AppError) as e:
                receive(c, [(it, 1, 100)], 'IND-MIX', rate=0.009)
            self.assertIn('تصحيح سعر الصرف', e.exception.message)
            receive(c, [(it, 1, 100)], 'IND-MIX', rate=0.008)       # نفس السعر: مقبول
            with self.assertRaises(AppError):
                core.add_invoice_charge(c, DEV, db.one(c, "SELECT id FROM invoices WHERE invoice_no='IND-MIX'")['id'], {'kind': 'bribe', 'amount': 5})

    def test_jod_invoice_unchanged(self):
        with db.tx() as c:
            it = new_item(c)
            r = core.create_voucher(c, DEV, {'type': 'IN', 'supplier_id': supplier(c), 'invoice_no': 'JO-1',
                                             'lines': [{'item_id': it, 'qty': 3, 'unit_cost': 7.5}]}, internal=True)
            ln = line(c, r['id'], it)
            self.assertEqual((ln['unit_cost'], ln['fx_price'], ln['base_cost'], ln['landed_share']), (7.5, None, None, 0))
            i = inv(c, r['invoice_id'])
            self.assertEqual((i['currency'], i['fx_rate'], i['fx_amount']), ('JOD', 1, 0))
            self.assertAlmostEqual(i['amount'], 22.5)
            core.add_invoice_charge(c, DEV, r['invoice_id'], {'kind': 'freight', 'amount': 3})   # شحن محلي على فاتورة دينار
            self.assertAlmostEqual(line(c, r['id'], it)['unit_cost'], 8.5, places=6)
            self.assertAlmostEqual(inv(c, r['invoice_id'])['amount'], 22.5)

    def test_late_invoice_in_foreign_currency(self):
        with db.tx() as c:
            it = new_item(c)
            r = core.create_voucher(c, DEV, {'type': 'IN', 'supplier_id': supplier(c), 'awaiting_invoice': 1,
                                             'lines': [{'item_id': it, 'qty': 4}]}, internal=True)
            out = issue(c, it, 2)
            ln = line(c, r['id'], it)
            res = core.attach_receipt_invoice(c, DEV, r['id'], {'invoice_no': 'IND-LATE-INV', 'currency': 'INR', 'fx_rate': 0.008,
                                                                'lines': [{'line_id': ln['id'], 'unit_cost': 2500}]})
            self.assertAlmostEqual(line(c, r['id'], it)['unit_cost'], 20.0, places=6)
            self.assertAlmostEqual(line(c, out, it)['unit_cost'], 20.0, places=6)
            self.assertEqual(inv(c, res['invoice_id'])['currency'], 'INR')


class Fuzz(unittest.TestCase):
    """حفظ القيمة مع فواتير أجنبية وتكاليف وتصحيح أسعار وإلغاءات عشوائية"""

    def test_value_conservation(self):
        rnd = random.Random(46)
        with db.tx() as c:
            items = [new_item(c) for _ in range(3)]
            invs, rec = [], []
            for step in range(120):
                op = rnd.random()
                try:
                    if op < 0.35:
                        it = rnd.choice(items)
                        r = receive(c, [(it, rnd.randint(1, 9), rnd.randint(100, 3000))], 'FZ-%d' % rnd.randint(1, 4), rate=0.008)
                        invs.append(r['invoice_id'])
                        rec.append(r['id'])
                    elif op < 0.6:
                        it = rnd.choice(items)
                        q = db.one(c, 'SELECT qty FROM items WHERE id=?', (it,))['qty']
                        if q >= 1:
                            issue(c, it, rnd.randint(1, int(q)))
                    elif op < 0.75 and invs:
                        core.add_invoice_charge(c, DEV, rnd.choice(invs), {'kind': rnd.choice(list(core.CHARGE_KINDS)), 'amount': rnd.randint(1, 50)})
                    elif op < 0.85 and invs:
                        iid = rnd.choice(invs)
                        core.set_invoice_fx(c, DEV, iid, {'fx_rate': inv(c, iid)['fx_rate'], 'tax_recoverable': rnd.randint(0, 1)})
                    elif op < 0.92:
                        ch = db.one(c, 'SELECT id FROM invoice_charges ORDER BY RANDOM() LIMIT 1')
                        if ch:
                            core.delete_invoice_charge(c, DEV, ch['id'])
                    elif rec:
                        core.cancel_voucher(c, DEV, rec.pop(rnd.randrange(len(rec))), 'fuzz')
                except AppError:
                    pass
            self.assertTrue(len(set(invs)) >= 3 and db.one(c, 'SELECT COUNT(*) AS n FROM invoice_charges')['n'] > 0)
            for it in items:
                self.assertLess(value_gap(c, it), 0.01, 'item %s' % it)
            for iid in set(invs):
                i = inv(c, iid)
                charges = db.one(c, "SELECT COALESCE(SUM(amount),0) AS s FROM invoice_charges WHERE invoice_id=? AND (kind<>'import_tax' OR ?=0)",
                                 (iid, i['tax_recoverable']))['s']
                n = db.one(c, "SELECT COUNT(*) AS n, COALESCE(SUM(l.landed_share),0) AS s FROM voucher_lines l JOIN vouchers v ON v.id=l.voucher_id "
                              "WHERE v.invoice_id=? AND v.status='posted'", (iid,))
                if n['n']:
                    self.assertAlmostEqual(n['s'], charges, places=4)


if __name__ == '__main__':
    r = unittest.main(exit=False, verbosity=1).result
    print('\nALL PASSED' if r.wasSuccessful() else '\nFAILED')
    sys.exit(0 if r.wasSuccessful() else 1)
