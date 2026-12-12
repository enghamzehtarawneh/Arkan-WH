# -*- coding: utf-8 -*-
"""Warehouse Management System — one-click updater (run it with UPDATE-Windows.bat).

Put the new version zip (ArkanWarehouse-vX.Y.Z.zip) in the system folder (or leave it in Downloads),
then run UPDATE-Windows.bat.

What it does, in order:
  1. Finds the newest update zip and checks that it is complete and not damaged.
  2. Stops the running system (asks first).
  3. Takes a verified backup of the database (+ a full Excel copy) with the CURRENT program,
     in data/backups — it also shows in Settings > Backups.
  4. Unpacks the new program into a staging folder and checks that it loads.
  5. Keeps the current program as _previous/ArkanWarehouse-vX.Y.Z.zip (to go back later if needed).
  6. Replaces the program files. The data folder and config.ini are NEVER touched.
  7. A failure while replacing puts the previous program back automatically.
  8. The training copy next to the system (folder <system folder>-Training, mode = training) can be
     updated with the same file right after (asked here; an option on the Settings page).
The database upgrades itself (new fields only, nothing removed) when the new version starts.
"""
import configparser
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

def _arg(name):
    a = sys.argv
    return a[a.index(name) + 1] if name in a and a.index(name) + 1 < len(a) else ''


# --base: update another installation folder with THIS (newest) updater — used for the training copy
BASE = os.path.abspath(_arg('--base') or os.path.dirname(os.path.abspath(__file__)))
PREV_DIR = os.path.join(BASE, '_previous')
TMP_DIR = os.path.join(BASE, '_update_tmp')
NEVER_TOUCH = {'data', 'config.ini', '_previous', '_update_tmp'}
REQUIRED = ('server.py', 'app/config.py', 'app/web.py', 'app/db.py', 'static/index.html', 'static/js/core.js')
ZIP_PREFIX = 'arkanwarehouse'          # update zips looked for in Downloads
KEEP_ZIPS = 4                          # program versions kept in _previous (as zips)
IS_WIN = os.name == 'nt'
TRAINING_SUFFIX = '-Training'          # the training copy: a full separate copy in a sibling folder


FROM_SERVER = '--from-server' in sys.argv  # started by the system itself (Settings > System update): no questions
ZIP_ARG = _arg('--zip')                    # the exact update file (only with --from-server)
STATUS_PATH = _arg('--status')             # JSON progress file the system shows after it restarts
CLOSE_PID = _arg('--close-pid')            # Windows console mode: the START-Windows window to close before replacing files
AUTO_YES = '--yes' in sys.argv or FROM_SERVER
WITH_TRAINING = '--with-training' in sys.argv   # Settings option: also update the training copy after the system
RESTART = '--restart' in sys.argv               # start the system again when done (training copy run)
SELF_TASK = 'ARKAN WMS Update'             # one-shot task the system creates to run this updater as SYSTEM (service mode)


class UpdateError(Exception):
    pass


def say(msg=''):
    try:
        print(msg, flush=True)
    except Exception:
        pass


def write_status(**kw):
    """--from-server: progress for the system's Settings page (state: running / done / failed)"""
    if not STATUS_PATH:
        return
    try:
        try:
            with open(STATUS_PATH, encoding='utf-8') as f:
                st = json.load(f)
        except (OSError, ValueError):
            st = {}
        st.update(kw, updated=time.strftime('%Y-%m-%d %H:%M:%S'))
        with open(STATUS_PATH + '.tmp', 'w', encoding='utf-8') as f:
            json.dump(st, f, ensure_ascii=False)
        os.replace(STATUS_PATH + '.tmp', STATUS_PATH)
    except OSError:
        pass


def wait_port(addr, busy, seconds):
    for _ in range(int(seconds * 2)):
        if port_busy(addr) == busy:
            return True
        time.sleep(0.5)
    return port_busy(addr) == busy


def restart_system(service):
    """--from-server: the system stopped itself for the update — start it again (new or old version)"""
    if service:
        task_run()
    elif IS_WIN:
        subprocess.Popen(['cmd', '/c', 'start', '', os.path.join(BASE, 'START-Windows.bat'), '--no-browser'], cwd=BASE,
                         creationflags=getattr(subprocess, 'CREATE_NEW_CONSOLE', 0))
    else:
        subprocess.Popen([sys.executable, os.path.join(BASE, 'server.py'), '--no-browser'], cwd=BASE, start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def ask(question, default=True):
    if AUTO_YES:
        say('%s -> %s (auto)' % (question, 'yes' if default else 'no'))
        return default
    try:
        a = input(question + (' [Y/n] ' if default else ' [y/N] ')).strip().lower()
    except EOFError:
        return default
    return default if not a else a in ('y', 'yes')


def disable_quick_edit():
    # Windows: a click inside the console window pauses the program (QuickEdit) — turn it off for this window
    if not IS_WIN:
        return
    try:
        import ctypes
        k = ctypes.windll.kernel32
        h = k.GetStdHandle(-10)
        mode = ctypes.c_uint32()
        if k.GetConsoleMode(h, ctypes.byref(mode)):
            k.SetConsoleMode(h, (mode.value & ~0x0040) | 0x0080)
    except Exception:
        pass


# ---------------------------------------------------------------- versions & the running system
def read_version(text):
    m = re.search(r"VERSION\s*=\s*'([^']+)'", text)
    return m.group(1) if m else '0'


def vkey(v):
    return tuple(int(x) if x.isdigit() else 0 for x in re.split(r'[.\-]', v or '0'))


def current_version():
    try:
        with open(os.path.join(BASE, 'app', 'config.py'), encoding='utf-8') as f:
            return read_version(f.read())
    except OSError:
        return '0'


def read_ini(base=None):
    ini = configparser.ConfigParser()
    try:
        ini.read(os.path.join(base or BASE, 'config.ini'), encoding='utf-8-sig')
    except Exception:
        pass
    return ini


def is_training(base=None):
    return read_ini(base).get('server', 'mode', fallback='').strip().lower() == 'training'


def training_dir(base=None):
    """The training copy of this system ('' if none): <folder>-Training with mode = training in its config.ini"""
    base = os.path.abspath(base or BASE)
    if is_training(base):
        return ''
    t = base.rstrip('\\/') + TRAINING_SUFFIX
    return t if os.path.isfile(os.path.join(t, 'server.py')) and is_training(t) else ''


def server_addr():
    ini = read_ini()
    host = (os.environ.get('WMS_HOST') or ini.get('server', 'host', fallback='0.0.0.0')).strip()
    try:
        port = int(os.environ.get('WMS_PORT') or ini.get('server', 'port', fallback='8080'))
    except ValueError:
        port = 8080
    return ('127.0.0.1' if host in ('', '0.0.0.0', '::', 'localhost') else host), port


def port_busy(addr):
    s = socket.socket()
    s.settimeout(1)
    try:
        return s.connect_ex(addr) == 0
    finally:
        s.close()


def is_our_system(addr):
    try:
        with urllib.request.urlopen('http://%s:%d/api/status' % addr, timeout=3) as r:
            return 'version' in json.loads(r.read().decode('utf-8'))
    except Exception:
        return False


def run_text(cmd, timeout=30):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, errors='replace', timeout=timeout).stdout or ''
    except Exception:
        return ''


def listening_pids(netstat_text, port):
    """PIDs listening on the port, from `netstat -ano -p TCP` output (the state column may be translated)."""
    pids = set()
    for line in netstat_text.splitlines():
        parts = line.split()
        if (len(parts) >= 4 and parts[0].upper() == 'TCP' and parts[1].endswith(':%d' % port)
                and parts[2] in ('0.0.0.0:0', '[::]:0', '*:*') and parts[-1].isdigit() and parts[-1] != '0'):
            pids.add(int(parts[-1]))
    return sorted(pids)


def console_to_close(chain_text):
    """From 'pid|name|command line' lines (the server process first, then its parents), find the black window
    running START-Windows.bat. It is closed too, so it does not go on reading a batch file that gets replaced."""
    found = None
    for line in chain_text.splitlines():
        bits = line.strip().split('|', 2)
        if len(bits) == 3 and bits[0].isdigit() and bits[1].lower() == 'cmd.exe' and 'start-windows' in bits[2].lower():
            found = int(bits[0])
    return found


PS_CHAIN = ("$id = %d; for ($i = 0; $i -lt 6 -and $id -gt 0; $i++) { $p = $null; "
            "try { $p = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $id) -ErrorAction Stop } "
            "catch { $p = Get-WmiObject Win32_Process -Filter ('ProcessId=' + $id) }; "
            "if (-not $p) { break }; '{0}|{1}|{2}' -f $p.ProcessId, $p.Name, $p.CommandLine; "
            "$id = [int]$p.ParentProcessId }")


def stop_system(addr):
    """Windows only, and only after is_our_system() confirmed the port belongs to this system."""
    if not IS_WIN:
        return False
    for pid in listening_pids(run_text(['netstat', '-ano', '-p', 'TCP']), addr[1]):
        chain = run_text(['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
                          '-Command', PS_CHAIN % pid])
        for target in [console_to_close(chain), pid]:
            if target:
                subprocess.run(['taskkill', '/PID', str(target), '/T', '/F'], capture_output=True)
    for _ in range(40):
        if not port_busy(addr):
            return True
        time.sleep(0.5)
    return False


# created by the Windows setup wizard (runs the server as SYSTEM at start-up); the training copy has its own
TASK = 'ARKAN WMS Training' if is_training() else 'ARKAN WMS'


def task_exists():
    return IS_WIN and TASK in run_text(['schtasks', '/Query', '/TN', TASK])


def task_end():
    run_text(['schtasks', '/End', '/TN', TASK])


def task_run():
    run_text(['schtasks', '/Run', '/TN', TASK])


# ---------------------------------------------------------------- update files
def inspect_zip(path):
    try:
        z = zipfile.ZipFile(path)
    except Exception:
        return None
    with z:
        names = set(z.namelist())
        roots = sorted({n.split('/')[0] + '/' for n in names if '/' in n}) + ['']
        for root in roots:
            if all(root + r in names for r in REQUIRED):
                ver = read_version(z.read(root + 'app/config.py').decode('utf-8', 'replace'))
                return {'path': path, 'name': os.path.basename(path), 'root': root, 'version': ver,
                        'inside': os.path.dirname(os.path.abspath(path)) == BASE}
    return None


def find_updates():
    paths = [os.path.join(BASE, f) for f in sorted(os.listdir(BASE)) if f.lower().endswith('.zip')]
    downloads = os.path.join(os.path.expanduser('~'), 'Downloads')
    if os.path.isdir(downloads):
        paths += [os.path.join(downloads, f) for f in sorted(os.listdir(downloads))
                  if f.lower().endswith('.zip') and f.lower().startswith(ZIP_PREFIX)]
    found = [i for i in (inspect_zip(p) for p in paths) if i]
    found.sort(key=lambda x: vkey(x['version']), reverse=True)   # stable: the system folder wins a tie
    return found


def backup_database():
    """Backup with the CURRENT program (its own verified backup routine), in a separate process."""
    code = ('import json, os, sys; sys.path.insert(0, %r)\n'
            'from app import backup, config, db\n'
            'if not os.path.exists(config.DB_PATH):\n    print(json.dumps({"none": True}))\n'
            'else:\n    db.init(); print(json.dumps(backup.make_backup("before-update", excel=True)))' % BASE)
    p = subprocess.run([sys.executable, '-c', code], cwd=BASE, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise UpdateError('The backup failed:\n' + (p.stderr or p.stdout)[-1500:])
    try:
        return json.loads(p.stdout.strip().splitlines()[-1])
    except Exception:
        raise UpdateError('The backup failed:\n' + p.stdout[-800:])


def program_items(folder):
    return [n for n in os.listdir(folder)
            if n not in NEVER_TOUCH and n != '__pycache__' and not n.lower().endswith('.zip')]


def retry(fn, *args):
    """Windows: an antivirus or Explorer can hold a file for a moment — try again before failing."""
    for attempt in range(8):
        try:
            return fn(*args)
        except PermissionError:
            if attempt == 7:
                raise
            time.sleep(0.75)


def _force(func, path, _exc):
    os.chmod(path, stat.S_IWRITE)
    func(path)


RM_KW = {'onexc': _force} if sys.version_info >= (3, 12) else {'onerror': _force}


def remove_path(p):
    def go():
        if os.path.isdir(p) and not os.path.islink(p):
            shutil.rmtree(p, **RM_KW)
        elif os.path.lexists(p):
            try:
                os.remove(p)
            except PermissionError:
                os.chmod(p, stat.S_IWRITE)
                os.remove(p)
    retry(go)


def copy_item(src, dst):
    if os.path.isdir(src):
        retry(lambda: shutil.copytree(src, dst, dirs_exist_ok=True, ignore=shutil.ignore_patterns('__pycache__')))
    else:
        retry(shutil.copy2, src, dst)


def keep_previous(version, stamp):
    dest = os.path.join(PREV_DIR, 'v%s-%s' % (version, stamp))
    os.makedirs(dest)
    for name in program_items(BASE):
        copy_item(os.path.join(BASE, name), os.path.join(dest, name))
    return dest


def zip_name(version):
    return 'ArkanWarehouse-v%s.zip' % version


def zip_program(folder, version):
    """The kept program as an update zip: put it back in the system folder + UPDATE-Windows.bat = go back."""
    dest = os.path.join(PREV_DIR, zip_name(version))
    part = dest + '.part'
    try:
        with zipfile.ZipFile(part, 'w', zipfile.ZIP_DEFLATED) as z:
            for dp, dirs, files in os.walk(folder):
                dirs[:] = sorted(d for d in dirs if d != '__pycache__')
                for f in sorted(files):
                    full = os.path.join(dp, f)
                    z.write(full, 'ArkanWarehouse/' + os.path.relpath(full, folder).replace(os.sep, '/'))
        os.replace(part, dest)
    finally:
        if os.path.exists(part):
            os.remove(part)
    return dest


def prune_previous():
    names = os.listdir(PREV_DIR)
    zips = [n for n in names if re.match(r'(?i)^arkanwarehouse-v[\d.\-]+\.zip$', n)]
    zips.sort(key=lambda n: vkey(n[16:-4]), reverse=True)
    for f in zips[KEEP_ZIPS:]:
        try:
            os.remove(os.path.join(PREV_DIR, f))
        except OSError:
            pass
    dirs = sorted([n for n in names if os.path.isdir(os.path.join(PREV_DIR, n))],
                  key=lambda n: os.path.getmtime(os.path.join(PREV_DIR, n)), reverse=True)
    for d in dirs[2:]:                     # copies left by an update that could not finish
        shutil.rmtree(os.path.join(PREV_DIR, d), ignore_errors=True)


def stage(info):
    remove_path(TMP_DIR)
    os.makedirs(TMP_DIR)
    root = info['root']
    tmp_abs = os.path.abspath(TMP_DIR) + os.sep
    with zipfile.ZipFile(info['path']) as z:
        bad = z.testzip()
        if bad:
            raise UpdateError('The update file is damaged (%s). Download it again.' % bad)
        for m in z.infolist():
            if not m.filename.startswith(root):
                continue
            rel = m.filename[len(root):]
            first = rel.split('/')[0]
            if (not rel or first in ('data', '_previous', '_update_tmp') or first.lower().endswith('.zip')
                    or '__pycache__' in rel.split('/')):
                continue
            if first == 'config.ini' and os.path.exists(os.path.join(BASE, 'config.ini')):
                continue                                   # keep this computer's settings
            target = os.path.abspath(os.path.join(TMP_DIR, rel))
            if not target.startswith(tmp_abs):
                continue                                   # ignore unsafe paths
            if m.is_dir():
                os.makedirs(target, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with z.open(m) as src, open(target, 'wb') as dst:
                shutil.copyfileobj(src, dst)
    for r in REQUIRED:
        if not os.path.isfile(os.path.join(TMP_DIR, r)):
            raise UpdateError('The update file is incomplete (missing %s).' % r)
    verify_signature(TMP_DIR)


DEV_FLAG = 'DEV-ALLOW-UNSIGNED'     # a file with this name in the program folder = development copy that accepts unsigned updates


def verify_signature(folder):
    """A signed installation accepts only updates signed with the developer's key (the key of the INSTALLED version)."""
    if not os.path.isfile(os.path.join(BASE, 'MANIFEST.json')) and os.path.isfile(os.path.join(BASE, DEV_FLAG)):
        return                                             # development copy (explicit flag file): no signature policy
    if BASE not in sys.path:
        sys.path.insert(0, BASE)
    from app import guard
    ok, info = guard.verify_folder(folder, guard.PUBLIC_KEY)
    if not ok:
        raise UpdateError('This update is NOT signed by the developer (%s). It was refused to protect the system.' % info)


def check_loads(folder):
    """The new program must load cleanly before it replaces the current one."""
    scratch = tempfile.mkdtemp(prefix='wms_upd_check_')
    env = dict(os.environ, WMS_DATA=scratch, PYTHONDONTWRITEBYTECODE='1')
    code = ('import sys; sys.path.insert(0, %r); import app.web, app.core, app.reports, app.units, app.backup; '
            'print("ok")' % folder)
    p = subprocess.run([sys.executable, '-c', code], cwd=folder, env=env, capture_output=True, text=True, errors='replace')
    shutil.rmtree(scratch, ignore_errors=True)
    if p.returncode != 0 or 'ok' not in p.stdout:
        raise UpdateError('The new version does not load on this computer:\n' + (p.stderr or p.stdout)[-1500:])


SWAPPED = []                           # names replaced so far (a rollback also removes the new-only ones)


def swap_in(folder):
    for name in sorted(os.listdir(folder)):
        dst = os.path.join(BASE, name)
        if name in ('data', '_previous', '_update_tmp') or (name == 'config.ini' and os.path.exists(dst)):
            continue
        SWAPPED.append(name)
        remove_path(dst)
        retry(shutil.move, os.path.join(folder, name), dst)


def restore_previous(prev):
    for name in SWAPPED:
        if name not in NEVER_TOUCH and not os.path.exists(os.path.join(prev, name)):
            remove_path(os.path.join(BASE, name))
    for name in os.listdir(prev):
        dst = os.path.join(BASE, name)
        remove_path(dst)
        copy_item(os.path.join(prev, name), dst)


# ---------------------------------------------------------------- main
def main():
    disable_quick_edit()
    say('=' * 64)
    say('  Warehouse Management System - update')
    say('  Folder: %s' % BASE)
    say('=' * 64)
    cur = current_version()
    if ZIP_ARG:
        one = inspect_zip(ZIP_ARG)
        if not one:
            raise UpdateError('The update file is not a valid system update: %s' % ZIP_ARG)
        updates = [one]
    else:
        updates = find_updates()
    if not updates:
        say('')
        say('  No update file found.')
        say('  Put the new version zip (for example ArkanWarehouse-v1.0.1.zip) in this folder:')
        say('  %s' % BASE)
        say('  then run UPDATE-Windows.bat again.')
        return 2
    info = updates[0]
    say('  Installed version : %s' % cur)
    say('  Update file       : %s  (version %s)' % (info['name'], info['version']))
    if not info['inside']:
        say('                      from %s' % os.path.dirname(info['path']))
    if FROM_SERVER and vkey(info['version']) <= vkey(cur):
        raise UpdateError('Version %s is not newer than the installed %s.' % (info['version'], cur))
    write_status(state='running', step='stop', version_from=cur, version_to=info['version'], message='')
    if vkey(info['version']) == vkey(cur):
        if not ask('\n  This version is already installed. Install it again?', default=False):
            return 2
    elif vkey(info['version']) < vkey(cur):
        if not ask('\n  WARNING: this file is OLDER than the installed version. Go back to %s?' % info['version'],
                   default=False):
            return 2
    elif not ask('\n  Update now? The system will stop for about a minute.', default=True):
        return 2

    addr = server_addr()
    service = task_exists()
    if FROM_SERVER:
        if CLOSE_PID.isdigit() and IS_WIN:          # the START-Windows window must not go on reading a replaced .bat
            subprocess.run(['taskkill', '/PID', CLOSE_PID, '/F'], capture_output=True)
        wait_port(addr, False, 60)                  # the system stops itself right after starting this updater
    if service and port_busy(addr):
        say('\n  Stopping the system service ...')
        task_end()
        for _ in range(40):
            if not port_busy(addr):
                break
            time.sleep(0.5)
    if port_busy(addr):
        if not is_our_system(addr):
            raise UpdateError('Port %d is used by another program. Close it, then run the update again.' % addr[1])
        say('\n  The system is running now.')
        if not IS_WIN:
            say('  Close the system window, then run the update again.')
            return 2
        if not ask('  Stop it to continue the update?', default=True):
            return 2
        if not stop_system(addr):
            raise UpdateError('Could not stop the system. Close its black window, then run the update again.')
        say('  System stopped.')

    stamp = time.strftime('%Y%m%d-%H%M%S')
    prev = None
    try:
        write_status(step='backup')
        say('\n[1/4] Backing up the database (verified) ...')
        b = backup_database()
        if b.get('none'):
            say('      No database yet - nothing to back up.')
        else:
            say('      Backup: data/backups/%s' % b.get('name'))
            if b.get('excel'):
                say('      Excel copy: data/backups/excel/%s' % b.get('excel'))
            if b.get('extra'):
                say('      Also copied to the extra backup folder.')
        say('[2/4] Unpacking and checking version %s ...' % info['version'])
        stage(info)
        check_loads(TMP_DIR)
        say('[3/4] Keeping a copy of the current program (version %s) ...' % cur)
        os.makedirs(PREV_DIR, exist_ok=True)
        prev = keep_previous(cur, stamp)
        say('      _previous/%s' % os.path.basename(zip_program(prev, cur)))
    except BaseException as e:
        shutil.rmtree(TMP_DIR, ignore_errors=True)
        if prev:
            shutil.rmtree(prev, ignore_errors=True)
        if isinstance(e, KeyboardInterrupt):
            raise
        if service:
            task_run()
        raise UpdateError('%s\n  Nothing was changed: version %s is still installed.' % (e, cur))

    try:
        write_status(step='install')
        say('[4/4] Installing version %s ...' % info['version'])
        swap_in(TMP_DIR)
    except BaseException as e:
        say('\n  Installing failed - putting the previous version back ...')
        try:
            restore_previous(prev)
            say('  The previous version (%s) is back in place. Your data was not changed.' % cur)
        except Exception as e2:
            say('  Could not put it back automatically (%s).' % e2)
            say('  Copy the contents of %s back into this folder.' % prev)
        shutil.rmtree(TMP_DIR, ignore_errors=True)
        if service:
            task_run()
        raise UpdateError(str(e) or e.__class__.__name__)
    shutil.rmtree(TMP_DIR, ignore_errors=True)
    shutil.rmtree(prev, ignore_errors=True)          # the zip of that version stays in _previous
    try:
        keep = os.path.join(PREV_DIR, zip_name(info['version']))
        if os.path.abspath(info['path']) != os.path.abspath(keep):
            if info['inside']:
                os.replace(info['path'], keep)
            else:
                shutil.copy2(info['path'], keep)
    except OSError:
        pass
    try:
        prune_previous()
    except OSError:
        pass
    say('')
    say('=' * 64)
    say('  Update completed: %s -> %s' % (cur, current_version()))
    if service:
        task_run()
        say('  The system service was started again.')
    say('  The data folder was not touched; the database upgrades itself on start.')
    say('  Developer: log in and approve the new program files')
    say('  (Settings > Program files fingerprint > Approve current files).')
    say('=' * 64)
    global KEPT_ZIP
    KEPT_ZIP = keep if os.path.isfile(keep) else info['path']
    return 0


KEPT_ZIP = ''                          # the update file after a successful update (in _previous) — reused for the training copy


def update_training(zip_path):
    """Same update for the training copy, with this (new) updater: stops it, backs up its demo data, replaces, restarts.
    Returns (state, message): state = done / skipped / failed / none."""
    tdir = training_dir()
    if not tdir or not zip_path or not os.path.isfile(zip_path):
        return 'none', ''
    say('')
    say('  Updating the training copy: %s' % tdir)
    try:
        env = {k: v for k, v in os.environ.items() if k not in ('WMS_PORT', 'WMS_HOST', 'WMS_DATA', 'WMS_MODE')}   # its own config.ini
        p = subprocess.run([sys.executable, os.path.abspath(__file__), '--base', tdir, '--zip', zip_path, '--yes', '--restart'],
                           cwd=tdir, env=env, capture_output=True, text=True, errors='replace', timeout=900)
    except Exception as e:
        return 'failed', str(e)
    out = (p.stdout or '') + (p.stderr or '')
    for line in out.strip().splitlines()[-6:]:
        say('    ' + line)
    if p.returncode == 0:
        return 'done', ''
    if p.returncode == 2:
        return 'skipped', 'already up to date'
    return 'failed', out.strip().splitlines()[-1][-300:] if out.strip() else 'code %d' % p.returncode


def finish_from_server(code, error):
    """--from-server: whatever happened, the system must be running again, and the Settings page must know the result"""
    addr = server_addr()
    service = task_exists()
    if not wait_port(addr, True, 20 if service else 3):
        restart_system(service)
        wait_port(addr, True, 60)
    write_status(state='done' if code == 0 else 'failed', step='', version_now=current_version(), message=error or '',
                 running=port_busy(addr))
    if FROM_SERVER and code == 0 and WITH_TRAINING:
        write_status(training='running')
        st, msg = update_training(KEPT_ZIP)
        write_status(training=st, training_message=msg)
    if IS_WIN and FROM_SERVER:
        run_text(['schtasks', '/Delete', '/TN', SELF_TASK, '/F'])


if __name__ == '__main__':
    err = ''
    try:
        code = main()
    except UpdateError as e:
        err = str(e)
        say('\n  ERROR: %s' % e)
        code = 1
    except KeyboardInterrupt:
        err = 'Cancelled.'
        say('\n  Cancelled.')
        code = 2
    except Exception as e:
        err = '%s: %s' % (e.__class__.__name__, e)
        say('\n  ERROR: %s' % err)
        code = 1
    if FROM_SERVER or RESTART:
        finish_from_server(code, err)
    elif code == 0 and training_dir() and ask('\n  Also update the training copy (%s)?' % training_dir(), default=True):
        update_training(KEPT_ZIP)
    sys.exit(code)
