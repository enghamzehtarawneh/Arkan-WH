# End-to-end test of updater.py on a real install with data:
# refuse while running -> update from Downloads -> same version -> broken zip -> older zip -> failure while replacing (rollback) -> no zip
import http.cookiejar, importlib.util, json, os, re, shutil, sqlite3, subprocess, sys, tempfile, time, urllib.request, zipfile
SRC = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'wms'))
W = tempfile.mkdtemp(prefix='upd_test_')
INST = os.path.join(W, 'ArkanWarehouse')
HOME = os.path.join(W, 'home'); DL = os.path.join(HOME, 'Downloads'); os.makedirs(DL)
PORT = 8801
ENV = dict(os.environ, WMS_PORT=str(PORT), WMS_HOST='127.0.0.1', HOME=HOME)
FAILS = []
def check(c, m):
    print(('ok   ' if c else 'FAIL ') + m); (None if c else FAILS.append(m))
def rd(p): return open(p, encoding='utf-8').read()
CUR = re.search(r"VERSION = '([^']+)'", rd(os.path.join(SRC, 'app', 'config.py'))).group(1)
def bump(n):
    import re as _re
    m = _re.match(r'^(.*?)(\d+)$', CUR); return m.group(1) + str(int(m.group(2)) + n)   # 1.0.0-20261210 → 1.0.0-20261211
V1, V2, V3 = bump(1), bump(2), bump(3)
print('installed', CUR, '-> updates', V1, V2, V3)

# ---- 0) Windows helpers (pure functions)
sys.path.insert(0, SRC); import updater as U
NETSTAT = """
Active Connections

  Proto  Local Address          Foreign Address        State           PID
  TCP    0.0.0.0:135            0.0.0.0:0              LISTENING       1044
  TCP    0.0.0.0:8080           0.0.0.0:0              LISTENING       5512
  TCP    192.168.1.23:8080      192.168.1.40:51234     ESTABLISHED     5512
  TCP    127.0.0.1:18080        0.0.0.0:0              LISTENING       777
  TCP    0.0.0.0:8080           0.0.0.0:0              EN ESCUCHA      6000
"""
check(U.listening_pids(NETSTAT, 8080) == [5512, 6000], 'netstat parsing (listening only, translated state)')
CHAIN = ('5512|python.exe|"C:\\Python312\\python.exe" server.py\n4100|py.exe|py -3 server.py\n'
         '3900|cmd.exe|C:\\WINDOWS\\system32\\cmd.exe /c ""D:\\ArkanWarehouse\\START-Windows.bat" "\n'
         '2000|explorer.exe|C:\\WINDOWS\\Explorer.EXE\n')
check(U.console_to_close(CHAIN) == 3900, 'finds the START-Windows window to close')
check(U.console_to_close('5512|python.exe|python server.py\n3900|cmd.exe|"C:\\WINDOWS\\system32\\cmd.exe" \n') is None,
      'never closes an unrelated console')
check(U.vkey('1.0.10') > U.vkey('1.0.9') > U.vkey('1.0.0'), 'version ordering')

def copy_program(dst):
    shutil.copytree(SRC, dst, ignore=shutil.ignore_patterns('__pycache__', 'data', '_previous', '_update_tmp', '*.zip'))
def make_zip(version, folder, extra_js=None, broken=False, junk=False, marker=None):
    d = tempfile.mkdtemp(); root = os.path.join(d, 'ArkanWarehouse'); copy_program(root)
    p = os.path.join(root, 'app', 'config.py'); s = rd(p); open(p, 'w', encoding='utf-8').write(re.sub(r"VERSION = '[^']+'", "VERSION = '%s'" % version, s))
    if extra_js: open(os.path.join(root, 'static', 'js', extra_js), 'w').write('// new in %s' % version)
    if marker: open(os.path.join(root, marker), 'w').write(version)
    if broken: open(os.path.join(root, 'app', 'web.py'), 'a').write('\ndef broken(:\n')
    if junk:   # must never reach the real data folder or config.ini
        os.makedirs(os.path.join(root, 'data')); open(os.path.join(root, 'data', 'warehouse.db'), 'w').write('junk')
        open(os.path.join(root, 'config.ini'), 'a').write('\n; FROM THE ZIP\n')
        open(os.path.join(root, 'firewall-allow-LAN.bat'), 'a').write('rem changed in %s\r\n' % version)
    zp = os.path.join(folder, 'ArkanWarehouse-v%s.zip' % version)
    with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED) as z:
        for dp, _, fs in os.walk(root):
            for f in fs:
                full = os.path.join(dp, f); z.write(full, os.path.relpath(full, d))
    shutil.rmtree(d); return zp
def start():
    p = subprocess.Popen([sys.executable, 'server.py', '--no-browser'], cwd=INST, env=ENV, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(80):
        try:
            urllib.request.urlopen('http://127.0.0.1:%d/api/status' % PORT, timeout=1); return p
        except Exception: time.sleep(0.25)
    raise SystemExit('server did not start')
def stop(p):
    p.terminate(); p.wait(10); time.sleep(0.5)
def opener(): return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def api(op, m, path, body=None):
    req = urllib.request.Request('http://127.0.0.1:%d%s' % (PORT, path), data=json.dumps(body).encode() if body is not None else None, method=m)
    req.add_header('Content-Type', 'application/json'); return json.loads(op.open(req).read().decode())
def run_updater():
    r = subprocess.run([sys.executable, 'updater.py', '--yes'], cwd=INST, env=ENV, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr
def ver(): return re.search(r"VERSION = '([^']+)'", rd(os.path.join(INST, 'app', 'config.py'))).group(1)
def vouchers():
    c = sqlite3.connect(os.path.join(INST, 'data', 'warehouse.db')); n = c.execute('select count(*) from vouchers').fetchone()[0]; c.close(); return n

# ---- 1) install the current version with demo data
copy_program(INST)
open(os.path.join(INST, U.DEV_FLAG), 'w').write('dev')   # نسخة تطوير صريحة: تقبل التحديث غير الموقّع
open(os.path.join(INST, 'static', 'js', 'obsolete.js'), 'w').write('// only in the old version')
open(os.path.join(INST, 'my-notes.txt'), 'w').write('user file')
srv = start(); op = opener()
api(op, 'POST', '/api/setup', {'full_name': 'Dev', 'username': 'dev', 'password': 'dev1234567', 'demo': 1})
open(os.path.join(INST, 'config.ini'), 'a').write('\n; user change kept\n')

# ---- 2) refuses while the system runs (non-Windows path)
make_zip(V1, DL, extra_js='new_in_v1.js', junk=True)
rc, out = run_updater()
check(rc == 2 and 'Close the system window' in out and ver() == CUR, 'refuses to update while the system is running')
stop(srv)
n_before = vouchers()

# ---- 3) real update, zip left in Downloads
rc, out = run_updater()
print(out[-1100:])
check(rc == 0, 'updater exit code 0')
check(ver() == V1, 'version is now %s' % V1)
check(os.path.exists(os.path.join(INST, 'static', 'js', 'new_in_v1.js')), 'new files installed')
check(not os.path.exists(os.path.join(INST, 'static', 'js', 'obsolete.js')), 'obsolete program files removed')
check(os.path.exists(os.path.join(INST, 'my-notes.txt')), 'user files in the folder kept')
cfg = rd(os.path.join(INST, 'config.ini'))
check('user change kept' in cfg and 'FROM THE ZIP' not in cfg, 'config.ini kept (zip copy ignored)')
check(vouchers() == n_before and not os.path.exists(os.path.join(INST, 'data', 'data')), 'database untouched by the zip (%d vouchers)' % n_before)
bks = os.listdir(os.path.join(INST, 'data', 'backups'))
check(any(f.endswith('before-update.zip') for f in bks), 'verified backup taken before the update')
check(any(f.endswith('before-update.xlsx') for f in os.listdir(os.path.join(INST, 'data', 'backups', 'excel'))), 'Excel copy taken before the update')
snap = U.inspect_zip(os.path.join(INST, '_previous', 'ArkanWarehouse-v%s.zip' % CUR))
check(snap is not None and snap['version'] == CUR, 'previous version kept as a working zip in _previous')
check(not [d for d in os.listdir(os.path.join(INST, '_previous')) if os.path.isdir(os.path.join(INST, '_previous', d))], 'no temporary program copies left')
check(os.path.exists(os.path.join(INST, '_previous', 'ArkanWarehouse-v%s.zip' % V1)) and os.path.exists(os.path.join(DL, 'ArkanWarehouse-v%s.zip' % V1)),
      'zip from Downloads copied to _previous (Downloads left as is)')
check(not os.path.exists(os.path.join(INST, '_update_tmp')), 'staging folder cleaned')
srv = start(); op2 = opener()
st = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/api/status' % PORT).read().decode())
check(st['version'] == V1 and not st.get('setup_needed'), 'new version runs on the existing data')
api(op2, 'POST', '/api/login', {'username': 'dev', 'password': 'dev1234567'})
check(api(op2, 'GET', '/api/vouchers?limit=1')['count'] == n_before, 'all vouchers visible in the new version')
check(any(b['label'] == 'before-update' for b in api(op2, 'GET', '/api/backups')['backups']), 'pre-update backup listed in Settings')
fp = api(op2, 'GET', '/api/dev/fingerprint')
check({'app/config.py', 'static/js/new_in_v1.js', 'firewall-allow-LAN.bat'} <= set(fp['changed']), 'fingerprint flags the changed program files (incl. root .bat)')
api(op2, 'POST', '/api/dev/fingerprint')
check(api(op2, 'GET', '/api/dev/fingerprint')['changed'] == [], 'developer approval clears the warning')
stop(srv)

# ---- 4) same version again (the Downloads zip) -> declined by default
rc, out = run_updater()
check(rc == 2 and 'already installed' in out, 'same version is not reinstalled by default')

# ---- 5) broken update -> nothing changes
make_zip(V2, INST, broken=True)
n_prev = len(os.listdir(os.path.join(INST, '_previous')))
rc, out = run_updater()
print(out[-400:])
check(rc == 1 and 'does not load' in out and 'Nothing was changed' in out, 'broken update rejected')
check(ver() == V1 and os.path.exists(os.path.join(INST, 'static', 'js', 'new_in_v1.js')), 'installed version untouched after a failed update')
check(len(os.listdir(os.path.join(INST, '_previous'))) == n_prev, 'no extra previous copy left behind')
os.remove(os.path.join(INST, 'ArkanWarehouse-v%s.zip' % V2))

# ---- 6) going back with the zip kept in _previous: declined by default, works when confirmed
os.remove(os.path.join(DL, 'ArkanWarehouse-v%s.zip' % V1))
shutil.move(os.path.join(INST, '_previous', 'ArkanWarehouse-v%s.zip' % CUR), INST)
rc, out = run_updater()
check(rc == 2 and 'OLDER' in out and ver() == V1, 'older version needs an explicit yes')
def load_inproc():
    os.environ.update(WMS_PORT=str(PORT), WMS_HOST='127.0.0.1', HOME=HOME)
    argv = sys.argv; sys.argv = ['updater.py', '--yes']
    spec = importlib.util.spec_from_file_location('upd_inproc', os.path.join(INST, 'updater.py'))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); sys.argv = argv
    return m
G = load_inproc(); G.ask = lambda q, default=True: True
check(G.main() == 0 and ver() == CUR and not os.path.exists(os.path.join(INST, 'static', 'js', 'new_in_v1.js')), 'went back to %s when confirmed' % CUR)
check(vouchers() == n_before and os.path.exists(os.path.join(INST, '_previous', 'ArkanWarehouse-v%s.zip' % V1))
      and os.path.exists(os.path.join(INST, '_previous', 'ArkanWarehouse-v%s.zip' % CUR)), 'data kept; both versions available in _previous')
srv = start(); stop(srv)

# ---- 7) failure in the middle of replacing files -> previous version restored
make_zip(V3, INST, marker='V3_MARKER.txt', extra_js='new_in_v3.js')
U2 = load_inproc()
def failing_swap(folder):
    for name in ('static', 'app', 'server.py', 'V3_MARKER.txt'):
        dst = os.path.join(U2.BASE, name); U2.SWAPPED.append(name); U2.remove_path(dst); shutil.move(os.path.join(folder, name), dst)
    raise OSError('simulated failure while replacing files')
U2.swap_in = failing_swap
try:
    U2.main(); rc, msg = 0, ''
except U2.UpdateError as e:
    rc, msg = 1, str(e)
check(rc == 1 and 'simulated failure' in msg, 'failure while replacing is reported')
check(ver() == CUR and os.path.exists(os.path.join(INST, 'static', 'js', 'core.js'))
      and not os.path.exists(os.path.join(INST, 'static', 'js', 'new_in_v3.js')), 'previous program put back (app + static)')
check(not os.path.exists(os.path.join(INST, 'V3_MARKER.txt')), 'files that only the failed version added are removed')
check(not os.path.exists(os.path.join(INST, '_update_tmp')) and os.path.exists(os.path.join(INST, 'ArkanWarehouse-v%s.zip' % V3)),
      'staging cleaned, update zip left in place')
srv = start(); op3 = opener()
api(op3, 'POST', '/api/login', {'username': 'dev', 'password': 'dev1234567'})
check(json.loads(urllib.request.urlopen('http://127.0.0.1:%d/api/status' % PORT).read().decode())['version'] == CUR
      and api(op3, 'GET', '/api/vouchers?limit=1')['count'] == n_before, 'system runs after the rollback with all data')
stop(srv)
os.remove(os.path.join(INST, 'ArkanWarehouse-v%s.zip' % V3))

# ---- 8) no zip anywhere
rc, out = run_updater()
check(rc == 2 and 'No update file found' in out, 'clear message when no update file exists')

# ---- 9) signed installation: unsigned or tampered updates refused, signed update accepted
# مفتاح تجريبي مؤقت: الاختبار لا يحتاج مفتاح التوقيع الحقيقي إطلاقاً
sys.path.insert(0, SRC)
from app import ed25519 as _ed
_secret = os.urandom(32); _pub = _ed.public_key(_secret).hex()
KEY = os.path.join(W, 'test-only.key'); open(KEY, 'w', encoding='ascii').write(_secret.hex())
SIGN = [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'release-tools', 'sign_release.py')]
_copy_program = copy_program
def copy_program(dst):
    _copy_program(dst)
    g = os.path.join(dst, 'app', 'guard.py')
    src = rd(g); new = re.sub(r"PUBLIC_KEY = bytes\.fromhex\('[0-9a-f]+'\)", "PUBLIC_KEY = bytes.fromhex('%s')" % _pub, src)
    assert new != src, 'PUBLIC_KEY line not found in guard.py'
    open(g, 'w', encoding='utf-8').write(new)
shutil.rmtree(INST); copy_program(INST)
subprocess.run(SIGN + [INST, KEY], check=True, capture_output=True)
def make_signed_zip(version, folder, tamper=False, sign=True, broken=False):
    d = tempfile.mkdtemp(); root = os.path.join(d, 'ArkanWarehouse'); copy_program(root)
    p = os.path.join(root, 'app', 'config.py'); s2 = rd(p); open(p, 'w', encoding='utf-8').write(re.sub(r"VERSION = '[^']+'", "VERSION = '%s'" % version, s2))
    if broken: open(os.path.join(root, 'app', 'web.py'), 'a').write('\ndef broken(:\n')
    if sign:
        subprocess.run(SIGN + [root, KEY], check=True, capture_output=True)
    if tamper:
        open(os.path.join(root, 'app', 'tires.py'), 'a').write('\n# injected\n')
    zp = os.path.join(folder, 'ArkanWarehouse-v%s.zip' % version)
    with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED) as z:
        for dp, _, fs in os.walk(root):
            for f in fs:
                full = os.path.join(dp, f); z.write(full, os.path.relpath(full, d))
    shutil.rmtree(d); return zp
zp = make_signed_zip(V1, INST, sign=False)
os.rename(os.path.join(INST, 'MANIFEST.json'), os.path.join(INST, 'MANIFEST.off'))
rc, out = run_updater()
os.rename(os.path.join(INST, 'MANIFEST.off'), os.path.join(INST, 'MANIFEST.json'))
check(rc != 0 and 'NOT signed' in out and ver() == CUR, 'unsigned install WITHOUT the dev flag refuses an unsigned update (no fail-open)')
os.remove(zp)
zp = make_signed_zip(V1, INST, sign=False)
rc, out = run_updater()
check(rc != 0 and 'NOT signed' in out and ver() == CUR, 'signed install refuses an unsigned update')
os.remove(zp)
zp = make_signed_zip(V1, INST, tamper=True)
rc, out = run_updater()
check(rc != 0 and 'NOT signed' in out and ver() == CUR, 'signed install refuses a tampered signed update')
os.remove(zp)
make_signed_zip(V1, INST)
rc, out = run_updater()
check(rc == 0 and ver() == V1, 'signed update installed')
sys.path.insert(0, INST)
srv = start(); stop(srv)
os.remove(os.path.join(INST, 'app', 'units.py')); open(os.path.join(INST, 'static', 'js', 'core.js'), 'a').write('// tampered')
srv = start(); op9 = opener()
st9 = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/api/status' % PORT).read().decode())
stop(srv)
check(os.path.exists(os.path.join(INST, 'app', 'units.py')) and not rd(os.path.join(INST, 'static', 'js', 'core.js')).endswith('// tampered'),
      'deleted and modified program files restored automatically at start')

# ---- 10) update from inside the system (Settings > System update): upload a signed zip, the system restarts on it
import base64
def post_raw(op, path, body):
    req = urllib.request.Request('http://127.0.0.1:%d%s' % (PORT, path), data=json.dumps(body).encode(), method='POST')
    req.add_header('Content-Type', 'application/json')
    try:
        r = op.open(req); return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())
def kill_servers_in(folder):
    for pid in os.listdir('/proc'):
        if not pid.isdigit(): continue
        try:
            if 'server.py' in open('/proc/%s/cmdline' % pid, 'rb').read().decode(errors='replace') and os.path.realpath('/proc/%s/cwd' % pid) == os.path.realpath(folder):
                os.kill(int(pid), 9)
        except OSError: pass
ZD = os.path.join(W, 'zips'); os.makedirs(ZD)
def b64(p): return base64.b64encode(open(p, 'rb').read()).decode()
srv = start(); op10 = opener()
api(op10, 'POST', '/api/setup', {'full_name': 'Dev', 'username': 'dev', 'password': 'dev1234567', 'demo': 1})   # section 9 reinstalled: fresh data
good = make_signed_zip(V2, ZD)
st, r = post_raw(op10, '/api/system/update', {'filename': 'x.zip', 'data': b64(good), 'password': 'wrong-password'})
check(st == 400 and 'كلمة المرور' in r['error'], 'self-update: wrong password refused')
st, r = post_raw(op10, '/api/system/update', {'filename': 'x.zip', 'data': b64(make_signed_zip(V3, ZD, sign=False)), 'password': 'dev1234567'})
check(st == 400 and 'رُفض التحديث' in r['error'], 'self-update: unsigned zip refused before anything changes')
st, r = post_raw(op10, '/api/system/update', {'filename': 'x.zip', 'data': b64(make_signed_zip(V3, ZD, tamper=True)), 'password': 'dev1234567'})
check(st == 400 and 'رُفض التحديث' in r['error'], 'self-update: tampered signed zip refused')
st, r = post_raw(op10, '/api/system/update', {'filename': 'x.zip', 'data': b64(make_signed_zip(V1, ZD)), 'password': 'dev1234567'})
check(st == 400 and 'ليس أحدث' in r['error'], 'self-update: same/older version refused (no downgrade from the browser)')
check(ver() == V1 and not [f for f in os.listdir(INST) if f.endswith('.zip')], 'self-update: refused files leave nothing in the program folder')
n10 = len(os.listdir(os.path.join(INST, 'data', 'backups')))
st, r = post_raw(op10, '/api/system/update', {'filename': os.path.basename(good), 'data': b64(good), 'password': 'dev1234567'})
check(st == 200 and r.get('version') == V2, 'self-update: signed newer zip accepted (%s)' % r)
srv.wait(15)
check(srv.returncode == 0, 'self-update: the old server stopped itself')
newv = None
for _ in range(240):
    try:
        newv = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/api/status' % PORT, timeout=1).read().decode())['version']
        if newv == V2 and json.load(open(os.path.join(INST, 'data', 'update-status.json'), encoding='utf-8')).get('state') == 'done': break
    except Exception: pass
    time.sleep(0.5)
check(newv == V2 and ver() == V2, 'self-update: the system came back by itself on %s' % V2)
stj = json.load(open(os.path.join(INST, 'data', 'update-status.json'), encoding='utf-8'))
check(stj.get('state') == 'done' and stj.get('version_now') == V2 and stj.get('running'), 'self-update: status file says done (%s)' % stj.get('state'))
check(len(os.listdir(os.path.join(INST, 'data', 'backups'))) > n10, 'self-update: a backup was taken before replacing files')
check(os.path.exists(os.path.join(INST, '_previous', 'ArkanWarehouse-v%s.zip' % V1)), 'self-update: previous version kept in _previous')
op10b = opener(); api(op10b, 'POST', '/api/login', {'username': 'dev', 'password': 'dev1234567'})
check(api(op10b, 'GET', '/api/system/update')['last']['state'] == 'done', 'self-update: Settings page sees the result after the restart')
# a signed update that cannot load: rolled back, the system comes back on the previous version, the page shows the failure
bad = make_signed_zip(V3, ZD, broken=True)
st, r = post_raw(op10b, '/api/system/update', {'filename': 'bad.zip', 'data': b64(bad), 'password': 'dev1234567'})
check(st == 200, 'self-update: broken-but-signed zip passes the signature check (%s)' % r)
time.sleep(3)
back = None
for _ in range(240):
    try:
        back = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/api/status' % PORT, timeout=1).read().decode())['version']
        stj = json.load(open(os.path.join(INST, 'data', 'update-status.json'), encoding='utf-8'))
        if back and stj.get('state') == 'failed': break
    except Exception: pass
    time.sleep(0.5)
check(back == V2 and ver() == V2 and stj.get('state') == 'failed' and stj.get('running'), 'self-update: failed update -> previous version running again, status failed')

# ---- 11) the training copy next to the system (<folder>-Training, mode = training): updated with the same file
TRAIN = INST + '-Training'; TPORT = PORT + 1
shutil.copytree(INST, TRAIN, ignore=shutil.ignore_patterns('__pycache__', 'data', '_previous', '_update_tmp', '*.zip', 'config.ini'))
open(os.path.join(TRAIN, 'config.ini'), 'w', encoding='utf-8').write('[server]\nmode = training\nhost = 127.0.0.1\nport = %d\nopen_browser = no\ndata_dir =\n' % TPORT)
os.makedirs(os.path.join(TRAIN, 'data')); open(os.path.join(TRAIN, 'data', 'keep.txt'), 'w').write('demo data')
def tver(): return re.search(r"VERSION = '([^']+)'", rd(os.path.join(TRAIN, 'app', 'config.py'))).group(1)
check(U.training_dir(INST) == TRAIN and U.training_dir(TRAIN) == '', 'training copy found next to the system (and not from itself)')
check(api(op10b, 'GET', '/api/system/update')['training_copy'] == TRAIN, 'Settings shows the training copy')
V4 = bump(4); good4 = make_signed_zip(V4, ZD)
st, r = post_raw(op10b, '/api/system/update', {'filename': os.path.basename(good4), 'data': b64(good4), 'password': 'dev1234567', 'with_training': True})
check(st == 200 and r.get('version') == V4, 'self-update with the training option accepted')
stj = {}
for _ in range(360):
    try:
        stj = json.load(open(os.path.join(INST, 'data', 'update-status.json'), encoding='utf-8'))
        if stj.get('training') in ('done', 'failed', 'skipped', 'none'): break
    except Exception: pass
    time.sleep(0.5)
print('training step:', stj.get('training'), stj.get('training_message', ''))
check(ver() == V4 and stj.get('state') == 'done', 'system updated to %s' % V4)
check(stj.get('training') == 'done' and tver() == V4, 'training copy updated with the same file (%s)' % tver())
check('mode = training' in rd(os.path.join(TRAIN, 'config.ini')) and rd(os.path.join(TRAIN, 'data', 'keep.txt')) == 'demo data',
      'training copy keeps its own config.ini and data')
tv = None
for _ in range(60):
    try:
        tv = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/api/status' % TPORT, timeout=1).read().decode()); break
    except Exception: time.sleep(0.5)
check(tv and tv.get('version') == V4 and tv.get('training'), 'training copy started again on its own port in training mode')
kill_servers_in(TRAIN)
kill_servers_in(INST)

print('\nALL PASSED' if not FAILS else '\n%d FAILED: %s' % (len(FAILS), FAILS))
shutil.rmtree(W, ignore_errors=True); shutil.rmtree(INST + '-Training', ignore_errors=True)
