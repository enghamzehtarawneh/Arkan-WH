# -*- coding: utf-8 -*-
"""يصنع نسخة مموّهة من تقرير S.O.S حقيقي (قالب الجرّار الأردني) للاختبارات، بنفس القالب ومواضع النصوص.

ما يُموَّه: الرقم التسلسلي (في كل مكان)، EQUIP NUM، أرقام العينات (Q210-…)، LABEL# وSHOP JOB NUM، اسم المفسّر، اسم العميل والموقع،
والنص العربي (يُستبدل بحروف وهمية). ما يُحذف: الصور (الشعارات والرسوم) وبرامج الخطوط المضمّنة (FontFile2)، فيبقى ToUnicode وWidths فقط.
القيم والتواريخ والتوصيات تبقى كما هي، لأنها ما يختبره القارئ.

الاستخدام (التقرير الأصلي يبقى خارج المستودع دائماً):
    python3 tools/make_sos_fixture.py <in.pdf> <out.pdf> --serial FDX00011 [--equip "#91"] [--id-prefix Z901]
"""
import argparse
import os
import re
import sys
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'wms'))
from app import sosread  # noqa: E402

FAKE_AR = [0x0645, 0x0648, 0x0642, 0x0639, 0x0628, 0x062a, 0x062b, 0x062c]      # م و ق ع ب ت ث ج


def _lit(s):
    return s.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')


def scrub_content(c, real_serial, fake_serial, equip, id_prefix, ids):
    t = c.decode('latin-1')
    t = re.sub(r'/img\d+\s+Do', '', t)                                    # الصور محذوفة من الملف
    if real_serial:
        t = t.replace(real_serial, fake_serial)

    def fake_id(m):
        if m.group(0) not in ids:
            ids[m.group(0)] = '%s-%05d-%04d' % (id_prefix, 10001 + len(ids), 101 + len(ids))
        return ids[m.group(0)]
    t = re.sub(r'\b[A-Z]\d{3}-\d{5}-\d{4}\b', fake_id, t)
    if equip:
        t = re.sub(r'\(EQUIP NUM: #\d+\)', '(EQUIP NUM: %s)' % _lit(equip), t)
    t = re.sub(r'\(LABEL#: \d+\)', '(LABEL#: 900000001)', t)
    t = re.sub(r'\(SHOP JOB NUM : \d+\)', '(SHOP JOB NUM : 90001)', t)
    t = re.sub(r'\(Interp By:[^)]*\)', '(Interp By:  Test Analyst)', t)
    t = re.sub(r'\(ARKAN\)', '(DEMO CO)', t)
    t = re.sub(r'\(LOCATION: [A-Za-z][^)]*\)', '(LOCATION: site-a)', t)
    t = re.sub(r'\((?:hessa|alhasa)\)', '(site-a)', t, flags=re.I)
    t = re.sub(r'\(Web:[^)]*\)', '(Web: lab.example Email: lab@example.com )', t)
    t = re.sub(r'\(PHONE:[^)]*\)', '(PHONE: Tel 000 0 0000000)', t)
    t = re.sub(r'\(JORDAN TRACTOR -[^)]*\)', '(JORDAN TRACTOR - LAB ADDRESS)', t)
    return t.encode('latin-1')


def scrub_cmap(data):
    """الحروف العربية في ToUnicode ← حروف وهمية (الموقع لا يُرفع)"""
    t = data.decode('latin-1')
    n = [0]

    def rep(m):
        if int(m.group(2), 16) >= 0x0600:
            n[0] += 1
            return '%s<%04x>' % (m.group(1), FAKE_AR[(n[0] - 1) % len(FAKE_AR)])
        return m.group(0)
    return re.sub(r'(<[0-9a-fA-F]+>\s*<[0-9a-fA-F]+>\s*)<([0-9a-fA-F]{4})>', rep, t).encode('latin-1')


def build(src, real_serial, fake_serial, equip, id_prefix):
    objs = sosread._objects(src)
    root = next(b for b in objs.values() if re.search(rb'/Type\s*/Pages\b', b) and b'/Parent' not in b)
    pages = []

    def walk(num):
        body = objs[num]
        if re.search(rb'/Type\s*/Page\b', body):
            pages.append(body)
        else:
            for k in sosread._refs(body, b'Kids'):
                walk(k)
    for k in sosread._refs(root, b'Kids'):
        walk(k)

    out = []                                # [(num, bytes)]

    def add(body):
        out.append(body)
        return len(out)

    def stream(raw, extra=b''):
        z = zlib.compress(raw, 9)
        return b'<< /Length %d /Filter /FlateDecode %s>>\nstream\n' % (len(z), extra) + z + b'\nendstream'
    cat = add(b'')
    pages_num = add(b'')
    kids, ids, font_cache = [], {}, {}
    for body in pages:
        res = objs.get(sosread._ref(body, b'Resources'), b'') if sosread._ref(body, b'Resources') else body
        fm = re.search(rb'/Font\s*<<(.*?)>>', res, re.S)
        fdict = []
        for name, num in re.findall(rb'/([^\s/]+)\s+(\d+)\s+0\s+R', fm.group(1) if fm else b''):
            num = int(num)
            if num not in font_cache:
                fb = objs[num]
                tu = sosread._ref(fb, b'ToUnicode')
                tun = add(stream(scrub_cmap(sosread._stream(objs[tu])))) if tu else None
                wref = sosread._ref(fb, b'Widths')
                w = objs[wref].strip() if wref else b'[]'
                fc = re.search(rb'/FirstChar\s+(\d+)', fb)
                lc = re.search(rb'/LastChar\s+(\d+)', fb)
                font_cache[num] = add(b'<< /Type /Font /Subtype /TrueType /BaseFont /Helvetica /FirstChar %s /LastChar %s /Widths %s%s >>' % (
                    fc.group(1) if fc else b'32', lc.group(1) if lc else b'255', w, b' /ToUnicode %d 0 R' % tun if tun else b''))
            fdict.append(b'/%s %d 0 R' % (name, font_cache[num]))
        content = b'\n'.join(sosread._stream(objs[n]) for n in sosread._refs(body, b'Contents'))
        cn = add(stream(scrub_content(content, real_serial, fake_serial, equip, id_prefix, ids)))
        pg = add(b'<< /Type /Page /Parent %d 0 R /MediaBox [0 0 595 841] /Resources << /Font << %s >> >> /Contents %d 0 R >>' % (
            pages_num, b' '.join(fdict), cn))
        kids.append(pg)
    out[cat - 1] = b'<< /Type /Catalog /Pages %d 0 R >>' % pages_num
    out[pages_num - 1] = b'<< /Type /Pages /Kids [%s] /Count %d >>' % (b' '.join(b'%d 0 R' % k for k in kids), len(kids))
    pdf = bytearray(b'%PDF-1.3\n%\xe2\xe3\xcf\xd3\n')
    offs = []
    for i, body in enumerate(out, 1):
        offs.append(len(pdf))
        pdf += b'%d 0 obj\n' % i + body + b'\nendobj\n'
    x = len(pdf)
    pdf += b'xref\n0 %d\n0000000000 65535 f \n' % (len(out) + 1) + b''.join(b'%010d 00000 n \n' % o for o in offs)
    pdf += b'trailer\n<< /Size %d /Root %d 0 R /Info << /Producer (Arkan test fixture) >> >>\nstartxref\n%d\n%%%%EOF\n' % (len(out) + 1, cat, x)
    return bytes(pdf), ids


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src')
    ap.add_argument('dst')
    ap.add_argument('--serial', required=True, help='الرقم التسلسلي الوهمي')
    ap.add_argument('--equip', default='', help='EQUIP NUM الوهمي (مثل #91)')
    ap.add_argument('--id-prefix', default='Z901')
    a = ap.parse_args()
    src = open(a.src, 'rb').read()
    real = sosread.parse(src)['serial']
    pdf, ids = build(src, real, a.serial.upper(), a.equip, a.id_prefix)
    # تحقق: لا يبقى الرقم التسلسلي الحقيقي ولا أرقام العينات الحقيقية في أي stream
    plain = b'\n'.join(sosread._stream(b) or b for b in sosread._objects(pdf).values())
    leaks = [s for s in [real] + list(ids) if s and s.encode() in plain]
    if leaks:
        sys.exit('تسرّب في النسخة المموّهة: %d قيمة' % len(leaks))
    open(a.dst, 'wb').write(pdf)
    print('OK %s (%d bytes, %d sample ids replaced)' % (a.dst, len(pdf), len(ids)))


if __name__ == '__main__':
    main()
