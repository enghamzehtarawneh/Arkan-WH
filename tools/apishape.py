# Dump response shapes of the endpoints the frontend uses
import http.cookiejar, json, os, sys, tempfile, threading, urllib.request, urllib.error
TMP = tempfile.mkdtemp(prefix='wms_shape_')
os.environ['WMS_DATA'] = TMP
sys.path.insert(0, '/home/claude/wms')
from app import db, web
from http.server import ThreadingHTTPServer
db.init()
srv = ThreadingHTTPServer(('127.0.0.1', 8766), web.Handler); srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
B = 'http://127.0.0.1:8766'
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def call(m, p, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(B + p, data=data, method=m)
    if data is not None: req.add_header('Content-Type', 'application/json')
    try:
        r = op.open(req); return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return {'__ERR__': e.code, 'msg': e.read().decode()[:200]}
call('POST', '/api/setup', {'full_name': 'Dev', 'username': 'dev', 'password': 'dev1234567', 'demo': 1})
def shape(o, d=0):
    if isinstance(o, dict):
        if d > 2: return '{%d keys}' % len(o)
        return '{' + ', '.join('%s:%s' % (k, shape(v, d + 1)) for k, v in o.items()) + '}'
    if isinstance(o, list):
        return '[%d x %s]' % (len(o), shape(o[0], d + 1) if o else '')
    return type(o).__name__[0]
ids = {}
def first(p, key='id', path=None):
    r = call('GET', p)
    rows = r if isinstance(r, list) else r.get(path or 'rows', [])
    return rows[0][key] if rows else None
paths = sys.argv[1:]
for p in paths:
    if '{' in p:
        if '{pr}' in p: p = p.replace('{pr}', str(first('/api/prs?status=')))
        if '{inv}' in p: p = p.replace('{inv}', str(first('/api/invoices?status=')))
        if '{wo}' in p: p = p.replace('{wo}', str(first('/api/workorders?status=done')))
        if '{st}' in p: p = p.replace('{st}', str(first('/api/stocktakes')))
        if '{unit}' in p: p = p.replace('{unit}', str(first('/api/units?kind=part')))
        if '{tire}' in p: p = p.replace('{tire}', str(first('/api/units?kind=tire')))
        if '{v}' in p: p = p.replace('{v}', str(first('/api/vouchers?type=OUT')))
        if '{m}' in p: p = p.replace('{m}', str(first('/api/machines')))
        if '{item}' in p: p = p.replace('{item}', str(first('/api/items')))
    print('##', p); print(shape(call('GET', p)))
