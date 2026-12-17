#!/usr/bin/env python3
"""فحص تباين أزواج الألوان في CSS (stdlib فقط، بلا متصفح ولا شبكة).

Static WCAG contrast check for wms/static/css/app.css (+ ux.css, which holds the
Arkan tokens and overrides app.css). Two sources of pairs:
  1) every rule that sets BOTH a text colour and a solid background colour;
  2) the semantic token pairs the screens are built from (text on surface);
  3) text inside the top bar (#top, .top-brand, .top-user) against var(--header).
Each pair is checked in the light theme (:root) and, where it depends on
var(), also in the dark theme ([data-theme="dark"]).
Threshold: 4.5:1, or 3:1 when the same rule makes the text large
(>= 24px, or >= 18.66px with font-weight >= 700).

Usage: python3 tests/a11y/css_contrast.py [--report] [--all]
  default: strict, exit 1 if any pair fails (part of the delivery gate)
  --report : print failures but exit 0      --all : also print passing pairs
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CSS_DIR = os.path.join(ROOT, 'wms', 'static', 'css')
FILES = ['app.css', 'ux.css']          # same order as index.html

# (text token, background token, why) — the pairs every screen is made of
TOKEN_PAIRS = [
    ('--ink', '--bg', 'النص الأساسي على الخلفية'),
    ('--ink', '--card', 'النص الأساسي على البطاقة'),
    ('--ink-2', '--card', 'النص الثانوي على البطاقة'),
    ('--muted', '--bg', 'النص الباهت على الخلفية'),
    ('--muted', '--card', 'النص الباهت على البطاقة'),
    ('--muted', '--th-bg', 'النص الباهت في رأس الجدول'),
    ('--ink', '--input-bg', 'النص داخل الحقول'),
    ('--header-ink', '--header', 'نص الرأس العنابي'),
    ('--p-cream', '--header', 'الكريمي على الرأس العنابي'),
    ('--brand', '--card', 'لون الهوية كنص على البطاقة'),
    ('--ok', '--ok-soft', 'شارة «سليم»'),
    ('--warn', '--warn-soft', 'شارة «تنبيه»'),
    ('--bad', '--bad-soft', 'شارة «خطأ»'),
    ('--info', '--info-soft', 'شارة «معلومة»'),
    ('--machine-ink', '--machine', 'النص على الأصفر'),
]

# selectors whose text sits on the header bar (background comes from #top, not from the rule)
ON_HEADER = re.compile(r'^(#top\b|\.top-brand\b|\.top-user\b)')

NAMED = {'white': (255, 255, 255), 'black': (0, 0, 0), '#fff': (255, 255, 255), '#000': (0, 0, 0)}


def strip_comments(s):
    return re.sub(r'/\*.*?\*/', '', s, flags=re.S)


def rules(css):
    """Yield (selector, body) for every style rule, flattening @media/@supports."""
    i, n = 0, len(css)
    while i < n:
        j = css.find('{', i)
        if j < 0:
            return
        sel = css[i:j].strip()
        depth, k = 1, j + 1
        while k < n and depth:
            if css[k] == '{':
                depth += 1
            elif css[k] == '}':
                depth -= 1
            k += 1
        body = css[j + 1:k - 1]
        if sel.startswith('@media') or sel.startswith('@supports'):
            yield from rules(body)
        elif not sel.startswith('@'):
            yield sel, body
        i = k


def decls(body):
    out = {}
    for part in body.split(';'):
        if ':' in part:
            k, v = part.split(':', 1)
            out[k.strip().lower()] = v.replace('!important', '').strip()
    return out


def parse_color(v):
    v = v.strip().lower()
    if v in NAMED:
        return NAMED[v]
    m = re.fullmatch(r'#([0-9a-f]{3}|[0-9a-f]{6})', v)
    if m:
        h = m.group(1)
        if len(h) == 3:
            h = ''.join(c * 2 for c in h)
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    m = re.fullmatch(r'rgba?\(\s*(\d+)[\s,]+(\d+)[\s,]+(\d+)(?:\s*[,/]\s*([\d.]+%?))?\s*\)', v)
    if m:
        a = m.group(4)
        if a is not None and (float(a.rstrip('%')) / (100 if a.endswith('%') else 1)) < 1:
            return None                        # translucent: depends on what is behind it
        return tuple(int(m.group(i)) for i in (1, 2, 3))
    return None


def resolve(v, env, depth=0):
    if v is None or depth > 10:
        return None
    m = re.fullmatch(r'var\(\s*(--[\w-]+)\s*(?:,\s*(.+))?\)', v.strip())
    if m:
        return resolve(env.get(m.group(1), m.group(2)), env, depth + 1)
    return parse_color(v)


def lum(c):
    def ch(x):
        x /= 255
        return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(x) for x in c)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def is_large(d):
    m = re.match(r'([\d.]+)px', d.get('font-size', ''))
    if not m:
        return False
    px = float(m.group(1))
    bold = d.get('font-weight', '') in ('700', '800', '900', 'bold')
    return px >= 24 or (px >= 18.66 and bold)


def main(argv):
    strict, show_all = '--report' not in argv, '--all' in argv
    light, dark, all_rules = {}, {}, []
    for f in FILES:
        css = strip_comments(open(os.path.join(CSS_DIR, f), encoding='utf-8').read())
        for sel, body in rules(css):
            d = decls(body)
            env = dark if '[data-theme="dark"]' in sel and re.fullmatch(r'\[data-theme="dark"\]', sel.strip()) else (light if sel.strip() == ':root' else None)
            if env is not None:
                env.update({k: v for k, v in d.items() if k.startswith('--')})
            all_rules.append((f, sel, d))
    dark_env = dict(light, **dark)
    themes = {'light': light, 'dark': dark_env}

    results = []   # (ok, ratio, need, theme, file, label, fg, bg)
    for fg_t, bg_t, why in TOKEN_PAIRS:
        for th, env in themes.items():
            fg, bg = resolve('var(%s)' % fg_t, env), resolve('var(%s)' % bg_t, env)
            if fg and bg:
                r = ratio(fg, bg)
                results.append((r >= 4.5, r, 4.5, th, 'tokens', '%s / %s — %s' % (fg_t, bg_t, why), fg, bg))
    # cascade by exact selector: later rules for the same selector override earlier ones,
    # and [data-theme="dark"] rules override in the dark theme only
    eff = {'light': {}, 'dark': {}}
    for f, sel, d in all_rules:
        for one in (x.strip() for x in sel.split(',')):
            dk = one.startswith('[data-theme="dark"] ')
            base = one[len('[data-theme="dark"] '):].strip() if dk else one
            if not base or base.startswith(':root') or base.startswith('[data-theme'):
                continue
            for th in (('dark',) if dk else ('light', 'dark')):
                cur = eff[th].setdefault(base, [f, {}, False])
                cur[0] = f
                cur[1].update({k: v for k, v in d.items() if k in ('color', 'background', 'background-color', 'font-size', 'font-weight')})
                if dk:
                    cur[2] = True
                    if 'background' in d and 'background-color' in cur[1] and 'background-color' not in d:
                        del cur[1]['background-color']
    skipped = 0
    for th in ('light', 'dark'):
        for sel, (f, d, dark_rule) in eff[th].items():
            fgv = d.get('color')
            bgv = d.get('background-color') or d.get('background')
            if fgv and not bgv and ON_HEADER.match(sel):
                bgv = 'var(--header)'        # text sitting on the maroon top bar
            if not fgv or not bgv or 'gradient' in bgv or 'url(' in bgv:
                continue
            if not re.fullmatch(r'(#[0-9a-fA-F]{3,6}|rgba?\([^)]*\)|white|black|var\([^)]*\))', bgv.strip()):
                continue                            # shorthand with several parts: skip
            if th == 'dark' and not dark_rule:
                if not ('var(' in fgv and 'var(' in bgv):
                    if ('var(' in fgv) != ('var(' in bgv):
                        skipped += 1             # fixed colour + theme colour: depends on overrides by other selectors
                    continue                     # fully fixed colours were already checked in light
            if ':disabled' in sel:
                continue                         # WCAG 1.4.3 exempts inactive controls
            need = 3.0 if is_large(d) else 4.5
            fg, bg = resolve(fgv, themes[th]), resolve(bgv, themes[th])
            if fg and bg and fg != bg:
                r = ratio(fg, bg)
                results.append((r >= need, r, need, th, f, sel[:90], fg, bg))

    hexc = lambda c: '#%02x%02x%02x' % c
    bad = [x for x in results if not x[0]]
    for ok, r, need, th, f, label, fg, bg in sorted(results, key=lambda x: (x[0], x[1])):
        if ok and not show_all:
            continue
        print('%s %5.2f:1 (need %.1f) %-5s %-8s %s  [%s on %s]' % ('OK  ' if ok else 'FAIL', r, need, th, f, label, hexc(fg), hexc(bg)))
    print('CONTRAST pairs %d | FAIL %d | dark mixed pairs skipped %d' % (len(results), len(bad), skipped))
    return 1 if (strict and bad) else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
