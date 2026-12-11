import os, sys, tempfile, json, threading, http.cookiejar, urllib.request
os.environ['WMS_DATA'] = tempfile.mkdtemp(); os.environ['WMS_PORT']='8799'
sys.path.insert(0, '/home/claude/wms')
from app import db, web
from http.server import ThreadingHTTPServer
db.init()
srv = ThreadingHTTPServer(('127.0.0.1', 8799), web.Handler); srv.daemon_threads=True
threading.Thread(target=srv.serve_forever, daemon=True).start()
B='http://127.0.0.1:8799'
def cl():
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def call(op, m, p, b=None):
    d = json.dumps(b).encode() if b is not None else None
    r = urllib.request.Request(B+p, data=d, method=m); r.add_header('Content-Type','application/json')
    try: x = op.open(r); return json.loads(x.read())
    except urllib.error.HTTPError as e: return {'_err': e.code}
a=cl()
call(a,'POST','/api/setup',{'company_name':'x','project_name':'y','full_name':'A','username':'dev','password':'dev12345','demo':True})
# all perms except costs_view
meta = call(a,'GET','/api/meta')
perms = [p for g in meta.get('perm_groups',[]) for p in [x[0] if isinstance(x,list) else x.get('key') for x in g.get('items',g[1] if isinstance(g,list) else [])]] if meta.get('perm_groups') else None
from app import core
perms = [k for k in core.PERMS if k!='costs_view']
r = call(a,'POST','/api/users',{'username':'nocost','full_name':'N','password':'pass12345','role':'custom','perms':perms,'active':1})
u=cl(); print('login', call(u,'POST','/api/login',{'username':'nocost','password':'pass12345'}).get('_err'))
SUS = ('cost','value','price','amount','total')
hits = {}
def walk(o, path, ep):
    if isinstance(o, dict):
        for k,v in o.items():
            if any(s in k for s in SUS) and isinstance(v,(int,float)) and not isinstance(v,bool) and v not in (0,):
                if k not in ('total_hours','total_barrels','total_in','total_out','cost_center'):
                    hits.setdefault(ep,set()).add(k)
            walk(v, path+'.'+k, ep)
    elif isinstance(o, list):
        for x in o[:50]: walk(x, path, ep)
eps = "/api/comp/analysis /api/comp/matrix /api/custody /api/daily-log/rows /api/dashboard /api/get/active /api/get/analysis /api/get/history /api/items /api/machines /api/oils/entries /api/oils/incoming /api/oils/matrix /api/oils/summary /api/oils/forecast /api/pending-invoices /api/pm/due /api/pm/forecast /api/pm/report /api/pm/services /api/prs /api/repaired /api/repairs /api/stocktakes /api/tires/life /api/tires/needs /api/units /api/units/summary /api/vouchers /api/wc /api/wc/repairs".split()
for i in range(1,6): eps += ['/api/units/%d'%i, '/api/machines/%d'%i, '/api/items/%d'%i, '/api/vouchers/%d'%i, '/api/wc/%d'%i]
for ep in eps:
    walk(call(u,'GET',ep), '', ep)
for k,v in hits.items(): print(k, sorted(v))
