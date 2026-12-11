#!/usr/bin/env python3
"""مزامنة ملفات المشروع مع GitHub — Mirror the repo (main) into Claude project files.

Run from the repo root, on a clean checkout of main, after every merge:
    python3 tools/sync_project_files.py [DEST]
DEST defaults to /mnt/project-files/Arkan-WH

- Copies every tracked file (git ls-files) to DEST and removes files in DEST
  that are no longer tracked.
- Refuses to run if any tracked file looks like a secret (*.key, .env, PEM,
  or a single 64-hex line like arkan-release.key).
- Verifies SHA-256 of every copied file and writes DEST/MANIFEST.sha256
  (images: presence only, because project-files storage re-encodes them).
- Warns about secret-looking files anywhere under the project-files root.
Exit code 0 = mirror identical to the repo.
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys

DEFAULT_DEST = '/mnt/project-files/Arkan-WH'
SECRET_NAME = re.compile(r'(\.key|\.pem|\.p12|\.pfx)$|(^|/)\.env(\.|$)', re.I)
HEX64 = re.compile(rb'^\s*[0-9a-fA-F]{64}\s*$')
# Claude project-files storage re-encodes images after upload, so their bytes
# never match git. They are copied when missing and checked for presence only.
IMAGES = re.compile(r'\.(png|jpe?g|gif|webp)$', re.I)


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 16), b''):
            h.update(chunk)
    return h.hexdigest()


def looks_secret(path, rel):
    if SECRET_NAME.search(rel):
        return True
    try:
        if os.path.getsize(path) <= 200:
            data = open(path, 'rb').read()
            if HEX64.match(data) or b'PRIVATE KEY' in data:
                return True
    except OSError:
        pass
    return False


def tracked_files(root):
    out = subprocess.run(['git', '-C', root, 'ls-files', '-z'], check=True,
                         capture_output=True).stdout
    return sorted(p for p in out.decode('utf-8').split('\0') if p)


def scan_project_root(dest):
    root = os.path.dirname(os.path.abspath(dest))
    hits = []
    for d, _, files in os.walk(root):
        for n in files:
            p = os.path.join(d, n)
            if looks_secret(p, os.path.relpath(p, root)):
                hits.append(p)
    return hits


def main():
    repo = subprocess.run(['git', 'rev-parse', '--show-toplevel'], check=True,
                          capture_output=True, text=True).stdout.strip()
    dest = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_DEST)
    head = subprocess.run(['git', '-C', repo, 'rev-parse', '--short', 'HEAD'],
                          check=True, capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(['git', '-C', repo, 'status', '--porcelain'],
                           check=True, capture_output=True, text=True).stdout.strip()
    if dirty:
        print('REFUSED: working tree has uncommitted changes. Commit/merge first.')
        return 2

    files = tracked_files(repo)
    bad = [f for f in files if looks_secret(os.path.join(repo, f), f)]
    if bad:
        print('REFUSED: secret-looking files are tracked in git:')
        for f in bad:
            print('   ', f)
        return 3

    os.makedirs(dest, exist_ok=True)
    wanted = set(files) | {'MANIFEST.sha256'}
    removed = 0
    for d, dirs, names in os.walk(dest, topdown=False):
        for n in names:
            rel = os.path.relpath(os.path.join(d, n), dest).replace(os.sep, '/')
            if rel not in wanted:
                os.remove(os.path.join(d, n))
                removed += 1
        if d != dest and not os.listdir(d):
            os.rmdir(d)

    copied = 0
    lines = []
    for f in files:
        src, dst = os.path.join(repo, f), os.path.join(dest, f)
        digest = sha256(src)
        if not os.path.exists(dst) or (not IMAGES.search(f) and sha256(dst) != digest):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
            copied += 1
        lines.append(f'{digest}  {f}')
    with open(os.path.join(dest, 'MANIFEST.sha256'), 'w', encoding='utf-8') as m:
        m.write(f'# Arkan-WH main @ {head}\n' + '\n'.join(lines) + '\n')

    mismatched = [f for f in files if not os.path.exists(os.path.join(dest, f))
                  or (not IMAGES.search(f) and sha256(os.path.join(dest, f)) != sha256(os.path.join(repo, f)))]
    if mismatched:
        print('FAILED: files differ after copy:', ', '.join(mismatched[:10]))
        return 1

    warn = scan_project_root(dest)
    print(f'OK  mirror of {head}: {len(files)} files, {copied} updated, {removed} removed -> {dest}')
    if warn:
        print('WARNING: secret-looking files in project files (delete them):')
        for p in warn:
            print('   ', p)
        return 4
    return 0


if __name__ == '__main__':
    sys.exit(main())
