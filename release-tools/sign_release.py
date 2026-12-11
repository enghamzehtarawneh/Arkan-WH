# -*- coding: utf-8 -*-
"""توقيع إصدار من نظام المستودع بمفتاح المبرمج الخاص (للمبرمج فقط).

الاستخدام:
    python sign_release.py "مسار مجلد الإصدار" "مسار ملف المفتاح الخاص"
ينشئ MANIFEST.json و MANIFEST.sig داخل مجلد الإصدار. بعدها اضغط المجلد zip ووزّعه.
لا تضع ملف المفتاح الخاص داخل مجلد النظام أبداً، ولا ترسله لأحد."""
import os
import sys


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    folder, keyfile = os.path.abspath(sys.argv[1]), sys.argv[2]
    sys.path.insert(0, folder)
    from app import config, ed25519, guard                       # noqa
    secret = bytes.fromhex(open(keyfile, encoding='ascii').read().strip())
    if ed25519.public_key(secret) != guard.PUBLIC_KEY:
        print('This key does not match the public key inside the release (app/guard.py). Refusing to sign.')
        return 1
    for f in ('MANIFEST.json', 'MANIFEST.sig'):
        p = os.path.join(folder, f)
        if os.path.exists(p):
            os.remove(p)
    m = guard.build_manifest(folder, config.VERSION)
    with open(os.path.join(folder, 'MANIFEST.json'), 'wb') as f:
        f.write(guard.manifest_bytes(m))
    with open(os.path.join(folder, 'MANIFEST.sig'), 'w', encoding='ascii') as f:
        f.write(ed25519.sign(secret, guard.manifest_bytes(m)).hex())
    ok, info = guard.verify_folder(folder)
    print('Signed %d files for version %s — verification: %s' % (len(m['files']), m['version'], 'OK' if ok else info))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
