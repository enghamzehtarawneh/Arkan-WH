# -*- coding: utf-8 -*-
"""حماية ملفات البرنامج بتوقيع المبرمج

- كل إصدار رسمي فيه MANIFEST.json (بصمة SHA-256 لكل ملف) و MANIFEST.sig (توقيع Ed25519 بمفتاح المبرمج الخاص).
- عند التشغيل: يُتحقق من التوقيع بالمفتاح العام المضمّن هنا، ثم من كل ملف.
  الملف المحذوف أو المعدّل يُسترجع تلقائياً من نسخة محمية من الإصدار الموقّع داخل مجلد البيانات.
- التحديث يُقبل فقط إذا كان موقّعاً بنفس المفتاح.
- نسخة التطوير (بدون MANIFEST) لا تُفحص.
هذا الملف لا يستورد أي جزء آخر من النظام، ليعمل قبل تحميل أي ملف قد يكون معدّلاً."""
import hashlib
import json
import os
import zipfile

from . import ed25519

PUBLIC_KEY = bytes.fromhex('7c296abccd5ad66a54045ad5c9d60a2997213477f4726ba519e7de5e6fad5bf2')
EXCLUDE_TOP = {'data', '_previous', '_update_tmp', 'config.ini', 'MANIFEST.json', 'MANIFEST.sig', 'python', 'installer', 'install-info.txt'}
STATE = {'signed': False, 'valid': None, 'restored': [], 'unrestorable': [], 'extra': [], 'message': ''}


def program_files(base):
    out = []
    for root, dirs, files in os.walk(base):
        rel_root = os.path.relpath(root, base).replace('\\', '/')
        top = rel_root.split('/')[0]
        if rel_root != '.' and (top in EXCLUDE_TOP or top.startswith('.')):
            dirs[:] = []
            continue
        dirs[:] = [x for x in dirs if x != '__pycache__' and not (rel_root == '.' and (x in EXCLUDE_TOP or x.startswith('.')))]
        for f in files:
            rel = f if rel_root == '.' else rel_root + '/' + f
            if rel_root == '.' and (f in EXCLUDE_TOP or f.lower().endswith('.zip') or f.startswith('.')):
                continue
            if f.endswith(('.pyc', '.pyo')):
                continue
            out.append(rel)
    return sorted(out)


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def build_manifest(base, version):
    return {'version': version, 'files': {rel: sha(os.path.join(base, rel)) for rel in program_files(base)}}


def manifest_bytes(m):
    return json.dumps(m, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def verify_manifest_data(raw, sig_hex, key=None):
    try:
        m = json.loads(raw.decode('utf-8'))
        ok = ed25519.verify(key or PUBLIC_KEY, manifest_bytes(m), bytes.fromhex(sig_hex.strip()))
        return m if ok else None
    except Exception:
        return None


def load_manifest(base, key=None):
    mp, sp = os.path.join(base, 'MANIFEST.json'), os.path.join(base, 'MANIFEST.sig')
    if not os.path.isfile(mp):
        return 'none', None
    try:
        raw = open(mp, 'rb').read()
        sig = open(sp, encoding='ascii').read() if os.path.isfile(sp) else ''
    except OSError:
        return 'bad', None
    m = verify_manifest_data(raw, sig, key)
    return ('ok', m) if m else ('bad', None)


def _vault(data_dir):
    return os.path.join(data_dir, '.program')


def _vault_zip(data_dir, version):
    return os.path.join(_vault(data_dir), 'release-%s.zip' % version)


def _write_vault(base, data_dir, m):
    os.makedirs(_vault(data_dir), exist_ok=True)
    dst = _vault_zip(data_dir, m['version'])
    if os.path.isfile(dst):
        return
    tmp = dst + '.part'
    with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as z:
        for rel in m['files']:
            z.write(os.path.join(base, rel), rel)
        z.write(os.path.join(base, 'MANIFEST.json'), 'MANIFEST.json')
        z.write(os.path.join(base, 'MANIFEST.sig'), 'MANIFEST.sig')
    os.replace(tmp, dst)


def check_and_repair(base, data_dir):
    """يُستدعى أول التشغيل. يعيد STATE"""
    status, m = load_manifest(base)
    if status == 'none':
        STATE.update(signed=False, valid=None, message='')
        return STATE
    STATE['signed'] = True
    if status == 'bad':
        STATE.update(valid=False, message='توقيع ملفات البرنامج غير صالح — قد تكون ملفات الإصدار عُدّلت. أعد تثبيت إصدار رسمي.')
        return STATE
    bad = [rel for rel, h in m['files'].items() if not os.path.isfile(os.path.join(base, rel)) or sha(os.path.join(base, rel)) != h]
    STATE['extra'] = [rel for rel in program_files(base) if rel not in m['files'] and rel.endswith(('.py', '.js', '.html', '.css', '.bat'))]
    if not bad:
        STATE.update(valid=True, message='')
        try:
            _write_vault(base, data_dir, m)
        except OSError:
            pass
        return STATE
    vz = _vault_zip(data_dir, m['version'])
    restored, fail = [], []
    if os.path.isfile(vz):
        try:
            with zipfile.ZipFile(vz) as z:
                vm = verify_manifest_data(z.read('MANIFEST.json'), z.read('MANIFEST.sig').decode('ascii'))
                for rel in bad:
                    try:
                        data = z.read(rel)
                        if not vm or hashlib.sha256(data).hexdigest() != m['files'][rel]:
                            raise ValueError
                        dst = os.path.join(base, rel)
                        os.makedirs(os.path.dirname(dst) or base, exist_ok=True)
                        with open(dst + '.restore', 'wb') as f:
                            f.write(data)
                        os.replace(dst + '.restore', dst)
                        restored.append(rel)
                    except Exception:
                        fail.append(rel)
        except Exception:
            fail = bad
    else:
        fail = bad
    STATE.update(valid=not fail, restored=restored, unrestorable=fail,
                 message=('استُرجع %d ملف من ملفات البرنامج تلقائياً بعد حذفها أو تعديلها: %s' % (len(restored), '، '.join(restored[:5])) if restored else '') +
                 (' — تعذّر استرجاع %d ملف: %s. أعد تثبيت الإصدار.' % (len(fail), '، '.join(fail[:5])) if fail else ''))
    try:
        with open(os.path.join(data_dir, 'error.log'), 'a', encoding='utf-8') as f:
            f.write('[guard] %s\n' % STATE['message'])
    except OSError:
        pass
    return STATE


def verify_folder(folder, key=None):
    """للمحدِّث: هل مجلد التحديث المستخرج موقّع وسليم؟"""
    status, m = load_manifest(folder, key)
    if status != 'ok':
        return False, 'التحديث غير موقّع من المبرمج' if status == 'none' else 'توقيع التحديث غير صالح'
    for rel, h in m['files'].items():
        p = os.path.join(folder, rel)
        if rel == 'config.ini':
            continue
        if not os.path.isfile(p) or sha(p) != h:
            return False, 'ملف في التحديث لا يطابق التوقيع: %s' % rel
    return True, m['version']


def system_drive_warning(data_dir):
    """تنبيه إذا كانت البيانات على قرص ويندوز"""
    if os.name != 'nt':
        return ''
    sysd = (os.environ.get('SystemDrive') or 'C:').upper().rstrip('\\')
    drv = os.path.splitdrive(os.path.abspath(data_dir))[0].upper()
    if drv and drv == sysd:
        return 'تنبيه: بيانات النظام محفوظة على قرص ويندوز (%s). إذا تعطل ويندوز أو أُعيد تثبيته قد تضيع. انقلها إلى قرص آخر واحرص على النسخ الاحتياطي والجهاز الاحتياطي.' % sysd
    return ''
