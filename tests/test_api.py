# -*- coding: utf-8 -*-
"""اختبار تكاملي للخادم: يشغّل الخادم على قاعدة بيانات مؤقتة ويختبر كل المسارات والمنطق المحاسبي"""
import base64
import urllib.parse
import re
import http.cookiejar
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

TMP = tempfile.mkdtemp(prefix='wms_test_')
os.environ['WMS_DATA'] = TMP
os.environ['WMS_PORT'] = '8765'
sys.path.insert(0, '/home/claude/wms')

from app import agent, config, db, web  # noqa
from http.server import ThreadingHTTPServer  # noqa

db.init()
srv = ThreadingHTTPServer(('127.0.0.1', 8765), web.Handler)
srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = 'http://127.0.0.1:8765'
FAILS = []


def client():
    cj = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))


def call(op, method, path, body=None, expect=200, raw=False):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    if data is not None:
        req.add_header('Content-Type', 'application/json')
    try:
        r = op.open(req)
        status, payload = r.status, r.read()
        ctype = r.headers.get('Content-Type', '')
    except urllib.error.HTTPError as e:
        status, payload, ctype = e.code, e.read(), e.headers.get('Content-Type', '')
    if status != expect:
        msg = '%s %s -> %s (expected %s): %s' % (method, path, status, expect, payload[:300].decode('utf-8', 'replace'))
        FAILS.append(msg)
        print('FAIL', msg)
    if raw or 'json' not in ctype:
        return payload
    return json.loads(payload.decode('utf-8'))


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print('FAIL', msg)
    else:
        print('ok  ', msg)


def approx(a, b, tol=0.001):
    return abs((a or 0) - (b or 0)) <= tol


def capped_report_check(name, keys):
    """التقرير المقصوص (ROW_CAP صغير) يعطي نفس المجاميع والتجميعات كالتقرير الكامل، مع علامة القص والعدد الحقيقي"""
    from app import reports as _rp
    full = call(admin, 'GET', '/api/reports/' + name)
    n = len(full['rows'])
    cap0, _rp.ROW_CAP = _rp.ROW_CAP, max(0, min(2, n - 1))
    try:
        cut = call(admin, 'GET', '/api/reports/' + name)
    finally:
        _rp.ROW_CAP = cap0
    check(n >= 1 and cut['truncated'] and len(cut['rows']) == min(2, n - 1) and cut['row_count'] == n and not full['truncated'],
          '%s report: truncation flagged with true row count (%d)' % (name, n))
    check(approx(cut['total'], full['total'], 1e-6), '%s report: total over the whole period even when rows are capped' % name)
    for k in keys:
        a = {x['name']: x['total'] for x in full[k]}
        b = {x['name']: x['total'] for x in cut[k]}
        check(a.keys() == b.keys() and all(approx(a[x], b[x], 1e-6) for x in a), '%s report: %s grouped over the whole period' % (name, k))
    return full, cut


admin = client()
st = call(admin, 'GET', '/api/status')
check(st['setup_needed'] is True, 'setup needed on fresh DB')
t0 = time.time()
SETUP = call(admin, 'POST', '/api/setup', {'company_name': 'شركة أركان للمقاولات الإنشائية والتعهدات التعدينية', 'project_name': 'مشروع الاختبار',
                                   'full_name': 'Eng. Hamzeh N. Tarawneh', 'username': 'hamzeh', 'password': 'dev1234567', 'demo': True})
print('demo load seconds: %.2f' % (time.time() - t0))
me = call(admin, 'GET', '/api/me')
RK = SETUP['recovery_key']
check(len(RK) == 23, 'recovery key returned once at setup (%s)' % RK)
check(me['user']['role'] == 'developer', 'developer logged in after setup')
check(me['settings']['project_name'] == 'مشروع الاختبار', 'project name saved')
call(admin, 'POST', '/api/setup', {'full_name': 'x', 'username': 'y', 'password': 'zzzz'}, expect=400)

dash = call(admin, 'GET', '/api/dashboard')
k = dash['kpis']
print('KPIs:', json.dumps(k, ensure_ascii=False))
check(k['items_count'] >= 30 and k['stock_value'] > 0, 'dashboard kpis populated')
check(len(dash['monthly']) == 12 and sum(m['total'] for m in dash['monthly']) > 0, 'monthly series has data')
check(len(dash['top_machines']) > 0, 'top machines present')
check(k['low_stock'] > 0 and k['open_prs'] > 1, 'demo ends with some low-stock items and open PRs')

# ----- integrity: items.qty equals sum of ledger; avg cost not negative
with db.read() as conn:
    bad = db.all_rows(conn, 'SELECT i.part_no, i.qty, (SELECT COALESCE(SUM(qty_in-qty_out),0) FROM stock_ledger WHERE item_id=i.id) AS led '
                            'FROM items i')
    mism = [b for b in bad if abs(b['qty'] - b['led']) > 1e-6]
    check(not mism, 'items.qty matches ledger for all items (%d items)' % len(bad))
    neg = db.scalar(conn, 'SELECT COUNT(*) FROM items WHERE qty < -1e-9 OR avg_cost < 0')
    check(neg == 0, 'no negative stock / cost')
    nv = db.scalar(conn, 'SELECT COUNT(*) FROM vouchers'); nl = db.scalar(conn, 'SELECT COUNT(*) FROM voucher_lines')
    print('demo vouchers=%d lines=%d PRs=%d invoices=%d' % (nv, nl,
          db.scalar(conn, 'SELECT COUNT(*) FROM purchase_requests'), db.scalar(conn, 'SELECT COUNT(*) FROM invoices')))
    print('PR statuses:', db.all_rows(conn, 'SELECT status, COUNT(*) n FROM purchase_requests GROUP BY status'))
    print('INV statuses:', db.all_rows(conn, 'SELECT status, COUNT(*) n FROM invoices GROUP BY status'))
    # voucher totals equal sum of lines
    vt = db.all_rows(conn, 'SELECT v.id, v.total, (SELECT COALESCE(SUM(total),0) FROM voucher_lines WHERE voucher_id=v.id) s FROM vouchers v')
    check(all(abs(x['total'] - x['s']) < 1e-4 for x in vt), 'voucher totals equal line sums')
    from app import core as _core
    conn.execute("DELETE FROM settings WHERE key='costing_method'")
    check(_core.fifo_migrate(conn) == 0 and db.scalar(conn, "SELECT value FROM settings WHERE key='costing_method'") == 'fifo', 'FIFO migration is consistent with live posting (no changes)')
    bad = db.scalar(conn, 'SELECT COUNT(*) FROM items i WHERE ABS(i.qty - COALESCE((SELECT balance FROM stock_ledger WHERE item_id=i.id ORDER BY id DESC LIMIT 1), 0)) > 1e-6')
    check(bad == 0, 'ledger balance equals item qty after FIFO')

# ----- costing math on a fresh item
mach = call(admin, 'GET', '/api/machines?q=777D-01')[0]
emp = call(admin, 'GET', '/api/employees')[0]
sup = call(admin, 'GET', '/api/suppliers')[0]
r = call(admin, 'POST', '/api/items', {'part_no': 'test-001', 'name': 'صنف اختبار', 'category': 'فلاتر', 'unit': 'حبة',
                                       'min_qty': 5, 'opening_qty': 10, 'opening_cost': 10})
iid = r['id']
it = call(admin, 'GET', '/api/items/%d' % iid)['item']
check(it['part_no'] == 'TEST-001' and approx(it['qty'], 10) and approx(it['avg_cost'], 10), 'opening balance 10 @ 10')
call(admin, 'POST', '/api/items', {'part_no': 'TEST-001', 'name': 'dup'}, expect=400)
rin = call(admin, 'POST', '/api/vouchers', {'type': 'IN', 'supplier_id': sup['id'], 'invoice_no': 'T-INV-1',
                                            'lines': [{'item_id': iid, 'qty': 10, 'unit_cost': 20}]})
it = call(admin, 'GET', '/api/items/%d' % iid)['item']
check(approx(it['qty'], 20) and approx(it['avg_cost'], 15), 'stock unit value after receipt = 15 (10@10 + 10@20)')
rout = call(admin, 'POST', '/api/vouchers', {'type': 'OUT', 'machine_id': mach['id'], 'employee_id': emp['id'], 'reason': 'اختبار',
                                             'hour_meter': 99999, 'lines': [{'item_id': iid, 'qty': 4}]})
check(approx(rout['total'], 40), 'FIFO issue cost = 4 x 10 (oldest lot) = 40')
vd = call(admin, 'GET', '/api/vouchers/%d' % rout['id'])
check(vd['receiver_name'] == emp['name'] and vd['created_by_name'] == 'Eng. Hamzeh N. Tarawneh' and vd['time'], 'voucher keeps receiver, issuer, time')
call(admin, 'POST', '/api/vouchers', {'type': 'OUT', 'machine_id': mach['id'], 'receiver_name': 'x', 'lines': [{'item_id': iid, 'qty': 1000}]}, expect=400)
call(admin, 'POST', '/api/vouchers', {'type': 'OUT', 'machine_id': mach['id'], 'lines': [{'item_id': iid, 'qty': 1}]}, expect=400)
call(admin, 'POST', '/api/vouchers', {'type': 'OUT', 'receiver_name': 'x', 'lines': [{'item_id': iid, 'qty': 1}]}, expect=400)
call(admin, 'POST', '/api/vouchers', {'type': 'OUT', 'machine_id': mach['id'], 'receiver_name': 'x', 'date': '2999-01-01',
                                      'lines': [{'item_id': iid, 'qty': 1}]}, expect=400)
rret = call(admin, 'POST', '/api/vouchers', {'type': 'RET', 'machine_id': mach['id'], 'employee_id': emp['id'], 'lines': [{'item_id': iid, 'qty': 1}]})
check(approx(rret['total'], 10), 'return valued at last issue cost (10)')
call(admin, 'POST', '/api/vouchers', {'type': 'RET', 'machine_id': mach['id'], 'lines': [{'item_id': iid, 'qty': 5}]}, expect=400)
mc = call(admin, 'GET', '/api/reports/machine-cost?machine_id=%d&from=%s' % (mach['id'], time.strftime('%Y-%m-%d')))
lines_t = [l for l in mc['lines'] if l['part_no'] == 'TEST-001']
check(len(lines_t) == 2 and approx(sum(l['total'] for l in lines_t), 30), 'machine cost report: net 40-10=30 for test item')
check(all(l['issued_by'] and l['time'] for l in lines_t), 'machine cost lines carry issuer and time')
print('machine summary today:', json.dumps(mc['summary'], ensure_ascii=False))
m_after = call(admin, 'GET', '/api/machines/%d' % mach['id'])['machine']
check(m_after['hour_meter'] == 99999, 'hour meter updated from issue voucher')
# cancelling the issue while its return exists must be refused
call(admin, 'POST', '/api/vouchers/%d/cancel' % rout['id'], {'reason': 'اختبار الإلغاء'}, expect=400)
call(admin, 'POST', '/api/vouchers/%d/cancel' % rret['id'], {'reason': 'اختبار'})
it = call(admin, 'GET', '/api/items/%d' % iid)['item']
check(approx(it['qty'], 16) and approx(it['avg_cost'], 16.25), 'after cancelling return: qty 16 (6@10 + 10@20)')
lots_t = call(admin, 'GET', '/api/items/%d' % iid)['lots']
check([(l['left_qty'], l['unit_cost']) for l in lots_t] == [(6, 10), (10, 20)] and lots_t[1]['invoice_no'] == 'T-INV-1', 'item card lots by invoice with unit price')
rmix = call(admin, 'POST', '/api/vouchers', {'type': 'OUT', 'machine_id': mach['id'], 'receiver_name': 'x', 'lines': [{'item_id': iid, 'qty': 8}]})
check(approx(rmix['total'], 6 * 10 + 2 * 20), 'FIFO issue across two lots = 6x10 + 2x20')
dm = call(admin, 'GET', '/api/vouchers/%d' % rmix['id'])['lines'][0]['draws']
check([(d['qty'], d['unit_cost']) for d in dm] == [(6, 10), (2, 20)] and dm[1]['invoice_no'] == 'T-INV-1', 'voucher line shows draws per invoice')
call(admin, 'POST', '/api/vouchers/%d/cancel' % rmix['id'], {'reason': 'اختبار'})
check([(l['left_qty'], l['unit_cost']) for l in call(admin, 'GET', '/api/items/%d' % iid)['lots']] == [(6, 10), (10, 20)], 'cancel restores quantities to their original lots')
call(admin, 'POST', '/api/vouchers/%d/cancel' % rout['id'], {'reason': 'اختبار الإلغاء'})
it = call(admin, 'GET', '/api/items/%d' % iid)['item']
check(approx(it['qty'], 20) and approx(it['avg_cost'], 15), 'after cancelling issue: qty 20 avg 15')
call(admin, 'POST', '/api/vouchers/%d/cancel' % rout['id'], {'reason': 'مرة ثانية'}, expect=400)
# cancel receipt -> revalue: (20*15 - 10*20)/10 = 10  (back to the opening balance)
call(admin, 'POST', '/api/vouchers/%d/cancel' % rin['id'], {'reason': 'اختبار'})
it = call(admin, 'GET', '/api/items/%d' % iid)['item']
check(approx(it['qty'], 10) and approx(it['avg_cost'], 10), 'after cancelling receipt: back to 10 @ 10')
inv = [i for i in call(admin, 'GET', '/api/invoices?q=T-INV-1')][0]
check(approx(inv['total'], 0), 'auto invoice amount drops to 0 when its receipt is cancelled')

# ----- purchase request flow + receipt link + invoice + payment
pr = call(admin, 'POST', '/api/prs', {'priority': 'urgent', 'machine_id': mach['id'],
                                      'lines': [{'item_id': iid, 'qty': 6, 'est_price': 9}, {'description': 'صنف جديد غير معرف', 'qty': 1}]})
call(admin, 'POST', '/api/vouchers', {'type': 'IN', 'pr_id': pr['id'], 'supplier_id': sup['id'], 'lines': [{'item_id': iid, 'qty': 1, 'unit_cost': 9}]}, expect=400)
call(admin, 'POST', '/api/prs/%d/status' % pr['id'], {'status': 'approved'})
call(admin, 'POST', '/api/prs/%d/status' % pr['id'], {'status': 'ordered'})
call(admin, 'PUT', '/api/prs/%d' % pr['id'], {'lines': [{'item_id': iid, 'qty': 1}]}, expect=400)
call(admin, 'POST', '/api/vouchers', {'type': 'IN', 'pr_id': pr['id'], 'supplier_id': sup['id'], 'invoice_no': 'T-INV-2',
                                      'lines': [{'item_id': iid, 'qty': 4, 'unit_cost': 9}]})
prd = call(admin, 'GET', '/api/prs/%d' % pr['id'])
check(prd['status'] == 'partial' and approx(prd['lines'][0]['received_qty'], 4), 'PR becomes partial after partial receipt')
check(len(prd['receipts']) == 1 and len(prd['invoices']) == 1, 'PR shows linked receipt and invoice')
call(admin, 'POST', '/api/prs/%d/status' % pr['id'], {'status': 'received', 'note': 'إغلاق يدوي'})
inv2 = call(admin, 'GET', '/api/invoices?q=T-INV-2')[0]
check(approx(inv2['total'], 36) and inv2['status'] == 'unpaid', 'auto invoice 36 unpaid')
call(admin, 'POST', '/api/invoices/%d/payments' % inv2['id'], {'amount': 40}, expect=400)
call(admin, 'POST', '/api/invoices/%d/payments' % inv2['id'], {'amount': 16, 'method': 'شيك'})
check(call(admin, 'GET', '/api/invoices/%d' % inv2['id'])['status'] == 'partial', 'invoice partial after payment')
call(admin, 'POST', '/api/invoices/%d/payments' % inv2['id'], {'amount': 20})
invd = call(admin, 'GET', '/api/invoices/%d' % inv2['id'])
check(invd['status'] == 'paid' and approx(invd['received_value'], 36), 'invoice paid; received value matches')
mi = call(admin, 'POST', '/api/invoices', {'supplier_id': sup['id'], 'invoice_no': 'MAN-1', 'amount': 100, 'tax_rate': 16})
mid_ = call(admin, 'GET', '/api/invoices/%d' % mi['id'])
check(approx(mid_['total'], 116) and mid_['due_date'], 'manual invoice with 16% tax = 116 and due date')

# ----- work orders: removed in 1.0.2 (the work completion is the work order)
call(admin, 'GET', '/api/workorders', expect=404)
call(admin, 'POST', '/api/workorders', {'machine_id': mach['id'], 'description': 'x'}, expect=404)
call(admin, 'POST', '/api/vouchers', {'type': 'OUT', 'machine_id': mach['id'], 'employee_id': emp['id'], 'wo_id': 999999,
                                      'lines': [{'item_id': iid, 'qty': 2}]})
check(not any(k in call(admin, 'GET', '/api/search?q=WO') for k in ('workorders',)), 'no work orders in search')

# ----- stocktake
cat = [c for c in call(admin, 'GET', '/api/categories') if c['name'] == 'فلاتر'][0]
st = call(admin, 'POST', '/api/stocktakes', {'category_id': cat['id']})
call(admin, 'POST', '/api/stocktakes', {'category_id': cat['id']}, expect=400)
std = call(admin, 'GET', '/api/stocktakes/%d' % st['id'])
tl = [l for l in std['lines'] if l['part_no'] == 'TEST-001'][0]
call(admin, 'PUT', '/api/stocktakes/%d/counts' % st['id'], {'counts': [{'line_id': tl['id'], 'counted_qty': tl['system_qty'] - 1, 'note': 'ناقص'}]})
before = call(admin, 'GET', '/api/items/%d' % iid)['item']['qty']
ap = call(admin, 'POST', '/api/stocktakes/%d/approve' % st['id'])
after = call(admin, 'GET', '/api/items/%d' % iid)['item']['qty']
check(ap['adjusted'] == 1 and approx(after, before - 1), 'stocktake approval posts adjustment (-1)')
call(admin, 'POST', '/api/vouchers/%d/cancel' % ap['voucher_id'], {'reason': 'x'}, expect=400)

# ----- tires / used parts / repairs / sections / equivalents
tyr = call(admin, 'GET', '/api/items/lookup?code=TYR-2700R49')['item']
call(admin, 'POST', '/api/vouchers', {'type': 'IN', 'supplier_id': sup['id'], 'lines': [{'item_id': tyr['id'], 'qty': 2, 'unit_cost': 9700}]})
reg = call(admin, 'POST', '/api/units', {'kind': 'tire', 'origin': 'new', 'item_id': tyr['id'], 'size': '27.00R49', 'brand': 'Michelin XDR2',
                                         'mfg_year': '2025', 'serials': ['TST-1', 'TST-2']})
check(len(reg['created']) == 2, 'register 2 new tires with S/N')
call(admin, 'POST', '/api/units', {'kind': 'tire', 'origin': 'new', 'item_id': tyr['id'], 'serials': ['TST-1']}, expect=400)
truck = call(admin, 'GET', '/api/machines?q=777D-02')[0]
call(admin, 'POST', '/api/units/%d/mount' % reg['created'][0]['id'], {'machine_id': truck['id'], 'position': 'احتياط', 'hour_meter': 40000})
ud = call(admin, 'GET', '/api/units/%d' % reg['created'][0]['id'])
check(ud['status'] == 'mounted' and any(e['type'] == 'mount' and e['voucher_no'] for e in ud['events']), 'mounting new tire creates issue voucher')
call(admin, 'POST', '/api/units/%d/dismount' % ud['id'], {'hour_meter': 39000, 'reason': 'x'}, expect=400)
dm = call(admin, 'POST', '/api/units/%d/dismount' % ud['id'], {'hour_meter': 40420, 'reason': 'قطع / جرح', 'condition': 'repair'})
check(abs(dm['hours'] - 420) < 1e-6, 'tire hours on dismount = 420')
rp = call(admin, 'POST', '/api/units/%d/repair' % ud['id'], {'supplier_id': sup['id'], 'reason': 'فلكنة', 'job_no': 'J-1'})
call(admin, 'POST', '/api/repairs/%d/receive' % rp['id'], {'result': 'returned', 'cost': 300, 'invoice_no': 'R-INV-1', 'job_no': 'J-1'})
check(any(i['invoice_no'] == 'R-INV-1' for i in call(admin, 'GET', '/api/invoices?status=open')), 'repair invoice created for follow-up')
call(admin, 'POST', '/api/units/%d/mount' % ud['id'], {'machine_id': mach['id'], 'position': 'احتياط', 'hour_meter': 99999})
mcx = call(admin, 'GET', '/api/reports/machine-cost?machine_id=%d' % mach['id'])
check(any(abs(c['cost'] - 300) < 1e-6 and c['serial_no'] == 'TST-1' for c in mcx['unit_charges']) and mcx['summary']['repaired_units'] >= 300, 'repair cost charged to the machine where the repaired tire was mounted')
rr = call(admin, 'GET', '/api/repairs')
row = [r for r in rr['rows'] if r['ref_no'] == rp['ref_no']][0]
check(row['install_hm'] == 99999 and row['life_state'] == 'running' and row['job_no'] == 'J-1' and row['invoice_no'] == 'R-INV-1',
      'repair quality row: install hour meter, job no, invoice no')
ov = call(admin, 'POST', '/api/vouchers', {'type': 'OUT', 'machine_id': mach['id'], 'employee_id': emp['id'], 'hour_meter': 99999,
                                           'lines': [{'item_id': iid, 'qty': 1, 'old_part': True, 'old_serial': 'OLD-77', 'old_condition': 'repair'}]})
up = call(admin, 'GET', '/api/units?kind=part&q=OLD-77')
check(len(up) == 1 and up[0]['condition'] == 'repair' and up[0]['source_machine'] == mach['code'], 'old part registered as used part from issue voucher')
sec = call(admin, 'GET', '/api/sections/filters')
g = [x for x in sec['groups'] if x['ref'] == '1R-0750'][0]
check(len(g['members']) == 3, 'filters section groups equivalents (Cat/Fleetguard/Donaldson)')
idet = call(admin, 'GET', '/api/items/%d' % call(admin, 'GET', '/api/items/lookup?code=1R-0750')['item']['id'])
check(len(idet['equivalents']) == 2 and idet['group_qty'] >= idet['item']['qty'], 'item detail shows equivalents and group total')
for k in ('oils', 'tires', 'parts', 'consumables'):
    call(admin, 'GET', '/api/sections/' + k)
call(admin, 'GET', '/api/tires/life')
veh = call(admin, 'GET', '/api/machines?fleet=support')
check(len(veh) == 5 and all(v['plate_no'] for v in veh), 'support vehicles with plates')
byplate = call(admin, 'GET', '/api/machines?q=22-15873')
check(len(byplate) == 1 and byplate[0]['code'] == 'PU-01', 'find machine by plate number')
store_early = client()
call(store_early, 'POST', '/api/login', {'username': 'store', 'password': 'store123'})
# ----- external issues (subcontractor / other project): real destination recorded, not charged to Arkan machines
mc_before = call(admin, 'GET', '/api/reports/machine-cost?machine_id=%d' % mach['id'])['summary']['grand_total']
ex = call(admin, 'POST', '/api/vouchers', {'type': 'EXT', 'party_kind': 'subcontractor', 'party_name': 'مقاول اختبار', 'ext_machine': 'LD-9 / 12-3456',
                                           'receiver_name': 'سائق المقاول', 'recoverable': 1, 'lines': [{'item_id': iid, 'qty': 1}]})
check(ex['no'].startswith('EXT-'), 'external issue voucher created')
call(admin, 'POST', '/api/vouchers', {'type': 'EXT', 'party_kind': 'subcontractor', 'receiver_name': 'x', 'lines': [{'item_id': iid, 'qty': 1}]}, expect=400)
call(admin, 'POST', '/api/vouchers', {'type': 'EXT', 'party_kind': 'x', 'party_name': 'y', 'receiver_name': 'x', 'lines': [{'item_id': iid, 'qty': 1}]}, expect=400)
mc_after = call(admin, 'GET', '/api/reports/machine-cost?machine_id=%d' % mach['id'])['summary']['grand_total']
check(abs(mc_before - mc_after) < 1e-9, 'external issue is not charged to any Arkan machine')
er = call(admin, 'GET', '/api/reports/external')
check(er['by_party'][0]['name'] == 'مقاول اختبار' and er['by_party'][0]['vouchers'] >= 1 and 'مقاول اختبار' in er['parties'], 'external statement grouped by party')
check(all(r['party_name'] == 'مقاول اختبار' for r in call(admin, 'GET', '/api/reports/external?party=' + urllib.parse.quote('مقاول اختبار'))['rows']), 'external statement filtered by party')
_f, _c = capped_report_check('external', ('by_party',))
check([x['vouchers'] for x in sorted(_f['by_party'], key=lambda x: x['name'])] == [x['vouchers'] for x in sorted(_c['by_party'], key=lambda x: x['name'])],
      'external report: voucher count per party when capped')
call(store_early, 'GET', '/api/vouchers/%d' % ex['id'], expect=403)
check(all(v['type'] != 'EXT' for v in call(store_early, 'GET', '/api/vouchers?limit=500')['rows']), 'external vouchers hidden from users without permission')
call(store_early, 'GET', '/api/reports/external', expect=403)
call(store_early, 'POST', '/api/vouchers', {'type': 'EXT', 'party_kind': 'project', 'party_name': 'p', 'receiver_name': 'r', 'lines': [{'item_id': iid, 'qty': 1}]}, expect=403)
call(admin, 'POST', '/api/vouchers/%d/cancel' % ex['id'], {'reason': 'اختبار'})
# ----- reports
for name, q in [('machine-cost', 'machine_id=%d' % mach['id']), ('machines-cost', ''), ('stock', ''), ('low-stock', ''),
                ('issues', ''), ('consumption', ''), ('receipts', ''), ('invoices', ''), ('slow-moving', 'days=90'),
                ('purchase-requests', ''), ('site-cost', ''), ('cost-center', ''), ('audit', ''), ('daily', '')]:
    res = call(admin, 'GET', '/api/reports/%s?%s' % (name, q))
    n = len(res.get('rows') or res.get('lines') or [])
    check(isinstance(res, dict), 'report %-18s rows=%d' % (name, n))
mcs = call(admin, 'GET', '/api/reports/machines-cost')
print('machines ranking:', [(r['code'], round(r['total'], 1), r['hours'], r['cost_per_hour'] and round(r['cost_per_hour'], 2)) for r in mcs['rows'][:5]])
ls = call(admin, 'GET', '/api/reports/low-stock')
print('low stock count:', ls['count'])
sm = call(admin, 'GET', '/api/reports/slow-moving?days=90')
check(any(r['part_no'] == 'OLD-GAUGE' for r in sm['rows']), 'slow moving report catches idle item')

# ----- export xlsx and validate with openpyxl
x = call(admin, 'POST', '/api/export', {'title': 'تقرير اختبار', 'subtitle': 'الفترة: الكل',
                                        'columns': [{'label': 'رقم', 'type': 'text'}, {'label': 'القيمة', 'type': 'money'}],
                                        'rows': [['A-1', 12.5], ['ب-2', '1,234.5']], 'footer': ['الإجمالي', 1247.0]}, raw=True)
import openpyxl  # noqa
wb = openpyxl.load_workbook(io.BytesIO(x))
ws = wb.active
vals = [[c.value for c in row] for row in ws.iter_rows()]
check(any(r[:2] == ['ب-2', 1234.5] for r in vals) and ws.sheet_view.rightToLeft, 'xlsx export opens in openpyxl, RTL, numbers parsed')

# ----- template round trip + import
tpl = call(admin, 'GET', '/api/template/items', raw=True)
res = call(admin, 'POST', '/api/import/items', {'filename': 't.xlsx', 'data': base64.b64encode(tpl).decode()})
check(res['updated'] == 1 and res['created'] == 1, 'import template: updates 1R-0750, creates equivalent FF5052 (%s)' % res)
csv_data = 'رقم القطعة,اسم الصنف,الفئة,الوحدة,الكمية,التكلفة,حد الطلب\nNEW-77,فلتر جديد,فلاتر,حبة,5,12.5,2\n,,\nNEW-78,صنف بلا رصيد,قطع محرك,حبة,,,\n'
res = call(admin, 'POST', '/api/import/items', {'filename': 'a.csv', 'data': base64.b64encode(csv_data.encode('utf-8-sig')).decode()})
check(res['created'] == 2 and res['opening_lines'] == 1 and approx(res['opening_value'], 62.5), 'CSV import creates items + opening balance (%s)' % res)
cp = 'رقم القطعة;اسم الصنف\nCP-1;صنف بترميز ويندوز\n'.encode('cp1256')
res = call(admin, 'POST', '/api/import/items', {'filename': 'b.csv', 'data': base64.b64encode(cp).decode()})
check(res['created'] == 1, 'cp1256 / semicolon CSV import')
mt = call(admin, 'GET', '/api/template/machines', raw=True)
res = call(admin, 'POST', '/api/import/machines', {'filename': 'm.xlsx', 'data': base64.b64encode(mt).decode()})
check(res['updated'] == 2, 'machines template import updates 2 (%s)' % res)

# ----- attachments
att = call(admin, 'POST', '/api/attachments', {'entity': 'invoice', 'entity_id': inv2['id'], 'filename': 'فاتورة.pdf',
                                               'data': base64.b64encode(b'%PDF-1.4 test').decode()})
f = call(admin, 'GET', '/api/attachments/%d/file' % att['id'], raw=True)
check(f == b'%PDF-1.4 test', 'attachment upload/download')
call(admin, 'POST', '/api/attachments', {'entity': 'invoice', 'entity_id': inv2['id'], 'filename': 'x.exe', 'data': 'AAAA'}, expect=400)
call(admin, 'DELETE', '/api/attachments/%d' % att['id'])

# ----- global search & lookup
s = call(admin, 'GET', '/api/search?q=1r0750')
check(any(i['part_no'] == '1R-0750' for i in s['items']), 'search ignores dash: 1r0750 finds 1R-0750')
s = call(admin, 'GET', '/api/search?q=' + urllib.request.quote('فلتر زيت'))
check(len(s['items']) >= 1, 'arabic search')
s = call(admin, 'GET', '/api/items?q=' + urllib.request.quote('فلتر هوا'))
check(s['count'] >= 2, 'arabic partial search (فلتر هوا)')
lk = call(admin, 'GET', '/api/items/lookup?code=1r-0750')
check(lk['item'] and lk['item']['part_no'] == '1R-0750', 'barcode lookup exact')
lk_id = lk['item']['id']

# ----- users & permissions
call(admin, 'POST', '/api/users', {'username': 'viewer', 'full_name': 'مشاهد', 'role': 'viewer', 'password': 'viewer1234'})
cu = call(admin, 'POST', '/api/users', {'username': 'issuer', 'full_name': 'صارف فقط', 'role': 'viewer', 'password': 'issuer1234',
                                         'perms': ['issue_create', 'items_view', 'machines_view']})
ul = {u['username']: u for u in call(admin, 'GET', '/api/users')}
check(ul['issuer']['role'] == 'custom' and ul['issuer']['perms'] == ['issue_create', 'items_view', 'machines_view'], 'custom permissions stored')
check(ul['viewer']['role'] == 'viewer' and 'issue_create' not in ul['viewer']['perms'], 'template permissions applied')
issuer = client()
call(issuer, 'POST', '/api/login', {'username': 'issuer', 'password': 'issuer1234'})
call(issuer, 'GET', '/api/dashboard', expect=403)
itl = call(issuer, 'GET', '/api/items?q=1R-0750')
check('avg_cost' not in itl['rows'][0] and 'total_value' not in itl, 'costs hidden from user without costs_view')
emp_list_admin = call(admin, 'GET', '/api/employees')
vi = call(issuer, 'POST', '/api/vouchers', {'type': 'OUT', 'machine_id': mach['id'], 'receiver_name': 'فني', 'lines': [{'item_id': lk_id, 'qty': 1}]})
check('total' not in vi and vi['no'].startswith('OUT-'), 'issuer can issue; response hides cost')
call(issuer, 'POST', '/api/vouchers', {'type': 'OUT', 'machine_id': mach['id'], 'receiver_name': 'فني', 'date': '2020-01-01',
                                       'lines': [{'item_id': lk_id, 'qty': 1}]}, expect=400)
call(issuer, 'GET', '/api/vouchers/%d' % vi['id'])
call(issuer, 'GET', '/api/vouchers/%d' % rin['id'], expect=403)
call(issuer, 'POST', '/api/vouchers', {'type': 'IN', 'lines': [{'item_id': lk_id, 'qty': 1, 'unit_cost': 1}]}, expect=403)
call(issuer, 'GET', '/api/vouchers', expect=403)
call(admin, 'PUT', '/api/users/%d' % cu['id'], {'full_name': 'صارف فقط', 'role': 'admin', 'active': 1})
check({u['username']: u for u in call(admin, 'GET', '/api/users')}['issuer']['role'] == 'admin', 'user promoted to admin')
admin_id = me['user']['id']
call(admin, 'PUT', '/api/users/%d' % admin_id, {'full_name': 'Eng. Hamzeh N. Tarawneh', 'role': 'viewer', 'active': 1})
check(call(admin, 'GET', '/api/me')['user']['role'] == 'developer', 'developer role cannot be changed')
sa = client()
call(sa, 'POST', '/api/login', {'username': 'sysadmin', 'password': 'sysadmin123'})
call(sa, 'PUT', '/api/users/%d' % admin_id, {'full_name': 'x', 'password': 'hacked1'}, expect=403)
call(sa, 'POST', '/api/users', {'username': 'dev2', 'full_name': 'x', 'role': 'developer', 'password': 'abcdef'}, expect=400)
call(sa, 'PUT', '/api/settings', {'company_name': 'شركة أخرى'}, expect=403)
call(sa, 'PUT', '/api/settings', {'tax_rate': 16})
call(sa, 'POST', '/api/reset', {'confirm': 'مسح'}, expect=403)
call(admin, 'PUT', '/api/settings', {'admins_manage_users': 0})
call(sa, 'POST', '/api/users', {'username': 'z1', 'full_name': 'z', 'role': 'viewer', 'password': 'zzzz'}, expect=403)
call(admin, 'PUT', '/api/settings', {'admins_manage_users': 1})
fp = call(admin, 'GET', '/api/dev/fingerprint')
check(fp['sealed'] and fp['current'] == fp['sealed'] and not fp['changed'], 'code fingerprint sealed at setup and unchanged')
call(sa, 'GET', '/api/dev/fingerprint', expect=403)
viewer = client()
call(viewer, 'POST', '/api/login', {'username': 'viewer', 'password': 'bad'}, expect=400)
call(viewer, 'POST', '/api/login', {'username': 'viewer', 'password': 'viewer1234'})
call(viewer, 'GET', '/api/dashboard')
call(viewer, 'POST', '/api/vouchers', {'type': 'OUT'}, expect=403)
call(viewer, 'GET', '/api/settings', expect=403)
store = client()
call(store, 'POST', '/api/login', {'username': 'store', 'password': 'store123'})
call(store, 'POST', '/api/vouchers/%d/cancel' % rin['id'], {'reason': 'x'}, expect=403)
call(store, 'POST', '/api/vouchers', {'type': 'ADJ', 'lines': [{'item_id': iid, 'qty': 1}]}, expect=403)
mgr = client()
call(mgr, 'POST', '/api/login', {'username': 'manager', 'password': 'manager123'})
prx = call(store, 'POST', '/api/prs', {'lines': [{'item_id': iid, 'qty': 1}]})
call(store, 'POST', '/api/prs/%d/status' % prx['id'], {'status': 'approved'}, expect=403)
call(mgr, 'POST', '/api/prs/%d/status' % prx['id'], {'status': 'approved'})
call(mgr, 'GET', '/api/reports/audit')
call(store, 'GET', '/api/reports/audit', expect=403)
anon = client()
call(anon, 'GET', '/api/dashboard', expect=401)
call(admin, 'GET', '/api/settings')
call(admin, 'PUT', '/api/settings', {'ai_provider': 'anthropic', 'ai_api_key': 'sk-test-123456789', 'ai_model': ''})
s = call(admin, 'GET', '/api/settings')
check(s['ai_api_key'] == '' and s['ai_api_key_set'] and s['ai_api_key_hint'].endswith('6789'), 'api key masked')
call(admin, 'PUT', '/api/settings', {'ai_api_key': ''})
check(call(admin, 'GET', '/api/settings')['ai_api_key_set'], 'empty key field keeps the saved key')
call(store, 'PUT', '/api/settings', {'ai_api_key': '', 'ai_api_key_clear': 1}, expect=403)
call(admin, 'PUT', '/api/settings', {'ai_api_key': '', 'ai_api_key_clear': 1})
s = call(admin, 'GET', '/api/settings')
check(not s['ai_api_key_set'] and s['ai_api_key_hint'] == '', 'saved api key deleted')
call(admin, 'PUT', '/api/settings', {'ai_provider': 'gemini'})
check(call(admin, 'GET', '/api/settings')['ai_provider'] == 'gemini', 'Gemini provider accepted')
call(admin, 'PUT', '/api/settings', {'ai_provider': 'unknown'}, expect=400)
call(admin, 'PUT', '/api/settings', {'ai_provider': 'anthropic'})

# ----- static
html = call(anon, 'GET', '/', raw=True)
check(b'<html' in html.lower() if html else False, 'index served')
call(anon, 'GET', '/../app/core.py', expect=404)

# ----- agent with mock provider (anthropic format)
user = {'id': 1, 'role': 'admin', 'full_name': 'مدير النظام'}
script = []


def fake_anthropic(url, body, headers):
    step = len(script)
    script.append(body)
    if step == 0:
        return {'content': [{'type': 'text', 'text': 'سأبحث'}, {'type': 'tool_use', 'id': 't1', 'name': 'search_items', 'input': {'query': '1R-0750'}}]}
    if step == 1:
        assert body['messages'][-1]['content'][0]['type'] == 'tool_result'
        return {'content': [{'type': 'tool_use', 'id': 't2', 'name': 'prepare_issue',
                             'input': {'machine_code': '777d-01', 'receiver_name': 'إبراهيم', 'reason': 'صيانة',
                                       'lines': [{'part_no': '1r0750', 'qty': 2}]}},
                            {'type': 'tool_use', 'id': 't3', 'name': 'machine_cost_report', 'input': {'machine_code': '777D-01'}}]}
    return {'content': [{'type': 'text', 'text': 'تم تجهيز سند الصرف وهو جاهز للتأكيد.'}]}


with db.read() as conn:
    settings = {'ai_provider': 'anthropic', 'ai_api_key': 'x', 'company_name': 'أركان', 'currency': 'د.أ'}
a = agent.Agent(user, settings, caller=fake_anthropic)
res = a.chat([{'role': 'assistant', 'content': 'مرحبا'}, {'role': 'user', 'content': 'اصرف فلترين ديزل للآلية 777D-01 المستلم إبراهيم'}])
check(res['reply'].startswith('تم تجهيز') and len(res['actions']) == 1 and res['actions'][0]['body']['type'] == 'OUT',
      'agent loop (anthropic mock) returns one confirmable issue action')
check(res['actions'][0]['body']['employee_id'] is not None, 'agent matched receiver to employee')
check(len(script) == 3 and 'tools' in script[0] and script[0]['messages'][0]['role'] == 'user', 'agent message order valid')
# confirm via API as the client would
act = res['actions'][0]
v = call(admin, 'POST', act['endpoint'], act['body'])
check(v.get('no', '').startswith('OUT-'), 'confirmed agent action posts real voucher %s' % v.get('no'))

calls = []


def fake_openai(url, body, headers):
    calls.append({'last_role': body['messages'][-1]['role'], 'n_tools': len(body['tools'])})
    if len(calls) == 1:
        return {'choices': [{'message': {'role': 'assistant', 'content': '', 'tool_calls': [
            {'id': 'c1', 'type': 'function', 'function': {'name': 'low_stock_items', 'arguments': '{}'}},
            {'id': 'c2', 'type': 'function', 'function': {'name': 'prepare_purchase_request', 'arguments':
                json.dumps({'lines': [{'part_no': '1R-0716', 'qty': 10}, {'description': 'صنف غير موجود', 'qty': 1}]})}}]}}]}
    return {'choices': [{'message': {'role': 'assistant', 'content': '<think>...</think>جاهز للتأكيد'}}]}


a2 = agent.Agent(user, {'ai_provider': 'openai', 'ai_model': 'qwen3:8b', 'ai_base_url': 'http://localhost:1234/v1'}, caller=fake_openai)
res2 = a2.chat([{'role': 'user', 'content': 'شو الناقص؟ اعمل طلب شراء'}])
check(res2['reply'] == 'جاهز للتأكيد' and res2['actions'][0]['kind'] == 'pr' and calls[1]['last_role'] == 'tool',
      'agent loop (openai/ollama mock) + think-strip + PR action')
v = call(admin, 'POST', res2['actions'][0]['endpoint'], res2['actions'][0]['body'])
import re as _re
check(bool(_re.match(r'^PR\d{6}$', v.get('no', ''))), 'confirmed PR action %s (PRYYMMNN)' % v.get('no'))
vw_user = {'id': 9, 'role': 'viewer', 'full_name': 'v', 'perms': json.dumps(['items_view', 'reports'])}
vw = agent.Agent(vw_user, settings).run_tool('prepare_issue', {'machine_code': '777D-01', 'receiver_name': 'x', 'lines': []})
check('error' in vw, 'user without issue permission cannot prepare issue')
names = [t['name'] for t in agent.tools_for(vw_user)]
check('prepare_issue' not in names and 'search_items' in names, 'agent only offers permitted tools (%d)' % len(names))
nc = agent.Agent(vw_user, settings).run_tool('search_items', {'query': '1R-0750'})
check('avg_cost' not in json.dumps(nc), 'agent strips costs for user without costs_view')
call(admin, 'POST', '/api/ai/chat', {'messages': [{'role': 'user', 'content': 'hi'}]}, expect=400)  # network off / fake key -> AppError

# ----- 1.1.0: invoice trace (FIFO), supplier kinds, signers, scanner, AI status, dashboard reminders, cost center, full search
from app import core as _core  # noqa
r = call(admin, 'POST', '/api/items', {'part_no': 'FIFO-1', 'name': 'صنف تتبع', 'category': 'فلاتر', 'unit': 'حبة', 'opening_qty': 3, 'opening_cost': 5})
fid = r['id']
call(admin, 'POST', '/api/vouchers', {'type': 'IN', 'supplier_id': sup['id'], 'invoice_no': 'FIFO-INV', 'lines': [{'item_id': fid, 'qty': 4, 'unit_cost': 6}]})
outs = []
for q_ in (2, 3, 1):
    o = call(admin, 'POST', '/api/vouchers', {'type': 'OUT', 'machine_id': mach['id'], 'employee_id': emp['id'], 'reason': 'تتبع', 'lines': [{'item_id': fid, 'qty': q_}]})
    outs.append(call(admin, 'GET', '/api/vouchers/%d' % o['id'])['no'])
finv = call(admin, 'GET', '/api/invoices?q=FIFO-INV')[0]
fd = call(admin, 'GET', '/api/invoices/%d' % finv['id'])
iss = {x['no']: x['qty'] for x in fd['issues']}
check(len(fd['issues']) == 2 and outs[0] not in iss and approx(iss.get(outs[1]), 2) and approx(iss.get(outs[2]), 1), 'invoice trace: FIFO issue vouchers (%s)' % iss)
lot = fd['lots'][0]
check(approx(lot['received'], 4) and approx(lot['issued'], 3) and approx(lot['remaining'], 1), 'invoice materials: received 4, issued 3, remaining 1')
copies = os.path.join(TMP, 'inv-copies')
call(admin, 'PUT', '/api/settings', {'scanner_copy_dir': copies, 'scanner_copy': 1})
png = base64.b64encode(b'\x89PNG\r\n\x1a\n' + b'0' * 200).decode()
ra = call(admin, 'POST', '/api/attachments', {'entity': 'invoice', 'entity_id': finv['id'], 'filename': 'فاتورة FIFO-INV.png', 'data': png})
check(ra.get('copy') and os.path.isfile(ra['copy']) and ra['copy'].startswith(copies), 'invoice file copied into organized folder (%s)' % ra.get('copy'))
_iv = call(admin, 'GET', '/api/invoices/%d' % finv['id'])
_rel = os.path.relpath(ra['copy'], copies).split(os.sep)
check(len(_rel) == 3 and _rel[0] == _iv['date'][:4] and _rel[1].startswith(_iv['date'][5:7] + ' ') and _rel[2].startswith(_iv['supplier']) and _iv['invoice_no'] in _rel[2],
      'invoice archive: <year>/<month>/<supplier> - <invoice no> (%s)' % '/'.join(_rel))
arch = os.path.join(TMP, 'warehouse-archive')
call(admin, 'PUT', '/api/settings', {'archive_dir': arch})
check(not any('أرشيف المستودع' in w for w in call(admin, 'GET', '/api/me').get('system_warnings', [])), 'archive: no warning once the folder is set')
_vid = call(admin, 'GET', '/api/vouchers?type=OUT&limit=1')
_vid = (_vid.get('rows') if isinstance(_vid, dict) else _vid)[0]['id']
pa = call(admin, 'POST', '/api/vouchers/%d/archive' % _vid, {'html': '<p>سند</p>'})['path']
pb = call(admin, 'POST', '/api/attachments', {'entity': 'invoice', 'entity_id': finv['id'], 'filename': 'scan.png', 'data': png})['copy']
check(pa.startswith(os.path.join(arch, 'السندات')) and pa.endswith('.html') and os.path.isfile(pa), 'archive: printed voucher saved under السندات/<year>/<month> (%s)' % pa)
check(pb.startswith(os.path.join(arch, 'الفواتير')) and os.path.isfile(pb), 'archive: invoice image saved under الفواتير (%s)' % pb)
_m = call(admin, 'GET', '/api/machines?limit=1')[0]
_pr = call(admin, 'POST', '/api/prs', {'machine_id': _m['id'], 'title': 'Sensor', 'lines': [{'part_no': 'SEN-1', 'description': 'speed sensor', 'qty': 1}]})
pp = call(admin, 'POST', '/api/prs/%d/archive' % _pr['id'], {'html': '<p>pr</p>'})['path']
check(os.path.basename(pp) == '%s - %s - Sensor.html' % (_pr['no'], _m['code']) and os.sep + 'طلبات الشراء' + os.sep in pp, 'archive: PR saved as <no> - <machine> - <title> (%s)' % os.path.basename(pp))
_wc = call(admin, 'POST', '/api/wc', {'materials': 'pump', 'title': 'Hydraulic pump', 'machine_id': _m['id']})
pw = call(admin, 'POST', '/api/wc/%d/archive' % _wc['id'], {'html': '<p>wc</p>'})['path']
check(os.path.basename(pw) == '%s - %s - Hydraulic pump.html' % (_wc['no'], _m['code']), 'archive: WC saved as <no> - <machine> - <title> (%s)' % os.path.basename(pw))
pe = call(admin, 'POST', '/api/reports/external/archive', {'html': '<p>ext</p>', 'from': '2026-11-01', 'to': '2026-11-30', 'party': 'مقاول اختبار'})['path']
check(os.path.basename(pe) == 'كشف مقاول اختبار - 2026-11-01 إلى 2026-11-30.html' and os.sep + 'كشوف الصرف لجهات خارجية' + os.sep + '2026' + os.sep in pe, 'archive: external statement saved (%s)' % os.path.basename(pe))
sd = call(admin, 'GET', '/api/scanner/devices')
check(sd['available'] is False and sd['devices'] == [], 'scanner reported unavailable off Windows')
call(admin, 'POST', '/api/invoices/%d/scan' % finv['id'], {}, expect=400)
call(admin, 'PUT', '/api/settings', {'scanner_dpi': '999'}, expect=400)
sr = call(admin, 'POST', '/api/suppliers', {'name': 'ورشة اختبار المحركات', 'kind': 'repair'})
rep_ids = [x['id'] for x in call(admin, 'GET', '/api/suppliers?kind=repair')]
sup_ids = [x['id'] for x in call(admin, 'GET', '/api/suppliers?kind=supplier')]
check(sr['id'] in rep_ids and sr['id'] not in sup_ids, 'supplier kind: repair shops listed separately')
sx = call(admin, 'POST', '/api/suppliers', {'name': 'مورد نوع غير معروف', 'kind': 'zzz'})
check(any(x['id'] == sx['id'] and x['kind'] == 'supplier' for x in call(admin, 'GET', '/api/suppliers')), 'unknown supplier kind falls back to supplier')
me = call(admin, 'GET', '/api/me')
sg = me['settings']['voucher_signers']
check([x['t'] for x in sg] == ['أمين المستودع', 'رئيس قسم الصيانة', 'مدير الصيانة', 'مدير المشروع'] and sg[0]['n'] == '{user}' and sg[1]['n'] == '' and sg[2]['n'] == 'م. حمزة الطراونة', 'default voucher signers')
call(admin, 'PUT', '/api/settings', {'voucher_signers': []}, expect=400)
rs_ = call(admin, 'PUT', '/api/settings', {'voucher_signers': sg + [{'t': 'المستلم', 'n': ''}]})
check(len(rs_['voucher_signers']) == 5, 'voucher signers editable from settings')
call(admin, 'PUT', '/api/settings', {'voucher_signers': sg})
check('Eng. Hamzeh N. Tarawneh' in me['settings']['print_mask'] and 'م. حمزة الطراونة' not in me['settings']['print_mask'], 'developer credit masked on prints, signature name is not')
st_ = call(admin, 'GET', '/api/ai/status')
check('online' in st_ and 'local_up' in st_, 'assistant connection status endpoint')
dsh = call(admin, 'GET', '/api/dashboard')
check('repairs_open' in dsh['kpis'] and isinstance(dsh.get('in_repair'), list) and all('section' in x for x in dsh['low_stock']), 'dashboard reminders data')
ia = call(admin, 'GET', '/api/items?limit=5000&all=1')
check(len(ia['rows']) == ia['count'], 'inventory loads every item in one request')
fs = call(admin, 'GET', '/api/search?q=FIFO&full=1')
check(any(x['id'] == fid and x.get('section') == 'filters' for x in fs['items']), 'full search returns section for the item')
cc = call(admin, 'GET', '/api/reports/cost-center?by=machine&by2=month')
check(cc['rows'] and approx(sum(r_['total'] for r_ in cc['rows']), cc['total']) and all(approx(sum(r_['cells'].values()), r_['total']) for r_ in cc['rows']), 'cost center pivot sums')
check(set(_core.ROLES) >= {'maint_manager', 'mech_engineer', 'store_manager', 'manager', 'storekeeper', 'admin'}, 'user types include maintenance manager, mechanical engineer, warehouse manager')

# ----- backup, excel snapshot, extra folder, restore
EXTRA = os.path.join(tempfile.mkdtemp(prefix='wms_extra_'), 'نسخ المستودع')
call(admin, 'PUT', '/api/settings', {'backup_dir_extra': EXTRA, 'backup_interval_hours': 4})
call(admin, 'PUT', '/api/settings', {'backup_dir_extra': os.path.join(TMP, 'sub')}, expect=400)
b = call(admin, 'POST', '/api/backups')
bl = call(admin, 'GET', '/api/backups')
check(b['name'].endswith('.zip') and b['excel'] and b['extra'] and any(x['name'] == b['name'] for x in bl['backups']),
      'manual backup zip + excel + extra copy (%s)' % b)
check(os.path.exists(os.path.join(EXTRA, b['name'])) and os.path.exists(os.path.join(EXTRA, 'excel', b['excel'])), 'files exist in extra folder')
zf = call(admin, 'GET', '/api/backups/file/' + b['name'], raw=True)
import zipfile  # noqa
zz = zipfile.ZipFile(io.BytesIO(zf))
check('warehouse.db' in zz.namelist(), 'backup zip contains warehouse.db')
xf = call(admin, 'GET', '/api/backups/excel/' + urllib.request.quote(b['excel']), raw=True)
wbx = openpyxl.load_workbook(io.BytesIO(xf))
check(len(wbx.sheetnames) >= 10 and wbx[wbx.sheetnames[1]].max_row > 100, 'excel snapshot sheets: %s' % wbx.sheetnames)
# ---- 1.0.1: الترقيم، العهد، إنجازات العمل، سجل الصرف اليومي، القطع المصلّحة، سجل الآلية
nb = call(admin, 'GET', '/api/numbering')['items']
check({x['kind'] for x in nb} >= {'IN', 'OUT', 'CUS', 'PR', 'WC'}, 'numbering lists vouchers, PR and WC')
call(store, 'GET', '/api/numbering', expect=403)
call(admin, 'PUT', '/api/numbering', {'items': [{'kind': 'CUS', 'pattern': 'CUS{YY}', 'reset': 'year'}]}, expect=400)
call(admin, 'PUT', '/api/numbering', {'items': [{'kind': 'CUS', 'pattern': 'AH-{YY}{MM}-{N3}', 'reset': 'month', 'next': 7}]})
emp = call(admin, 'GET', '/api/employees')[0]
cit = [x for x in call(admin, 'GET', '/api/items?limit=300')['rows'] if x['qty'] >= 4][0]
cus = call(admin, 'POST', '/api/vouchers', {'type': 'CUS', 'employee_id': emp['id'], 'lines': [{'item_id': cit['id'], 'qty': 3}]})
check(re.match(r'^AH-\d{4}-007$', cus['no']) is not None, 'custom numbering applied to custody voucher: %s' % cus['no'])
check(approx(call(admin, 'GET', '/api/items/%d' % cit['id'])['item']['qty'], cit['qty'] - 3), 'custody handover reduces stock')
cv = call(admin, 'GET', '/api/vouchers/%d' % cus['id'])
check(cv['outstanding'] == 3 and cv['type_label'] == 'تسليم عهدة', 'custody voucher shows outstanding')
check(any(r['id'] == cus['id'] for r in call(admin, 'GET', '/api/custody?status=open')), 'custody listed as open')
lid = cv['lines'][0]['id']
call(admin, 'POST', '/api/vouchers', {'type': 'CUR', 'custody_id': cus['id'], 'lines': [{'item_id': cit['id'], 'qty': 4, 'src_line_id': lid}]}, expect=400)
cur = call(admin, 'POST', '/api/vouchers', {'type': 'CUR', 'custody_id': cus['id'], 'lines': [
    {'item_id': cit['id'], 'qty': 2, 'src_line_id': lid, 'cond': 'good'}, {'item_id': cit['id'], 'qty': 1, 'src_line_id': lid, 'cond': 'lost'}]})
check(approx(call(admin, 'GET', '/api/items/%d' % cit['id'])['item']['qty'], cit['qty'] - 1), 'intact return goes back to stock, lost does not')
check(call(admin, 'GET', '/api/vouchers/%d' % cus['id'])['outstanding'] == 0, 'custody closed after return')
check(call(admin, 'GET', '/api/employees/%d/custody' % emp['id'])['clear'], 'employee clearance after full return')
call(admin, 'POST', '/api/vouchers/%d/cancel' % cus['id'], {'reason': 'x'}, expect=400)
call(admin, 'POST', '/api/vouchers/%d/cancel' % cur['id'], {'reason': 'test'})
check(call(admin, 'GET', '/api/vouchers/%d' % cus['id'])['outstanding'] == 3, 'cancelling the return reopens the custody')
check(not call(admin, 'GET', '/api/employees/%d/custody' % emp['id'])['clear'], 'employee no longer clear')
reps = call(admin, 'GET', '/api/wc/repairs')
if reps:
    pre = call(admin, 'GET', '/api/wc/prefill?repair=%d' % reps[0]['id'])
    pre['after_text'] = 'تم الإصلاح والفحص'
    wc = call(admin, 'POST', '/api/wc', pre)
    check(re.match(r'^WC\d{6}$', wc['no']) is not None, 'work completion numbered WCYYMMNN: %s' % wc['no'])
    call(admin, 'POST', '/api/wc', pre, expect=400)
    wd = call(admin, 'GET', '/api/wc/%d' % wc['id'])
    check(wd['materials'] and wd['request_no'] == pre['request_no'], 'work completion prefilled from the repair')
    att = call(admin, 'POST', '/api/attachments', {'entity': 'wc', 'entity_id': wc['id'], 'filename': 'قبل — 1.jpg', 'data': base64.b64encode(b'\xff\xd8\xff' + b'0' * 50).decode()})
    check(len(call(admin, 'GET', '/api/wc/%d' % wc['id'])['attachments']) == 1, 'photo attached to work completion')
    check(any(r['wc_id'] == wc['id'] for r in call(admin, 'GET', '/api/repairs?status=returned')['rows']), 'repairs archive links the work completion')
    call(admin, 'POST', '/api/wc/%d/cancel' % wc['id'], {'reason': 'خطأ'})
check(call(admin, 'POST', '/api/wc', {'materials': 'مضخة هيدروليك', 'after_text': 'سليمة'})['no'].startswith('WC'), 'blank work completion')
call(admin, 'POST', '/api/wc', {'materials': ''}, expect=400)
months = call(admin, 'GET', '/api/daily-log')['months']
check(months and months[0]['ym'] == time.strftime('%Y-%m'), 'daily log archive by month')
days = call(admin, 'GET', '/api/daily-log?ym=' + months[0]['ym'])['days']
dl = call(admin, 'GET', '/api/daily-log?date=' + days[0]['date'])
check(dl['rows'] and all(r['issued_by'] for r in dl['rows']) and any(r['to'] for r in dl['rows']), 'daily log shows issued to / by / received')
check(len(call(admin, 'GET', '/api/daily-log/rows?ym=' + months[0]['ym'])) >= len(dl['rows']), 'daily log month export rows')
call(admin, 'GET', '/api/repaired')
m0 = call(admin, 'GET', '/api/machines?limit=1')[0]
ml = call(admin, 'GET', '/api/machines/%d/log' % m0['id'])
check(ml['code'] == m0['code'] and (not ml['rows'] or approx(ml['rows'][-1]['running'], ml['total'])), 'machine issue log with running total')
call(admin, 'PUT', '/api/numbering', {'items': [{'kind': 'CUS', 'pattern': 'CUS-{YYYY}-{N5}', 'reset': 'year'}]})
# ---- الصيانة الوقائية
due = call(admin, 'GET', '/api/pm/due')
check(due and {'overdue', 'due', 'soon', 'ok'} >= {d['state'] for d in due}, 'PM due board for demo machines (%d)' % len(due))
d0 = due[0]
kit = call(admin, 'GET', '/api/pm/kit/%d?level=%d' % (d0['machine_id'], d0['next_level']))
check(kit and all(k['qty'] > 0 for k in kit), 'PM kit for the next service')
k1000 = call(admin, 'GET', '/api/pm/kit/%d?level=1000' % d0['machine_id'])
check(len(k1000) >= len(call(admin, 'GET', '/api/pm/kit/%d?level=250' % d0['machine_id'])), '1000-hour kit includes 250 and 500 items')
mtar = [m for m in call(admin, 'GET', '/api/machines?limit=500') if m['id'] != d0['machine_id']][0]
fi = [x for x in call(admin, 'GET', '/api/items?limit=300')['rows'] if x['part_no'] == '1R-0750'][0]
call(admin, 'PUT', '/api/pm/plans/%d' % mtar['id'], {'plans': [{'interval': 250, 'items': [{'item_id': fi['id'], 'qty': 0}]}]}, expect=400)
pl = call(admin, 'PUT', '/api/pm/plans/%d' % mtar['id'], {'plans': [{'interval': 250, 'items': [{'item_id': fi['id'], 'qty': 2}]}, {'interval': 500, 'items': []}]})
check([p['interval'] for p in pl['plans']] == [250, 500] and pl['plans'][0]['items'][0]['qty'] == 2, 'PM plan saved for a machine')
call(store, 'PUT', '/api/pm/plans/%d' % mtar['id'], {'plans': []}, expect=403)
cp = call(admin, 'POST', '/api/pm/plans/%d/copy' % d0['machine_id'], {'targets': [mtar['id']]})
check(cp['copied'] == 1 and len(call(admin, 'GET', '/api/pm/plans/%d' % mtar['id'])['plans']) == len(d0['intervals']), 'PM plan copied to another machine')
mr = call(admin, 'POST', '/api/pm/meters', {'readings': [{'machine_id': d0['machine_id'], 'reading': 1}, {'machine_id': d0['machine_id'], 'reading': d0['hour_meter'] + 5}]})
check(mr['saved'] == 1 and len(mr['errors']) == 1, 'meter readings: lower reading rejected, higher saved')
fc = call(admin, 'GET', '/api/pm/forecast?days=30')
check(fc['services'] and fc['items'] and all('short' in i for i in fc['items']), 'PM materials forecast vs stock')
svc = call(admin, 'POST', '/api/pm/services', {'machine_id': d0['machine_id'], 'level': d0['next_level'], 'hour_meter': d0['hour_meter'] + 5, 'receiver_name': 'فني الصيانة',
                                             'lines': [{'item_id': k['item_id'], 'qty': k['qty']} for k in kit], 'override_reserved': 1})
check(svc['voucher_no'] and re.match(r'^PM\d{7}$', svc['no']), 'PM service issues a voucher: %s / %s' % (svc['no'], svc['voucher_no']))
after = [x for x in call(admin, 'GET', '/api/pm/due') if x['machine_id'] == d0['machine_id']][0]
check(after['due_at'] > d0['hour_meter'], 'next service moves forward after execution')
call(admin, 'POST', '/api/pm/services/%d/cancel' % svc['id'], {'reason': 'x'}, expect=400)
rec = call(admin, 'POST', '/api/pm/services', {'machine_id': mtar['id'], 'level': 250, 'hour_meter': 1000, 'record_only': 1})
check(rec['voucher_id'] is None, 'record an earlier service without issuing')
call(admin, 'POST', '/api/pm/services', {'machine_id': mtar['id'], 'level': 750, 'hour_meter': 1000, 'record_only': 1}, expect=400)
s1 = call(admin, 'POST', '/api/pm/samples', {'machine_id': mtar['id'], 'compartment': 'engine', 'date': '2026-01-10', 'lab_no': 'T-1', 'values': {'fe': 10, 'si': 4}})
s2 = call(admin, 'POST', '/api/pm/samples', {'machine_id': mtar['id'], 'compartment': 'engine', 'date': '2026-03-10', 'lab_no': 'T-2', 'status': 'monitor', 'values': {'fe': 30, 'si': 5}})
sd = call(admin, 'GET', '/api/pm/samples/%d' % s2['id'])
check([x['key'] for x in sd['rising']] == ['fe'], 'S.O.S comparison flags iron rise only')
call(admin, 'POST', '/api/attachments', {'entity': 'sos', 'entity_id': s2['id'], 'filename': 'SOS-T-2.pdf', 'data': base64.b64encode(b'%PDF-1.4 test').decode()})
check(len(call(admin, 'GET', '/api/pm/samples/%d' % s2['id'])['attachments']) == 1, 'S.O.S report attached')
call(admin, 'POST', '/api/pm/samples', {'machine_id': mtar['id'], 'compartment': 'xx'}, expect=400)
ps = call(admin, 'POST', '/api/pm/samples', {'machine_id': mtar['id'], 'compartment': 'engine', 'date': '2026-04-01', 'lab_no': 'T-3', 'status': 'pending'})
pend = call(admin, 'GET', '/api/pm/samples-pending')
check(any(r['id'] == ps['id'] and r['waiting_days'] > 14 and r['late'] for r in pend), 'pending S.O.S sample listed as late')
check(call(admin, 'GET', '/api/pm/samples/%d' % s2['id'])['rising'] and not call(admin, 'GET', '/api/pm/samples/%d' % ps['id'])['rising'], 'pending sample excluded from comparison')
call(admin, 'PUT', '/api/pm/samples/%d' % ps['id'], {'machine_id': mtar['id'], 'compartment': 'engine', 'date': '2026-04-01', 'lab_no': 'T-3', 'status': 'normal', 'result_date': '2026-03-01', 'values': {'fe': 31}}, expect=400)
call(admin, 'PUT', '/api/pm/samples/%d' % ps['id'], {'machine_id': mtar['id'], 'compartment': 'engine', 'date': '2026-04-01', 'lab_no': 'T-3', 'status': 'normal', 'values': {'fe': 31}})
r3 = call(admin, 'GET', '/api/pm/samples/%d' % ps['id'])
check(r3['result_date'] and r3['status'] == 'normal' and not any(x['id'] == ps['id'] for x in call(admin, 'GET', '/api/pm/samples-pending')), 'entering the result closes the pending sample')
dd = call(admin, 'GET', '/api/dashboard')
check('pm_due' in dd and 'pm_pending' in dd, 'dashboard carries PM reminders')
# ---- المكونات الرئيسية: استيراد شيت بتعليقات، مصفوفة، أحداث، إدارة الأجزاء
import openpyxl
from openpyxl.comments import Comment
wbk = openpyxl.Workbook(); ws = wbk.active; ws.title = 'Dump Trucks'
for r in (['Dump trucks'], ['Model', '777D', '777D'], ['ID No.', 'AGC09001', 'AGC09002'], ['S/N.', 'DT90', 'DT91'], ['S/E.', '2GR00001', '2GR00002'],
          ['Manufacturing Year', 2003, 2004], ['SUM:', 50000, '1200*'], ['Engine', 48000, None], ['Transmission', None, 900]):
    ws.append(r)
ws['B8'].comment = Comment('mahir\nتم فك المحرك وارسالة الى الحايك بتاريخ 3/5/2023 على عداد 45000\n-----\n20-8-2023\nتركيب محرك افرهول 7YG00239 عداد 46000\n-----\n1-2-2025\nتوقف المحرك بحاجة افرهول عداد 48000', 'x')
bio = io.BytesIO(); wbk.save(bio); xb = base64.b64encode(bio.getvalue()).decode()
pv = call(admin, 'POST', '/api/comp/import/preview', {'filename': 'mc.xlsx', 'data': xb})
check(pv['machines'] == 2 and pv['sheets'][0]['star'] == ['DT91'], 'component import preview (2 machines, replaced meter flagged)')
call(store, 'POST', '/api/comp/import', {'filename': 'mc.xlsx', 'data': xb}, expect=403)
ri = call(admin, 'POST', '/api/comp/import', {'filename': 'mc.xlsx', 'data': xb})
check(ri['machines_new'] == 2 and ri['events'] >= 4, 'component import creates machines and events: %s' % ri)
mx = call(admin, 'GET', '/api/comp/matrix?class=dump_truck')
dt90 = [m for m in mx['machines'] if m['code'] == 'DT90'][0]
cell = mx['cells']['%d|Engine' % dt90['id']]
check(cell['hm'] == 48000 and cell['events'] >= 3, 'matrix shows last change and event count')
cc = call(admin, 'GET', '/api/comp/components/%d' % cell['id'])
kinds = [e['kind'] for e in reversed(cc['events'])]
check(kinds[:3] == ['removal', 'overhaul', 'failure'] and cc['serial_no'] == '7YG00239', 'comment split into dated events with vendor and serial: %s' % kinds)
check([e for e in cc['events'] if e['kind'] == 'removal'][0]['vendor'] == 'الحايك', 'repair place parsed from comment')
call(admin, 'POST', '/api/comp/components/%d/events' % cell['id'], {'kind': 'repair', 'date': '2026-11-01', 'machine_hm': 50000, 'description': 'تبديل بخاخات', 'vendor': 'الجرارات', 'cost': 450})
cc2 = call(admin, 'GET', '/api/comp/components/%d' % cell['id'])
check(cc2['events'][0]['description'] == 'تبديل بخاخات' and cc2['events'][0]['hours_since_prev'] == 2000, 'manual repair added with hours since previous change')
ri2 = call(admin, 'POST', '/api/comp/import', {'filename': 'mc.xlsx', 'data': xb})
check(ri2['machines_updated'] == 2 and any(e['source'] == 'manual' for e in call(admin, 'GET', '/api/comp/components/%d' % cell['id'])['events']), 're-import keeps manual events')
call(admin, 'POST', '/api/comp/parts', {'class': 'dump_truck', 'name': 'Alternator'})
check('Alternator' in call(admin, 'GET', '/api/comp/matrix?class=dump_truck')['part_names'], 'part added to the class')
call(admin, 'POST', '/api/comp/parts/remove', {'class': 'dump_truck', 'name': 'Engine', 'machine_id': dt90['id']})
check('%d|Engine' % dt90['id'] not in call(admin, 'GET', '/api/comp/matrix?class=dump_truck')['cells'] and call(admin, 'GET', '/api/comp/components/%d' % cell['id'])['events'], 'part removed from one machine keeps its history')
check(call(admin, 'GET', '/api/comp/analysis?class=dump_truck'), 'component analysis')
rp = call(admin, 'GET', '/api/pm/report?from=2026-01-01')
check(rp['machines'] and rp['items'] and rp['summary']['services'] >= 1 and any(m['oil_per_100h'] for m in rp['machines']), 'maintenance and consumption report')
# أدوات القطع الأرضية (GET)
ga = call(admin, 'GET', '/api/get/active')
check(ga and {'teeth', 'bit', 'dozer_edge', 'grader_edge', 'end_bit'} <= {r['kind'] for r in ga} and all(r['running'] is not None for r in ga), 'GET active sets for all kinds with running hours')
an = call(admin, 'GET', '/api/get/analysis?kind=bit')
check(len(an['brand']) == 2 and all(x['avg_meters'] and x['cost_per_meter'] for x in an['brand']), 'GET bit analysis compares brands by meters and cost per meter')
hist = call(admin, 'GET', '/api/get/history?kind=teeth')
check(any(not r['full_set'] for r in hist) and any(r['partial_qty'] for r in hist if r['full_set']), 'partial teeth replacement attached to the active set')
mg = [m for m in call(admin, 'GET', '/api/machines?q=16M-01') if m['code'] == '16M-01'][0]
cur = [r for r in ga if r['code'] == '16M-01' and r['kind'] == 'grader_edge'][0]
call(admin, 'POST', '/api/get/install', {'machine_id': mg['id'], 'kind': 'grader_edge', 'hour_meter': cur['install_hm'] - 5, 'full_set': 1}, expect=400)
call(admin, 'POST', '/api/get/%d/flip' % cur['id'], {'hour_meter': cur['install_hm'] + 50})
ni = call(admin, 'POST', '/api/get/install', {'machine_id': mg['id'], 'kind': 'grader_edge', 'hour_meter': cur['install_hm'] + 120, 'full_set': 1, 'part_no': '4T-4703', 'brand': 'Caterpillar', 'cost': 200})
old = [r for r in call(admin, 'GET', '/api/get/history?kind=grader_edge') if r['id'] == cur['id']][0]
check(old['status'] == 'removed' and approx(old['life_hours'], 120) and old['flips'] == 1, 'new full set closes the previous one with its life and flips')
call(admin, 'POST', '/api/get/%d/cancel' % ni['id'], {})
check([r for r in call(admin, 'GET', '/api/get/active?kind=grader_edge') if r['code'] == '16M-01'][0]['id'] == cur['id'], 'cancelling an install reopens the previous set')
call(admin, 'POST', '/api/get/%d/remove' % cur['id'], {'hour_meter': cur['install_hm'] - 1}, expect=400)
gi = [x for x in call(admin, 'GET', '/api/items?q=9W-1529&limit=5')['rows'] if x['part_no'] == '9W-1529'][0]
md = [m for m in call(admin, 'GET', '/api/machines?q=D9R-02') if m['code'] == 'D9R-02'][0]
bolt = [x for x in call(admin, 'GET', '/api/items?q=8T-4136&limit=5')['rows'] if x['part_no'] == '8T-4136'][0]
gv = call(admin, 'POST', '/api/vouchers', {'type': 'OUT', 'machine_id': md['id'], 'receiver_name': 'فادي', 'hour_meter': md['hour_meter'] + 10,
                                         'lines': [{'item_id': gi['id'], 'qty': 1}, {'item_id': bolt['id'], 'qty': 4}]})
fv = call(admin, 'GET', '/api/get/from-voucher/%d' % gv['id'])
check(len(fv['rows']) == 1 and fv['rows'][0]['kind'] == 'dozer_edge' and fv['rows'][0].get('hardware_cost'), 'voucher suggests the dozer edge install with bolts added to its cost')
call(admin, 'POST', '/api/get/from-voucher/%d' % gv['id'], {'rows': fv['rows']})
check(call(admin, 'GET', '/api/get/from-voucher/%d' % gv['id']).get('done'), 'voucher install recorded once')
# مستخدم بلا صلاحية التكاليف (مشرف الصيانة) يرى المصفوفة ولوحة الصيانة والتقارير كاملة
mt = client(); call(mt, 'POST', '/api/login', {'username': 'maint', 'password': 'maint123'})
check('part_names' in call(mt, 'GET', '/api/comp/matrix?class=dump_truck') and all('left_hours' in r for r in call(mt, 'GET', '/api/pm/due')) and 'summary' in call(mt, 'GET', '/api/tires/needs') and 'summary' in call(mt, 'GET', '/api/get/analysis'), 'non-cost user keeps matrix parts, PM hours left and report summaries')
check('pm_cost' not in call(mt, 'GET', '/api/pm/report?from=2026-01-01')['machines'][0], 'PM cost hidden from non-cost user')
# متابعة الإطارات: الخريطة، الأعماق، الاحتياج، الاستيراد
tm = call(admin, 'GET', '/api/tires/map')
check({c['key'] for c in tm['classes'] if c['count']} >= {'dump_truck', 'wheel_loader', 'grader'} and all(len(m['layout']) == {'dump_truck': 6, 'wheel_loader': 4, 'grader': 6}[m['class']] for m in tm['machines']), 'tire map layouts per machine class')
ld = [m for m in call(admin, 'GET', '/api/tires/map?class=wheel_loader')['machines'] if m['code'] == '992G-01'][0]
t0 = [p['tire'] for p in ld['layout'] if p['tire']][0]
check(t0['depth'] is not None and t0['wear_rate'] and t0['pct'] is not None, 'tire has depth, wear rate and remaining tread')
call(admin, 'POST', '/api/tires/depths', {'machine_id': ld['id'], 'hour_meter': ld['hour_meter'] + 50, 'readings': [{'unit_id': t0['id'], 'depth': 400}]}, expect=400)
call(admin, 'POST', '/api/tires/depths', {'machine_id': ld['id'], 'hour_meter': ld['hour_meter'] + 50, 'readings': [{'unit_id': t0['id'], 'depth': max(0, t0['depth'] - 0.8)}]})
ud = call(admin, 'GET', '/api/tires/depths/%d' % t0['id'])
check(approx(ud['depth'], max(0, t0['depth'] - 0.8)) and len(ud['rows']) >= 2, 'depth reading saved on the tire')
gr = [m for m in call(admin, 'GET', '/api/machines?q=16M-01') if m['code'] == '16M-01'][0]
free = [u for u in call(admin, 'GET', '/api/units?kind=tire&limit=2000') if u['status'] == 'in_stock' and u['condition'] in ('good', 'new')]
if free:
    call(admin, 'POST', '/api/units/%d/mount' % free[0]['id'], {'machine_id': gr['id'], 'position': 'خلفي يسار داخلي', 'hour_meter': gr['hour_meter'] + 5}, expect=400)
nd = call(admin, 'GET', '/api/tires/needs')
r27 = [r for r in nd['rows'] if r['size_key'] == '2700R49'][0]
check(r27['required'] == r27['due'] + r27['near'] + r27['soon'] and r27['to_buy'] == max(0, r27['required'] - r27['stock']), 'tire needs by size against warehouse stock')
call(admin, 'POST', '/api/tires/specs', {'rows': [{'size': '27.00R49', 'new_depth': 70, 'min_depth': 80}]}, expect=400)
call(admin, 'POST', '/api/tires/specs', {'rows': [{'size': '27.00R49', 'new_depth': 75, 'min_depth': 14}]})
check([r for r in call(admin, 'GET', '/api/tires/needs')['rows'] if r['size_key'] == '2700R49'][0]['min_depth'] == 14, 'tire spec saved per size')
import openpyxl as _ox
_wb = _ox.Workbook(); _ws = _wb.active; _ws.title = 'DT'
_ws.append([None]); _ws.append(['D.T', 'FRONT TIERS']); _ws.append([None, 'FRONT (RH)', None, None, None, None, 'FRONT (LH)'])
_ws.append([None, 'SN', 'TYPE ', 'W.HOURS', 'DEPTH(mm) ', 'SIZE', 'SN', 'TYPE ', 'W.HOURS', 'DEPTH(mm) ', 'SIZE'])
_ws.append(['777X - 91', 'TST000001', 'G.Y', 41000, 55, '2700R49', '***', 'LUAN', '-', 30, '2700R49'])
_ws.append(['777X - 92', 'TST000001', 'Bridgestone', '-', 20, '2700R49', 'TST000003', 'MICHELIN', 9999999, 12, '2400R35'])
_ws.append([None, 'احتياج الاليات '])
_b = io.BytesIO(); _wb.save(_b); xb = base64.b64encode(_b.getvalue()).decode()
pv = call(admin, 'POST', '/api/tires/import/preview', {'data': xb})
iss = {i['issue'] for i in pv['issues']}
check(pv['machines'] == 2 and pv['tires'] == 4 and {'بلا رقم تسلسلي', 'رقم تسلسلي مكرر', 'عداد غير منطقي'} <= iss and any(i['issue'].startswith('مقاس مختلف') for i in pv['issues']), 'tire sheet preview flags data issues')
ic = call(admin, 'POST', '/api/tires/import', {'data': xb, 'date': '2026-01-15'})
check(ic['machines_created'] == 2 and ic['tires_created'] == 4 and ic['readings'] == 4, 'tire sheet import creates machines, mounted tires and depth readings')
m91 = [m for m in call(admin, 'GET', '/api/tires/map?class=dump_truck')['machines'] if m['code'] == '777X-91'][0]
fr = [p for p in m91['layout'] if p['position'] == 'أمامي يمين'][0]['tire']
check(fr['serial_no'] == 'TST000001' and fr['brand'] == 'Goodyear' and fr['mount_hour_meter'] == 41000 and fr['depth'] == 55, 'imported tire keeps serial, brand, mount meter and depth')
ic2 = call(admin, 'POST', '/api/tires/import', {'data': xb, 'date': '2026-01-15'})
check(ic2['tires_created'] == 0 and ic2['readings'] == 0 and ic2['tires_updated'] == 4, 'tire sheet re-import does not duplicate')
check(len(call(admin, 'GET', '/api/pm/samples?machine_id=%d&compartment=engine' % mtar['id'])) == 3, 'samples filtered by machine and compartment')

# ---------------------------------------------------------------- تنبيهات الهاتف (ntfy) عبر خادم وهمي
from http.server import BaseHTTPRequestHandler as _BH  # noqa
NTFY = []
class _Ntfy(_BH):
    def do_POST(self):
        NTFY.append((self.path, json.loads(self.rfile.read(int(self.headers['Content-Length'])).decode('utf-8')), self.headers.get('Authorization')))
        self.send_response(200); self.send_header('Content-Length', '2'); self.end_headers(); self.wfile.write(b'{}')
    def log_message(self, *a):
        pass
nsrv = ThreadingHTTPServer(('127.0.0.1', 8799), _Ntfy)
threading.Thread(target=nsrv.serve_forever, daemon=True).start()
nm = call(admin, 'GET', '/api/notify/me')
check(not nm['subscribed'] and {'pm', 'stock', 'system', 'daily'} <= {k['key'] for k in nm['available']}, 'notify: admin sees all alert kinds')
call(admin, 'POST', '/api/notify/me/test', {}, expect=400)
call(admin, 'POST', '/api/notify/settings', {'ntfy_enabled': 1, 'ntfy_server': 'ftp://x'}, expect=400)
ns = call(admin, 'POST', '/api/notify/settings', {'ntfy_enabled': 1, 'ntfy_server': 'http://127.0.0.1:8799/', 'ntfy_token': 'tk_secret',
                                                   'ntfy_public_url': 'http://wms.local:8080', 'ntfy_interval_min': 10, 'ntfy_daily_hour': 0,
                                                   'ntfy_pm_ahead': 1000, 'ntfy_meter_days': 1, 'ntfy_sos_days': 1})
check(ns['token_set'] and 'ntfy_token' not in ns and ns['ntfy_server'] == 'http://127.0.0.1:8799', 'notify: settings saved, token hidden')
call(store, 'GET', '/api/notify/settings', expect=403)
call(admin, 'POST', '/api/notify/me', {'kinds': ['stock'], 'quiet_from': '25:00'}, expect=400)
nm = call(admin, 'POST', '/api/notify/me', {'kinds': ['stock', 'pm', 'meters', 'sos', 'daily', 'bogus'], 'quiet_from': '', 'quiet_to': '', 'lang': 'ar'})
check(nm['subscribed'] and nm['topic'].startswith('arkan-') and len(nm['topic']) > 20 and 'bogus' not in nm['kinds'], 'notify: subscription with secret topic')
nlow = call(admin, 'POST', '/api/items', {'part_no': 'NTFY-LOW', 'name': 'صنف تحت الحد', 'min_qty': 5})
call(admin, 'POST', '/api/notify/me/test', {})
check(NTFY and NTFY[-1][1]['topic'] == nm['topic'] and NTFY[-1][2] == 'Bearer tk_secret', 'notify: test message delivered with token')
NTFY.clear()
r1 = call(admin, 'POST', '/api/notify/run', {})
msgs = {m[1]['title'].split(' (')[0]: m[1] for m in NTFY}
st = [m for t, m in msgs.items() if t.startswith('أصناف تحت حد الطلب')]
check(r1['sent_now'] >= 2 and st and 'NTFY-LOW' in st[0]['message'] and st[0]['click'] == 'http://wms.local:8080/#/items?low=1', 'notify: low-stock alert sent with deep link')
check(any(t.startswith('الملخص اليومي') for t in msgs), 'notify: daily summary sent')
pmm = [m for t, m in msgs.items() if t.startswith('الصيانة الوقائية')]
check(pmm and 'المواد' in pmm[0]['message'] and 'متأخرة' in pmm[0]['message'], 'notify: early PM alert with materials status')
check(any(t.startswith('عدادات لم تُحدَّث') for t in msgs), 'notify: stale hour-meter alert')
sm = [m for t, m in msgs.items() if t.startswith('عينات الزيت')]
check(sm and 'لم تُسجَّل عينة' in sm[0]['message'] and 'بانتظار النتيجة' in sm[0]['message'], 'notify: overdue sample result and missing sample alerts')
check(not any(re.search(r'JOD|د\.أ|\bcost', m['message']) for m in msgs.values()), 'notify: no money in messages')
NTFY.clear()
r2 = call(admin, 'POST', '/api/notify/run', {})
check(r2['sent_now'] == 0 and not NTFY, 'notify: no duplicate on second run')
ms = client(); call(ms, 'POST', '/api/login', {'username': 'maint', 'password': 'maint123'})
mk = {k['key'] for k in call(ms, 'GET', '/api/notify/me')['available']}
check('system' not in mk and 'pr' not in mk, 'notify: kinds limited by permissions')
call(ms, 'POST', '/api/notify/me', {'kinds': ['system', 'pm']})
check(call(ms, 'GET', '/api/notify/me')['kinds'] == ['pm'], 'notify: cannot subscribe to unauthorized kind')
old = nm['topic']
check(call(admin, 'POST', '/api/notify/me/reset', {})['topic'] != old, 'notify: topic can be rotated')
call(admin, 'POST', '/api/notify/settings', {'ntfy_enabled': 0, 'ntfy_server': 'http://127.0.0.1:8799', 'ntfy_interval_min': 15, 'ntfy_daily_hour': 7})
check(call(admin, 'POST', '/api/notify/run', {})['sent_now'] == 0, 'notify: disabled sends nothing')
nsrv.shutdown()
call(admin, 'DELETE', '/api/items/%d' % (nlow.get('id') or nlow.get('item', {}).get('id')))

full = call(admin, 'GET', '/api/export/full', raw=True)
check(full[:2] == b'PK', 'full export download')
print('backup status warnings:', bl['status']['warnings'])
items_before = call(admin, 'GET', '/api/items?limit=1')['count']
call(admin, 'POST', '/api/items', {'part_no': 'AFTER-BACKUP', 'name': 'صنف بعد النسخة'})
check(call(admin, 'GET', '/api/items?limit=1')['count'] == items_before + 1, 'item added after backup')
call(admin, 'POST', '/api/backups/restore', {'name': b['name'], 'confirm': 'لا'}, expect=400)
rs = call(admin, 'POST', '/api/backups/restore', {'name': b['name'], 'confirm': 'استعادة'})
check(rs['ok'] and rs['safety_backup'], 'restore from backup with safety copy')
admin2 = client()
call(admin2, 'POST', '/api/login', {'username': 'hamzeh', 'password': 'dev1234567'})
check(call(admin2, 'GET', '/api/items?limit=1')['count'] == items_before, 'restored DB no longer has the item added after backup')
admin = admin2
rs2 = call(admin, 'POST', '/api/backups/restore-upload', {'filename': 'x.zip', 'data': base64.b64encode(zf).decode(), 'confirm': 'استعادة'})
check(rs2['ok'], 'restore by uploading backup zip')
call(admin, 'POST', '/api/login', {'username': 'hamzeh', 'password': 'dev1234567'})
call(admin, 'POST', '/api/backups/restore-upload', {'filename': 'bad.db', 'data': base64.b64encode(b'not a database' * 100).decode(),
                                                   'confirm': 'استعادة'}, expect=400)
# ---------------------------------------------------------------- استلام بلا فاتورة، فاتورة متأخرة، صرف مباشر، دورة الإصلاح من إنجاز العمل
LI = call(admin, 'POST', '/api/items', {'part_no': 'LATE-INV-1', 'name': 'صنف فاتورة متأخرة', 'location': 'A-1-1'})
lid = LI.get('id') or LI['item']['id']
mach = call(admin, 'GET', '/api/machines?limit=5')[0]
sup = call(admin, 'GET', '/api/suppliers')[0]
call(admin, 'POST', '/api/vouchers', {'type': 'IN', 'supplier_id': sup['id'], 'lines': [{'item_id': lid, 'qty': 4}]}, expect=400)
vin = call(admin, 'POST', '/api/vouchers', {'type': 'IN', 'supplier_id': sup['id'], 'awaiting_invoice': 1, 'lines': [{'item_id': lid, 'qty': 4}]})
vd = call(admin, 'GET', '/api/vouchers/%d' % vin['id'])
check(vd['awaiting_invoice'] == 1 and vd['total'] == 0, 'late invoice: receipt saved with no value, flagged awaiting')
vo = call(admin, 'POST', '/api/vouchers', {'type': 'OUT', 'machine_id': mach['id'], 'receiver_name': 'فني', 'lines': [{'item_id': lid, 'qty': 1}]})
pi = call(admin, 'GET', '/api/pending-invoices')
check(any(r['id'] == vin['id'] for r in pi['receipts']), 'late invoice: receipt listed as awaiting invoice')
call(admin, 'POST', '/api/vouchers/%d/invoice' % vin['id'], {'invoice_no': 'LATE-77', 'lines': [{'line_id': vd['lines'][0]['id']}]}, expect=400)
ri = call(admin, 'POST', '/api/vouchers/%d/invoice' % vin['id'], {'invoice_no': 'LATE-77', 'invoice_date': vd['date'], 'lines': [{'line_id': vd['lines'][0]['id'], 'unit_cost': 25}]})
vd2, vo2 = call(admin, 'GET', '/api/vouchers/%d' % vin['id']), call(admin, 'GET', '/api/vouchers/%d' % vo['id'])
itl = call(admin, 'GET', '/api/items/%d' % lid)
itl = itl.get('item', itl)
check(vd2['awaiting_invoice'] == 0 and abs(vd2['total'] - 100) < 1e-6 and vd2['invoice_id'], 'late invoice: prices and invoice linked to receipt')
check(abs(vo2['total'] - 25) < 1e-6 and ri['recosted_vouchers'] == 1 and abs(itl['avg_cost'] - 25) < 1e-6, 'late invoice: earlier issue re-costed from the invoice price')
call(admin, 'POST', '/api/vouchers/%d/invoice' % vin['id'], {'invoice_no': 'LATE-77', 'lines': [{'line_id': vd['lines'][0]['id'], 'unit_cost': 25}]}, expect=400)
check(not any(r['id'] == vin['id'] for r in call(admin, 'GET', '/api/pending-invoices')['receipts']), 'late invoice: removed from awaiting list')
q0 = itl['qty']
dr = call(admin, 'POST', '/api/vouchers', {'type': 'IN', 'supplier_id': sup['id'], 'invoice_no': 'DIR-1', 'issue_machine_id': mach['id'], 'issue_receiver': 'فني',
                                           'lines': [{'item_id': lid, 'qty': 2, 'unit_cost': 30}]})
itl2 = call(admin, 'GET', '/api/items/%d' % lid)
itl2 = itl2.get('item', itl2)
check(dr.get('out_no') and abs(itl2['qty'] - q0) < 1e-9, 'receipt with direct issue to machine creates the issue voucher')
# دورة الإصلاح: إنجاز عمل ← إرسال ← عودة بلا فاتورة ← فاتورة متأخرة
un = call(admin, 'POST', '/api/units', {'kind': 'part', 'origin': 'used', 'part_no': 'RP-CYC-1', 'description': 'مضخة للتجربة', 'serials': 'CYC-1', 'condition': 'repair'})
uid = (un.get('ids') or [un.get('id')])[0] if isinstance(un, dict) else un[0]['id']
wc = call(admin, 'POST', '/api/wc', {'materials': 'مضخة للتجربة CYC-1', 'before_text': 'تسريب'})
snd = call(admin, 'POST', '/api/units/%d/repair' % uid, {'vendor_name': 'ورشة التجربة', 'reason': 'تسريب', 'wc_id': wc['id']})
w1 = call(admin, 'GET', '/api/wc/%d' % wc['id'])
check(w1['repair_event_id'] == snd['id'] and w1['repair_status'] == 'open', 'repair cycle: send linked to the work completion')
call(admin, 'POST', '/api/repairs/%d/receive' % snd['id'], {'result': 'returned', 'awaiting_invoice': True})
w2 = call(admin, 'GET', '/api/wc/%d' % wc['id'])
check(w2['awaiting_invoice'] == 1 and any(r['id'] == snd['id'] for r in call(admin, 'GET', '/api/pending-invoices')['repairs']), 'repair cycle: returned without invoice is awaiting')
call(admin, 'POST', '/api/repairs/%d/invoice' % snd['id'], {'invoice_no': 'RPINV-9', 'cost': 140})
w3 = call(admin, 'GET', '/api/wc/%d' % wc['id'])
u3 = call(admin, 'GET', '/api/units/%d' % uid)
u3 = u3.get('unit', u3)
check(w3['awaiting_invoice'] == 0 and abs(w3['cost'] - 140) < 1e-6 and w3['invoice_no'] == 'RPINV-9' and abs(u3['pending_charge'] - 140) < 1e-6, 'repair cycle: late repair invoice sets cost on WC and pending charge')

# إنجاز عمل لورشة في الموقع: نوع، عداد، S/N، فاتورة لاحقة، حالة بعد الإصلاح
sup_w = call(admin, 'POST', '/api/suppliers', {'name': 'ورشة موقع للتجربة'})
ws = call(admin, 'POST', '/api/wc', {'kind': 'workshop', 'title': 'Boom welding', 'materials': 'لحام ذراع', 'before_text': 'شرخ في الذراع', 'hour_meter': 12450, 'serials': 'SN-A1, SN-A2', 'supplier_id': sup_w['id']})
w4 = call(admin, 'GET', '/api/wc/%d' % ws['id'])
check(w4['kind'] == 'workshop' and abs(w4['hour_meter'] - 12450) < 1e-6 and w4['serials'] == 'SN-A1, SN-A2' and not w4['cost'], 'WC workshop: kind, hour meter, S/N saved without cost')
check(any(r['id'] == ws['id'] for r in call(admin, 'GET', '/api/pending-invoices')['wcs']), 'WC workshop listed as awaiting invoice')
wi = call(admin, 'POST', '/api/wc/%d/invoice' % ws['id'], {'invoice_no': 'WS-77', 'cost': 300})
w5 = call(admin, 'GET', '/api/wc/%d' % ws['id'])
check(abs(w5['cost'] - 300) < 1e-6 and w5['invoice_no'] == 'WS-77' and wi['invoice_id'] and not any(r['id'] == ws['id'] for r in call(admin, 'GET', '/api/pending-invoices')['wcs']), 'WC workshop: invoice sets cost and creates invoice')
call(admin, 'POST', '/api/wc/%d/invoice' % wc['id'], {'invoice_no': 'X', 'cost': 1}, expect=400)
call(admin, 'POST', '/api/wc/%d/after' % ws['id'], {'after_text': 'تركّبت وعملت جيداً'})
check(call(admin, 'GET', '/api/wc/%d' % ws['id'])['after_text'] == 'تركّبت وعملت جيداً', 'WC after-repair state set later')
call(admin, 'POST', '/api/wc', {'materials': 'x', 'hour_meter': -5}, expect=400)

# 1.0.2: رقم الشاصي والمحرك و Prefix، والأرقام البديلة و Where Used
csvm = 'رقم الآلية,رقم الشاصي,رقم المحرك\n992G-01,AXG01577,1PW04210\n777D-02,AGC00587,8YR01234\n'
res = call(admin, 'POST', '/api/import/machines', {'filename': 'sn.csv', 'data': base64.b64encode(csvm.encode('utf-8-sig')).decode()})
check(res['updated'] >= 2 and not res['errors'], 'machine chassis/engine sheet imported (%s)' % res)
m992 = call(admin, 'GET', '/api/machines?q=992G-01')[0]
md = call(admin, 'GET', '/api/machines/%d' % m992['id'])['machine']
check(md['serial_no'] == 'AXG01577' and md['engine_serial'] == '1PW04210' and md['chassis_prefix'] == 'AXG' and md['engine_prefix'] == '1PW',
      'machine page shows chassis/engine prefixes')
check(any(x['code'] == '992G-01' for x in call(admin, 'GET', '/api/machines?q=1PW04210')), 'machine search by engine serial')
xi = call(admin, 'POST', '/api/items', {'part_no': 'XREF-1', 'name': 'clamp', 'unit': 'pc'})['id']
xr = call(admin, 'PUT', '/api/items/%d/xref' % xi, {'alt_part_nos': '5S5903; 8d2396', 'where_used': '992G (AXG1-UP)\n777D (AGC1-500)\n3508B ENGINE (1PW5000-UP)'})
codes = sorted((x['code'], x['by']) for x in xr['fleet_use'])
check(('992G-01', 'chassis') in codes and ('777D-02', 'chassis') not in codes, 'where used matches fleet by prefix and serial range (%s)' % codes)
it_x = call(admin, 'GET', '/api/items/%d' % xi)
check(it_x['item']['alt_part_nos'] == '5S5903, 8D2396' and it_x['fleet_use'], 'item card returns alternative numbers and fleet use')
_ir = call(admin, 'GET', '/api/items?q=8D2396'); _ir = _ir.get('rows', _ir.get('items', [])) if isinstance(_ir, dict) else _ir
check(any(r['id'] == xi for r in _ir), 'search by alternative number finds the item')

# ===== 1.1.0: الزيوت والشحوم والسوائل
om = call(admin, 'GET', '/api/oils/meta')
check(len(om['points']) == 4 and any(f['name'] == 'زيت 40' for f in om['fluids']) and any(f['name'] == 'شحم' and not f['track_liters'] for f in om['fluids']),
      'oils: 4 points and default fluids seeded (grease tracked by barrel)')
f40 = [f for f in om['fluids'] if f['name'] == 'زيت 40'][0]
p14 = [p for p in om['points'] if p['site'] == 'خام 14' and p['kind'] == 'truck'][0]
oit = call(admin, 'POST', '/api/items', {'part_no': 'OIL-40-209', 'name': 'زيت محرك 40 برميل', 'unit': 'برميل', 'opening_qty': 10, 'opening_cost': 418})['id']
call(admin, 'PUT', '/api/oils/fluids/%d' % f40['id'], {'name': 'زيت 40', 'category': 'engine', 'part_no': 'NOPE-1', 'pack_liters': 209}, expect=400)
call(admin, 'PUT', '/api/oils/fluids/%d' % f40['id'], {'name': 'زيت 40', 'category': 'engine', 'part_no': 'oil-40-209', 'pack_liters': 209, 'track_liters': 1, 'waste_tank': 'black'})
om_m = [m for m in call(admin, 'GET', '/api/machines?limit=500') if m['model']][0]
call(admin, 'PUT', '/api/oils/specs', {'model': om_m['model'], 'rows': [{'compartment': 'المحرك', 'fluid_id': f40['id'], 'capacity_l': 140, 'interval_h': 250}]})
call(store, 'POST', '/api/login', {'username': 'store', 'password': 'store123'})   # الاستعادة أعلاه تُخرج بقية المستخدمين (النسخ بلا جلسات)
call(store, 'PUT', '/api/oils/specs', {'model': om_m['model'], 'rows': []}, expect=403)
iss = call(admin, 'POST', '/api/oils/issue', {'point_id': p14['id'], 'lines': [{'fluid_id': f40['id'], 'qty': 3}]})
vi = call(admin, 'GET', '/api/vouchers/%d' % iss['id'])
check(vi['lube_point'] and not vi['machine_id'] and abs(vi['total'] - 3 * 418) < 1e-6, 'barrels issued to point by voucher (FIFO cost, no machine)')
call(admin, 'POST', '/api/oils/entries', {'point_id': p14['id'], 'rows': [{'machine_id': om_m['id'], 'fluid_id': f40['id'], 'liters': 25, 'kind': 'topup'}]}, expect=400)
oth = [f for f in om['fluids'] if f['name'] == 'زيت 10'][0]
call(admin, 'POST', '/api/oils/entries', {'point_id': p14['id'], 'rows': [{'machine_id': om_m['id'], 'compartment': 'المحرك', 'fluid_id': oth['id'], 'liters': 5}]}, expect=400)
hm0 = om_m['hour_meter'] or 0
se = call(admin, 'POST', '/api/oils/entries', {'point_id': p14['id'], 'rows': [
    {'machine_id': om_m['id'], 'hour_meter': hm0 + 3, 'compartment': 'المحرك', 'fluid_id': f40['id'], 'liters': 140, 'kind': 'change'},
    {'machine_id': om_m['id'], 'compartment': 'المحرك', 'fluid_id': f40['id'], 'liters': 30, 'kind': 'topup', 'reason': 'تسريب'}]})
check(se['saved'] == 2, 'daily oils form saved')
smy = call(admin, 'GET', '/api/oils/summary')
pt = [p for p in smy['points'] if p['id'] == p14['id']][0]['fluids'][0]
check(abs(pt['closing_l'] - (3 * 209 - 170)) < 1e-6 and abs(pt['closing_barrels'] - (627 - 170) / 209) < 1e-6, 'point book balance in litres and barrels (%s)' % pt['closing_l'])
mrow = [m for m in smy['machines'] if m['machine_id'] == om_m['id']][0]
check(abs(mrow['by_fluid'][str(f40['id'])] - 170) < 1e-6 and abs(mrow['cost'] - 170 * 2) < 1e-6, 'machine litres and cost per litre from barrels (2/L)')
check(any(abs(w['black'] - 140 * 0.9) < 1e-6 for w in smy['waste']), 'black waste oil estimate = change litres minus 10%')
mxx = call(admin, 'GET', '/api/oils/matrix?fluid_id=%d' % f40['id'])
check(any(m['machine_id'] == om_m['id'] and abs(m['total'] - 170) < 1e-6 for m in mxx['machines']), 'daily matrix machines x days')
mc = call(admin, 'GET', '/api/reports/machine-cost?machine_id=%d' % om_m['id'])
check(abs(mc['summary']['lube'] - 340) < 1e-6 and mc['oils'], 'machine cost report includes oils (340)')
sc = call(admin, 'GET', '/api/reports/site-cost')
check(abs(sum(r['lube'] for r in sc['rows']) - 340) < 1e-6, 'site cost: oils counted once (barrels to point excluded from parts)')
kf = call(admin, 'GET', '/api/pm/kit-fluids/%d?level=500' % om_m['id'])
check(kf['fluids'] and kf['fluids'][0]['liters'] == 140 and kf['fluids'][0]['available'], 'PM level 500 includes engine oil 140 L, available in warehouse')
call(admin, 'PUT', '/api/pm/plans/%d' % om_m['id'], {'plans': [{'interval': 250, 'items': []}, {'interval': 500, 'items': []}]})
psv = call(admin, 'POST', '/api/pm/services', {'machine_id': om_m['id'], 'level': 500, 'hour_meter': hm0 + 10, 'record_only': 1})
check(psv['id'], 'record-only PM ignores fluids')
psv2 = call(admin, 'POST', '/api/pm/services', {'machine_id': om_m['id'], 'level': 250, 'hour_meter': hm0 + 12, 'receiver_name': 'فني', 'override_reserved': 1,
                                               'lines': [{'item_id': fi['id'], 'qty': 1}], 'point_id': p14['id'], 'fluids': [{'compartment': 'المحرك', 'fluid_id': f40['id'], 'liters': 140}]})
pe = call(admin, 'GET', '/api/oils/entries?machine_id=%d&kind=change' % om_m['id'])
check(any(e['pm_service_id'] == psv2['id'] and e['liters'] == 140 for e in pe), 'PM service records engine oil as a periodic change (no double entry)')
fcst = call(admin, 'GET', '/api/oils/forecast?days=30')
check('rows' in fcst and 'shortages' in fcst, 'monthly oils forecast')
call(admin, 'POST', '/api/oils/none', {'point_id': p14['id'], 'date': '2026-01-01'})
xb = call(admin, 'GET', '/api/oils/export', raw=True)
check(xb[:2] == b'PK', 'oils Excel export (machines x days + summary)')
call(viewer_c, 'POST', '/api/oils/entries', {'point_id': p14['id'], 'rows': []}, expect=403) if 'viewer_c' in globals() else None
ce = call(admin, 'POST', '/api/oils/entries/%d/cancel' % se['ids'][1], {'reason': 'خطأ'})
smy2 = call(admin, 'GET', '/api/oils/summary')
pt2 = [p for p in smy2['points'] if p['id'] == p14['id']][0]['fluids'][0]
check(abs(pt2['closing_l'] - (627 - 140 - 140)) < 1e-6, 'cancelled line returns litres to point balance')
# ---- منع ازدواج الحفظ: مرجع الحفظ (client_ref) + كشف السطر المطابق
_db = {'point_id': p14['id'], 'date': '2026-01-02', 'rows': [{'machine_id': om_m['id'], 'compartment': 'المحرك', 'fluid_id': f40['id'], 'liters': 5, 'kind': 'topup'}]}
_cnt = lambda: len([e for e in call(admin, 'GET', '/api/oils/entries?machine_id=%d' % om_m['id']) if e['date'] == '2026-01-02' and e.get('status', 'active') == 'active'])
r1 = call(admin, 'POST', '/api/oils/entries', dict(_db, client_ref='ref-oil-0001'))
r2 = call(admin, 'POST', '/api/oils/entries', dict(_db, client_ref='ref-oil-0001'))
check(r1['saved'] == 1 and r2.get('duplicate') and r2['ids'] == r1['ids'] and _cnt() == 1, 'dedupe: same save ref sent twice is stored once')
e3 = call(admin, 'POST', '/api/oils/entries', dict(_db, client_ref='ref-oil-0001', rows=[dict(_db['rows'][0], liters=6)]), expect=409)
check(e3.get('code') == 'ref_changed' and _cnt() == 1, 'dedupe: same ref with changed data is refused (409)')
e4 = call(admin, 'POST', '/api/oils/entries', dict(_db, client_ref='ref-oil-0002'), expect=409)
check(e4.get('code') == 'dup_entry' and _cnt() == 1, 'dedupe: identical line in a new save needs confirmation')
r5 = call(admin, 'POST', '/api/oils/entries', dict(_db, client_ref='ref-oil-0003', confirm_dup=1))
check(r5['saved'] == 1 and _cnt() == 2, 'dedupe: confirmed second top-up is saved')
call(admin, 'POST', '/api/oils/entries', dict(_db, client_ref='bad ref!'), expect=400)
nn1 = call(admin, 'POST', '/api/oils/none', {'point_id': p14['id'], 'date': '2026-01-03', 'client_ref': 'ref-none-0001'})
nn2 = call(admin, 'POST', '/api/oils/none', {'point_id': p14['id'], 'date': '2026-01-03', 'client_ref': 'ref-none-0001'})
check(nn1.get('ok') and nn2.get('duplicate'), 'dedupe: "no top-up today" with the same ref')
with db.read() as _c:
    _hm = _c.execute('SELECT hour_meter FROM machines WHERE id=?', (om_m['id'],)).fetchone()[0] or 0
    _n0 = _c.execute('SELECT COUNT(*) FROM meter_readings WHERE machine_id=?', (om_m['id'],)).fetchone()[0]
_rd = {'readings': [{'machine_id': om_m['id'], 'reading': _hm + 50, 'date': '2026-01-04'}]}
m1 = call(admin, 'POST', '/api/pm/meters', dict(_rd, client_ref='ref-mtr-0001'))
m2 = call(admin, 'POST', '/api/pm/meters', dict(_rd, client_ref='ref-mtr-0001'))
m3 = call(admin, 'POST', '/api/pm/meters', dict(_rd, client_ref='ref-mtr-0002'))
with db.read() as _c:
    _n1 = _c.execute('SELECT COUNT(*) FROM meter_readings WHERE machine_id=?', (om_m['id'],)).fetchone()[0]
check(m1['saved'] == 1 and m2.get('duplicate') and m3['saved'] == 0 and m3['same'] == 1 and _n1 == _n0 + 1, 'dedupe: meter reading stored once (same ref, then same value)')
with db.read() as _c:
    _rr = _c.execute("SELECT COUNT(*) FROM request_refs WHERE ref LIKE 'ref-%'").fetchone()[0]
check(_rr == 5, 'dedupe: only successful saves keep their ref (%d)' % _rr)
from app import notify as _nt
with db.read() as _c:
    _al = _nt.collect(_c, __import__('datetime').datetime(2026, 12, 22, 10, 5))
check(isinstance(_al.get('oils'), list), 'oils alerts collected (forms/forecast/abnormal)')
# صرف الزيوت من المستودع: لنقطة فقط، والقسم يعلم بها
call(admin, 'POST', '/api/vouchers', {'type': 'OUT', 'machine_id': om_m['id'], 'receiver_name': 'فني', 'lines': [{'item_id': oit, 'qty': 1}]}, expect=400)
vp = call(admin, 'POST', '/api/vouchers', {'type': 'OUT', 'lube_point_id': p14['id'], 'receiver_name': 'سائق السيارة', 'lines': [{'item_id': oit, 'qty': 2}]})
vpl = call(admin, 'GET', '/api/vouchers?type=OUT')
vpl = vpl['rows'] if isinstance(vpl, dict) else vpl
check(any(r['id'] == vp['id'] and r['lube_point'] for r in vpl), 'warehouse OUT voucher to a lube point (oil cannot be issued to a machine)')
inc = call(admin, 'GET', '/api/oils/incoming')
check(any(b['point'] == p14['name'] and abs(b['barrels'] - 5) < 1e-6 for b in inc['by_point']), 'oils section sees barrels issued per point (5)')
# الزيت العادم: خزانات، سحب، أرشيف
wo = call(admin, 'GET', '/api/oils/waste')
tb = [t for t in wo['tanks'] if t['site'] == 'خام 14' and t['tank'] == 'black'][0]
check(abs(tb['level_l'] - 280 * 0.9) < 1e-6 and tb['adds_count'] == 2, 'waste tank level = estimated waste since start (%s)' % tb['level_l'])
call(admin, 'PUT', '/api/oils/waste/tanks', {'density': 0.9, 'tanks': [{'site': 'خام 14', 'tank': 'black', 'capacity_l': 280}]})
call(store, 'PUT', '/api/oils/waste/tanks', {'tanks': []}, expect=403)
wo = call(admin, 'GET', '/api/oils/waste')
tb = [t for t in wo['tanks'] if t['site'] == 'خام 14' and t['tank'] == 'black'][0]
check(abs(tb['pct'] - 90) < 1e-6, 'tank percent from capacity')
with db.read() as _c:
    _al = _nt.collect(_c, __import__('datetime').datetime(2026, 12, 22, 10, 5))
check(any(k[0].startswith('oilwt:') for k in _al['oils']), 'alert when waste tank is 90% full')
call(admin, 'POST', '/api/oils/waste/pickups', {'site': 'خام 14', 'tank': 'black'}, expect=400)
pk1 = call(admin, 'POST', '/api/oils/waste/pickups', {'site': 'خام 14', 'tank': 'black', 'weight_kg': 90, 'full_empty': 0, 'party': 'شركة تدوير'})
check(abs(pk1['liters_eff'] - 100) < 1e-6, 'partial pickup by weight converted to litres (90 kg / 0.9)')
wo = call(admin, 'GET', '/api/oils/waste')
tb = [t for t in wo['tanks'] if t['site'] == 'خام 14' and t['tank'] == 'black'][0]
check(abs(tb['level_l'] - 152) < 1e-6, 'partial pickup reduces the level (152)')
pk2 = call(admin, 'POST', '/api/oils/waste/pickups', {'site': 'خام 14', 'tank': 'black', 'liters': 160, 'full_empty': 1})
check(abs(pk2['est_before'] - 152) < 1e-6, 'full emptying records estimate before (variance)')
wo = call(admin, 'GET', '/api/oils/waste')
tb = [t for t in wo['tanks'] if t['site'] == 'خام 14' and t['tank'] == 'black'][0]
check(tb['level_l'] == 0 and tb['adds_count'] == 0 and len(wo['pickups']) == 2 and wo['kpi']['out_year'] == 260, 'full emptying resets the tank; archive has 2 pickups')
call(admin, 'POST', '/api/oils/waste/pickups/%d/cancel' % pk2['id'], {'reason': 'خطأ'})
wo = call(admin, 'GET', '/api/oils/waste')
tb = [t for t in wo['tanks'] if t['site'] == 'خام 14' and t['tank'] == 'black'][0]
check(abs(tb['level_l'] - 152) < 1e-6, 'cancelled pickup restores the level')
from app import backup as _bk, xlsx as _xl
_sh = {x['name']: x for x in _xl.read_xlsx_all(_bk.excel_snapshot())}
check('الزيوت اليومية' in _sh and 'سحب الزيت العادم' in _sh, 'Excel backup archive includes oils daily forms and waste pickups')
check(any(any(str(c).startswith('نقطة: ') for c in row) for row in _sh['كل الحركات']['rows']), 'Excel backup shows the lube point for point vouchers')

# ---- أداء قاعدة البيانات: فهارس الأداء، ومجاميع التقارير المقصوصة تبقى صحيحة
with db.read() as _c:
    _ix = {r[0] for r in _c.execute("SELECT name FROM sqlite_master WHERE type='index'")}
check(all(x in _ix for x in ('ix_sl_voucher', 'ix_ue_voucher', 'ix_units_item', 'ix_units_serial', 'ix_wc_repair')), 'performance indexes exist')
for _name, _keys in (('issues', ('by_machine', 'by_category', 'by_receiver', 'by_user', 'by_site')), ('receipts', ('by_supplier',))):
    capped_report_check(_name, _keys)

from app import backup as bk  # noqa
check(bk.check_integrity(), 'integrity check ok')
call(admin, 'POST', '/api/reset', {'confirm': 'no'}, expect=400)
call(admin, 'POST', '/api/reset', {'confirm': 'مسح'})
d2 = call(admin, 'GET', '/api/dashboard')
check(d2['kpis']['items_count'] == 0 and len(call(admin, 'GET', '/api/categories')) == 13, 'reset wipes data, keeps admin, re-adds categories')
call(store, 'GET', '/api/dashboard', expect=401)

print('\n' + ('ALL PASSED' if not FAILS else '%d FAILURES' % len(FAILS)))
srv.shutdown()
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(1 if FAILS else 0)
