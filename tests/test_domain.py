# -*- coding: utf-8 -*-
"""اختبارات المنطق الأساسي مباشرة على core (بلا HTTP إلا لحارس إخفاء المال): FIFO وحفظ القيمة، كلفة الآلية الموحّدة، إخفاء المال.
التشغيل: python3 tests/test_domain.py   (stdlib unittest فقط)"""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402  (يضبط المسار وقاعدة البيانات المؤقتة)
from app import core, costs, db, reports  # noqa: E402
from app.core import AppError  # noqa: E402

DEV = harness.init_db(demo=True)
_seq = [0]


def new_item(c, cost_note=''):
    _seq[0] += 1
    cat = db.one(c, 'SELECT id FROM categories LIMIT 1')['id']
    return core.create_item(c, DEV, {'part_no': 'TD-%d' % _seq[0], 'name': 'اختبار', 'unit': 'pc', 'category_id': cat})['id']


def machine(c):
    m = db.one(c, "SELECT id FROM machines WHERE code='TD-M1'")
    return m['id'] if m else core.save_machine(c, DEV, {'code': 'TD-M1', 'name': 'آلية اختبار', 'fleet': 'heavy'})['id']


def v(c, vtype, item, qty, cost=None, mid=None):
    ln = {'item_id': item, 'qty': qty}
    if cost is not None:
        ln['unit_cost'] = cost
    d = {'type': vtype, 'lines': [ln], 'reason': 'اختبار'}
    if vtype in ('OUT', 'RET'):
        d.update(machine_id=mid, receiver_name='مستلم')
    return core.create_voucher(c, DEV, d, internal=True)['id']


def total(c, vid):
    return db.one(c, 'SELECT total FROM vouchers WHERE id=?', (vid,))['total']


def value_gap(c, item):
    """قيمة السندات السارية (وارد − صادر) يجب أن تساوي قيمة الرصيد (الكمية × متوسط القيمة)"""
    rows = db.all_rows(c, "SELECT v.type, vl.total FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id "
                          "WHERE vl.item_id=? AND v.status='posted'", (item,))
    posted = sum(r['total'] if r['type'] in ('IN', 'OPEN', 'RET', 'ADJ') else -r['total'] for r in rows)
    it = db.one(c, 'SELECT qty, avg_cost FROM items WHERE id=?', (item,))
    lots = core.item_lots(c, item)
    return abs(posted - it['qty'] * it['avg_cost']), abs(sum(L['left_qty'] for L in lots) - it['qty'])


class FifoCancel(unittest.TestCase):
    """قرار 2026-12-10: إلغاء السند = كأنه لم يكن؛ تُعاد كلفة الصرف اللاحق من الدفعات الحقيقية"""

    def test_cancel_receipt_after_issue_recosts_issue(self):
        with db.tx() as c:
            it, m = new_item(c), machine(c)
            a = v(c, 'IN', it, 10, 5)
            v(c, 'IN', it, 10, 8)
            o = v(c, 'OUT', it, 10, mid=m)
            self.assertAlmostEqual(total(c, o), 50)
            core.cancel_voucher(c, DEV, a, 'فاتورة خاطئة')
            self.assertAlmostEqual(total(c, o), 80)
            self.assertEqual(value_gap(c, it), (0, 0))

    def test_issue_before_later_receipt_is_backfilled(self):
        with db.tx() as c:
            it, m = new_item(c), machine(c)
            a = v(c, 'IN', it, 10, 5)
            o = v(c, 'OUT', it, 10, mid=m)
            v(c, 'IN', it, 10, 8)
            core.cancel_voucher(c, DEV, a, 'فاتورة خاطئة')
            self.assertAlmostEqual(total(c, o), 80)
            self.assertAlmostEqual(db.one(c, 'SELECT qty FROM items WHERE id=?', (it,))['qty'], 0)

    def test_cancel_issue_returns_qty_to_its_lots(self):
        with db.tx() as c:
            it, m = new_item(c), machine(c)
            v(c, 'IN', it, 6, 10)
            v(c, 'IN', it, 10, 20)
            o = v(c, 'OUT', it, 8, mid=m)
            self.assertAlmostEqual(total(c, o), 6 * 10 + 2 * 20)
            core.cancel_voucher(c, DEV, o, 'خطأ')
            self.assertEqual([(L['left_qty'], L['unit_cost']) for L in core.item_lots(c, it)], [(6, 10), (10, 20)])

    def test_insufficient_stock_still_blocks_cancel(self):
        with db.tx() as c:
            it, m = new_item(c), machine(c)
            a = v(c, 'IN', it, 5, 5)
            v(c, 'OUT', it, 5, mid=m)
            with self.assertRaises(AppError):
                core.cancel_voucher(c, DEV, a, 'خطأ')

    def test_random_sequences_conserve_value(self):
        """300 تسلسل عشوائي ثابت البذرة: إدخال/صرف/إرجاع/تسوية/إلغاء — القيمة محفوظة والدفعات = الرصيد"""
        bad = []
        for seed in range(300):
            rnd = random.Random(seed)
            with db.tx() as c:
                it, m = new_item(c), machine(c)
                vids, ops = [], []
                for _ in range(14):
                    op = rnd.choice(['IN', 'IN', 'OUT', 'OUT', 'RET', 'ADJ', 'X'])
                    c.execute('SAVEPOINT s')
                    try:
                        if op == 'X':
                            if not vids:
                                c.execute('RELEASE s')
                                continue
                            x = rnd.choice(vids)
                            core.cancel_voucher(c, DEV, x, 'اختبار')
                        elif op == 'IN':
                            vids.append(v(c, 'IN', it, rnd.randint(1, 10), rnd.choice([5, 8, 13, 20])))
                        elif op == 'OUT':
                            vids.append(v(c, 'OUT', it, rnd.randint(1, 8), mid=m))
                        elif op == 'RET':
                            vids.append(v(c, 'RET', it, rnd.randint(1, 3), mid=m))
                        else:
                            vids.append(v(c, 'ADJ', it, rnd.choice([-2, -1, 1, 2])))
                        ops.append(op)
                    except AppError:
                        c.execute('ROLLBACK TO s')
                    c.execute('RELEASE s')
                gap = value_gap(c, it)
                if gap[0] > 0.01 or gap[1] > 1e-6:
                    bad.append((seed, ' '.join(ops), gap))
        self.assertEqual(bad, [])


class MachineCost(unittest.TestCase):
    """تعريف واحد لكلفة الآلية: البطاقة = تقرير الآلية = تقرير مقارنة الآليات"""

    def test_card_equals_reports_for_every_machine(self):
        with db.read() as c:
            rows = {r['id']: r for r in reports.machines_cost(c, {})['rows']}
            listed = {r['id']: r for r in core.list_machines(c, {'limit': 2000})}
            self.assertTrue(rows)
            for mid, r in rows.items():
                card = core.get_machine_detail(c, mid)
                one = reports.machine_cost(c, {'machine_id': str(mid)})['summary']['grand_total']
                self.assertAlmostEqual(card['cost_all'], r['total'], places=3, msg=r['code'])
                self.assertAlmostEqual(one, r['total'], places=3, msg=r['code'])
                y0 = core.today()[:4] + '-01-01'
                self.assertAlmostEqual(listed[mid]['cost_year'], costs.machine_total(c, mid, y0), places=3, msg=r['code'])

    def test_demo_has_non_parts_costs(self):
        """حتى لا يمر اختبار التطابق على بيانات لا تحوي إلا قطعاً"""
        with db.read() as c:
            t = reports.machines_cost(c, {})['totals']
            self.assertGreater(t['repaired_units'] + t['external'], 0)


# كشف مستقل عن core.is_money_key (حتى لا يختبر الحارس القاعدة بنفسها)
import re  # noqa: E402
SUSPECT = re.compile(r'cost|value|price|amount|charge|total|paid|spen[dt]')
NON_MONEY = {'total_hours', 'total_in', 'total_out', 'total_barrels', 'total_liters', 'tax_rate'}


class MoneyPolicy(unittest.TestCase):

    def test_money_names(self):
        for k in ('cost', 'repair_cost', 'hardware_cost', 'used_value', 'pending_charge', 'auto_amount', 'in_value', 'liter_cost',
                  'cost_per_liter', 'unit_cost', 'total'):
            self.assertTrue(core.is_money_key(k, 1.5), k)
        for k in ('total_hours', 'total_in', 'total_out', 'qty', 'tax_rate', 'balance', 'hour_meter', 'm_per_hour', 'liters'):
            self.assertFalse(core.is_money_key(k, 1.5), k)
        self.assertFalse(core.is_money_key('cost_center', 'مركز كلفة'))     # النصوص لا تُحذف بالقاعدة العامة

    def test_no_money_reaches_user_without_costs_view(self):
        """حارس: يمر على كل مسارات GET كمستخدم بلا «عرض التكاليف» ويفشل إذا وصل رقم مالي"""
        from app import web
        user = harness.make_user([p for p in core.PERMS if p != 'costs_view'], 'td_nocost')
        srv = harness.Server()
        try:
            cl = srv.client(*user)
            with db.read() as c:
                ids = {t: [r['id'] for r in db.all_rows(c, 'SELECT id FROM %s ORDER BY id DESC LIMIT 3' % t)]
                       for t in ('machines', 'items', 'vouchers', 'units', 'invoices', 'work_completions', 'purchase_requests')}
            paths = set()
            for method, rx, perm, fn in web.ROUTES:
                if method != 'GET':
                    continue
                pat = rx.pattern.strip('^$')
                if any(x in pat for x in ('replica', 'export', 'backups', '/dev/', 'attachments', 'logo', 'template', 'print', 'file')):
                    continue
                if '(?P<' not in pat:
                    paths.add(pat)
                    continue
                table = {'/api/machines/': 'machines', '/api/items/': 'items', '/api/vouchers/': 'vouchers', '/api/units/': 'units',
                         '/api/invoices/': 'invoices', '/api/wc/': 'work_completions', '/api/prs/': 'purchase_requests'}
                for pre, t in table.items():
                    if pat.startswith(pre) and pat.count('(?P<') == 1:
                        for i in ids[t]:
                            paths.add(pat.replace(pat[pat.index('(?P<'):pat.index(')', pat.index('(?P<')) + 1], str(i)))
            for name in reports.REPORTS:
                if name not in ('cost-center', 'audit'):
                    paths.add('/api/reports/%s' % name)
            leaks = []

            def walk(o, ep):
                if isinstance(o, dict):
                    for k, x in o.items():
                        if SUSPECT.search(k) and k not in NON_MONEY and isinstance(x, (int, float)) and not isinstance(x, bool) and x:
                            leaks.append('%s → %s' % (ep, k))
                        walk(x, ep)
                elif isinstance(o, list):
                    for x in o[:50]:
                        walk(x, ep)
            for p in sorted(paths):
                st, body = cl.call('GET', p)
                if st == 200 and isinstance(body, (dict, list)):
                    walk(body, p)
            self.assertGreater(len(paths), 60)
            self.assertEqual(sorted(set(leaks)), [])
        finally:
            srv.stop()


if __name__ == '__main__':
    r = unittest.main(exit=False, verbosity=1).result
    print('\nALL PASSED' if r.wasSuccessful() else '\nFAILED')
    sys.exit(0 if r.wasSuccessful() else 1)
