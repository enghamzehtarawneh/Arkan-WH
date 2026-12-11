# -*- coding: utf-8 -*-
"""أدوات اختبار مشتركة (stdlib فقط): قاعدة بيانات مؤقتة، خادم على منفذ حر، عميل HTTP، ومستخدمون وأصناف للاختبار.

الاستخدام:
    import harness                      # يجب أن يسبق أي import من app (يضبط WMS_DATA)
    from app import core, db
    h = harness.Server(); h.setup(demo=True); admin = h.client('dev', 'dev1234567')
"""
import http.cookiejar
import json
import os
import socket
import sys
import tempfile
import threading
import urllib.error
import urllib.request

WMS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'wms'))
if WMS not in sys.path:
    sys.path.insert(0, WMS)
os.environ.setdefault('WMS_DATA', tempfile.mkdtemp(prefix='wms_t_'))
os.environ.setdefault('WMS_NOTIFY_DELAY', '9999')

from app import core, db  # noqa: E402

DEV = {'company_name': 'شركة الاختبار', 'project_name': 'مشروع الاختبار', 'full_name': 'Dev', 'username': 'dev', 'password': 'dev1234567'}


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


_ready = {}


def init_db(demo=False):
    """قاعدة البيانات مرة واحدة لكل عملية؛ تعيد مستخدم المبرمج (جلسة داخلية) لاستدعاء core مباشرة"""
    if 'dev' not in _ready:
        db.init()
        with db.tx() as c:
            if not db.one(c, 'SELECT id FROM users LIMIT 1'):
                core.setup_system(c, DEV)
            uid = db.one(c, "SELECT id FROM users WHERE username='dev'")['id']
            _ready['dev'] = core.session_user(c, core.create_session(c, uid))
            if demo:
                from app import demo as demo_mod
                demo_mod.load(c, _ready['dev'])
    return _ready['dev']


class Client:
    def __init__(self, base):
        self.base = base
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, method, path, body=None):
        """يعيد (الحالة، JSON أو bytes)"""
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if data is not None:
            req.add_header('Content-Type', 'application/json')
        try:
            r = self.op.open(req)
            status, payload, ctype = r.status, r.read(), r.headers.get('Content-Type', '')
        except urllib.error.HTTPError as e:
            status, payload, ctype = e.code, e.read(), e.headers.get('Content-Type', '')
        return status, (json.loads(payload.decode('utf-8')) if 'json' in ctype else payload)

    def get(self, path):
        return self.call('GET', path)[1]


class Server:
    """خادم النظام الحقيقي (web.Handler) على منفذ حر داخل نفس العملية"""

    def __init__(self):
        from http.server import ThreadingHTTPServer
        from app import web
        self.port = free_port()
        self.srv = ThreadingHTTPServer(('127.0.0.1', self.port), web.Handler)
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = 'http://127.0.0.1:%d' % self.port

    def client(self, username=None, password=None):
        c = Client(self.base)
        if username:
            st, r = c.call('POST', '/api/login', {'username': username, 'password': password})
            assert st == 200, r
        return c

    def stop(self):
        self.srv.shutdown()
        self.srv.server_close()


def make_user(perms, username, password='pass12345'):
    """مستخدم مخصص بصلاحيات محددة (عبر core مباشرة)"""
    dev = init_db()
    with db.tx() as c:
        core.save_user(c, dev, {'username': username, 'full_name': username, 'password': password, 'role': 'custom',
                                'perms': list(perms), 'active': 1})
    return username, password
