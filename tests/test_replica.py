# -*- coding: utf-8 -*-
"""اختبار الجهاز الاحتياطي اللحظي بخادمين حقيقيين: تزامن، مرفقات، قراءة فقط، بصمة، ترقية، وعودة الرئيسي القديم احتياطياً"""
import base64
import http.cookiejar
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

WMS = '/home/claude/wms'
FAILS = []
PROCS = {}


def check(cond, msg):
    print(('ok  ' if cond else 'FAIL'), msg)
    if not cond:
        FAILS.append(msg)


def start(name, port, data, extra_env=None):
    env = dict(os.environ, WMS_DATA=data, WMS_PORT=str(port), WMS_REPL_DIGEST_DELAY='4')
    env.update(extra_env or {})
    p = subprocess.Popen([sys.executable, 'server.py', '--no-browser'], cwd=WMS, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    PROCS[name] = p
    for _ in range(100):
        try:
            urllib.request.urlopen('http://127.0.0.1:%d/api/status' % port, timeout=2).read()
            return p
        except Exception:
            time.sleep(0.2)
    raise SystemExit('server %s did not start' % name)


def stop(name):
    p = PROCS.pop(name, None)
    if p:
        p.terminate()
        p.wait(10)


class C:
    def __init__(self, port):
        self.base = 'http://127.0.0.1:%d' % port
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, method, path, body=None, expect=200, raw=False):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if data is not None:
            req.add_header('Content-Type', 'application/json')
        try:
            r = self.op.open(req, timeout=120)
            st, pl, ct = r.status, r.read(), r.headers.get('Content-Type', '')
        except urllib.error.HTTPError as e:
            st, pl, ct = e.code, e.read(), e.headers.get('Content-Type', '')
        if expect is not None and st != expect:
            msg = '%s %s %s -> %s (expected %s): %s' % (self.base, method, path, st, expect, pl[:300].decode('utf-8', 'replace'))
            FAILS.append(msg)
            print('FAIL', msg)
        if raw or 'json' not in ct:
            return pl
        return json.loads(pl.decode('utf-8'))

    def login(self):
        return self.call('POST', '/api/login', {'username': 'hamzeh', 'password': 'dev1234567'})


def wait(fn, secs=15):
    t = time.time()
    while time.time() - t < secs:
        try:
            if fn():
                return True
        except Exception:
            pass
        time.sleep(0.3)
    return False


A, B = tempfile.mkdtemp(prefix='wms_repA_'), tempfile.mkdtemp(prefix='wms_repB_')
PA, PB = 8781, 8782
try:
    start('A', PA, A)
    a = C(PA)
    a.call('POST', '/api/setup', {'company_name': 'أركان', 'project_name': 'اختبار التزامن', 'full_name': 'Eng. Hamzeh N. Tarawneh',
                                  'username': 'hamzeh', 'password': 'dev1234567', 'demo': True})
    a.login()
    en = a.call('POST', '/api/replica/enable', {})
    check(en['enabled'] and len(en['token']) > 20 and en['role'] == 'primary', 'primary enabled with a pairing key')
    # الاحتياطي يُعدّ من ملف الإعداد (كما يفعل معالج التثبيت)
    with open(os.path.join(B, 'replica.json'), 'w', encoding='utf-8') as f:
        json.dump({'role': 'standby', 'primary_url': 'http://127.0.0.1:%d' % PA, 'token': en['token']}, f)
    start('B', PB, B)
    b = C(PB)
    check(wait(lambda: json.loads(urllib.request.urlopen(b.base + '/api/status').read())['setup_needed'] is False, 30), 'standby received the full database')
    b.login()
    items_a = len(a.call('GET', '/api/items?limit=5000')['rows'])
    check(wait(lambda: len(b.call('GET', '/api/items?limit=5000')['rows']) == items_a), 'same items on both (%d)' % items_a)
    me = b.call('GET', '/api/me')
    check(me['replica']['role'] == 'standby', 'standby reports its role to the UI')
    # تغيير على الرئيسي يظهر على الاحتياطي خلال ثوانٍ
    it = a.call('GET', '/api/items?limit=5')['rows'][0]
    t0 = time.time()
    v = a.call('POST', '/api/vouchers', {'type': 'IN', 'lines': [{'item_id': it['id'], 'qty': 3, 'unit_cost': 7}]})
    check(wait(lambda: b.call('GET', '/api/vouchers/%d' % v['id'], expect=None).get('no') == v['no'], 10),
          'voucher replicated to the standby in %.1fs' % (time.time() - t0))
    qa = a.call('GET', '/api/items/%d' % it['id'])['item']['qty']
    check(wait(lambda: b.call('GET', '/api/items/%d' % it['id'])['item']['qty'] == qa), 'stock balance identical on both')
    # المرفقات
    inv = a.call('GET', '/api/invoices')
    inv = (inv.get('rows') if isinstance(inv, dict) else inv) or []
    att = a.call('POST', '/api/attachments', {'entity': 'invoice', 'entity_id': inv[0]['id'], 'filename': 'فاتورة.jpg',
                                              'data': base64.b64encode(b'\xff\xd8\xff\xe0' + os.urandom(3000)).decode()})
    fa = a.call('GET', '/api/attachments/%d/file' % att['id'], raw=True)
    check(wait(lambda: b.call('GET', '/api/attachments/%d/file' % att['id'], raw=True, expect=None) == fa, 10), 'invoice image copied to the standby, identical bytes')
    # الاحتياطي للقراءة فقط
    r = b.call('POST', '/api/vouchers', {'type': 'IN', 'lines': [{'item_id': it['id'], 'qty': 1, 'unit_cost': 1}]}, expect=409)
    check(r.get('code') == 'standby', 'standby refuses writes')
    # بصمة البيانات
    check(wait(lambda: b.call('GET', '/api/replica/status').get('digest_ok') is True, 25), 'data fingerprint matches primary')
    # حذف مرفق
    a.call('DELETE', '/api/attachments/%d' % att['id'])
    check(wait(lambda: not b.call('GET', '/api/attachments?entity=invoice&entity_id=%d' % inv[0]['id']) or
               all(x['id'] != att['id'] for x in b.call('GET', '/api/attachments?entity=invoice&entity_id=%d' % inv[0]['id'])), 10), 'attachment deletion replicated')
    # مفتاح خاطئ
    req = urllib.request.Request(a.base + '/api/replica/changes?since=0', headers={'X-Replica-Token': 'wrong'})
    try:
        urllib.request.urlopen(req)
        check(False, 'wrong pairing key rejected')
    except urllib.error.HTTPError as e:
        check(e.code == 403, 'wrong pairing key rejected')
    # الترقية مرفوضة والرئيسي يعمل
    r = b.call('POST', '/api/replica/promote', {'confirm': 'رئيسي'}, expect=400)
    check('ما زال يعمل' in r.get('error', ''), 'promotion refused while the primary is alive')
    last = a.call('POST', '/api/vouchers', {'type': 'IN', 'lines': [{'item_id': it['id'], 'qty': 2, 'unit_cost': 7}]})
    check(wait(lambda: b.call('GET', '/api/vouchers/%d' % last['id'], expect=None).get('no'), 10), 'last voucher before failure replicated')
    # تعطل الرئيسي → ترقية الاحتياطي
    stop('A')
    st = b.call('POST', '/api/replica/promote', {'confirm': 'رئيسي'})
    check(st['role'] == 'primary' and st['enabled'], 'standby promoted to primary after the primary went down')
    nv = b.call('POST', '/api/vouchers', {'type': 'IN', 'lines': [{'item_id': it['id'], 'qty': 5, 'unit_cost': 7}]})
    check(nv.get('id'), 'new primary accepts writes')
    # الرئيسي القديم يعود احتياطياً للجديد
    start('A', PA, A)
    a2 = C(PA)
    a2.login()
    j = a2.call('POST', '/api/replica/join', {'primary_url': 'http://127.0.0.1:%d' % PB, 'token': st['token'], 'confirm': 'احتياطي'})
    check(j['role'] == 'standby', 'old primary rejoined as standby')
    a2.login()
    check(wait(lambda: a2.call('GET', '/api/vouchers/%d' % nv['id'], expect=None).get('no'), 15), 'old primary received the writes made during the failover')
    a2.call('POST', '/api/vouchers', {'type': 'IN', 'lines': [{'item_id': it['id'], 'qty': 1, 'unit_cost': 1}]}, expect=409)
    check(b.call('GET', '/api/replica/status')['standby_seen_ago'] is not None, 'new primary sees its standby')
finally:
    for n in list(PROCS):
        stop(n)
    shutil.rmtree(A, ignore_errors=True)
    shutil.rmtree(B, ignore_errors=True)
print('\nALL PASSED' if not FAILS else '\nFAILURES: %d' % len(FAILS))
sys.exit(1 if FAILS else 0)
