"""الماسح الضوئي (Scanner) عبر Windows Image Acquisition (WIA) — بدون أي برامج إضافية.

يعمل على جهاز Windows الذي يُشغّل النظام والماسح موصول به (USB أو شبكة ومُعرّف في Windows).
الأوامر تُنفَّذ عبر PowerShell المدمج في Windows، والنتيجة صورة JPG تُحفظ مرفقاً للفاتورة.
"""
import base64
import json
import os
import subprocess
import tempfile
import threading
import uuid

from .core import AppError

_LOCK = threading.Lock()
JPEG = '{B96B3CAE-0728-11D3-9D7B-0000F81EF32E}'
INTENT = {'color': 1, 'gray': 2, 'bw': 4}

# رسائل أخطاء WIA الشائعة (رمز HRESULT ← رسالة واضحة)
WIA_ERRORS = {
    '80210001': 'خطأ عام في الماسح. أطفئ الماسح وشغّله ثم أعد المحاولة.',
    '80210002': 'الورق عالق في الماسح.',
    '80210003': 'لا يوجد ورق في وحدة التغذية بالماسح.',
    '80210005': 'الماسح غير متصل أو مُطفأ. شغّله وتأكد من توصيله بالجهاز.',
    '80210006': 'الماسح مشغول الآن ببرنامج آخر. أغلق برامج المسح الأخرى ثم أعد المحاولة.',
    '8021000A': 'تعذّر الاتصال بالماسح. تأكد من الكابل أو الشبكة.',
    '8021000C': 'تعذّر الاتصال بالماسح. تأكد من الكابل أو الشبكة.',
    '8021000D': 'الماسح مقفل. افتح قفل الماسح ثم أعد المحاولة.',
    '80210015': 'لم يُعثر على ماسح ضوئي. تأكد من تشغيله وتعريفه في Windows (الإعدادات ← الأجهزة ← الطابعات والماسحات الضوئية).',
    '80210016': 'غطاء الماسح مفتوح.',
    '80210017': 'مصباح الماسح مطفأ.',
    '80210064': 'أُلغي المسح.',
}

LIST_PS = r'''
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
try {
  $dm = New-Object -ComObject WIA.DeviceManager
  $list = New-Object System.Collections.ArrayList
  foreach ($d in $dm.DeviceInfos) {
    if ($d.Type -eq 1) {
      $name = ''
      try { $name = [string]$d.Properties.Item('Name').Value } catch {}
      [void]$list.Add(@{ id = [string]$d.DeviceID; name = $name })
    }
  }
  Write-Output ('JSON:' + (ConvertTo-Json -Compress -Depth 4 -InputObject @{ ok = $true; devices = $list.ToArray() }))
} catch {
  Write-Output ('JSON:' + (ConvertTo-Json -Compress -InputObject @{ ok = $false; error = $_.Exception.Message; code = ('{0:X8}' -f $_.Exception.HResult) }))
}
'''

SCAN_PS = r'''
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$fmt = '{B96B3CAE-0728-11D3-9D7B-0000F81EF32E}'
$out = $env:WMS_SCAN_OUT
$intent = [int]$env:WMS_SCAN_INTENT
$dpi = [int]$env:WMS_SCAN_DPI
try {
  $img = $null
  if ($env:WMS_SCAN_MODE -eq 'dialog') {
    $cd = New-Object -ComObject WIA.CommonDialog
    $img = $cd.ShowAcquireImage(1, $intent, 0, $fmt, $false, $true, $false)
    if ($img -eq $null) { Write-Output ('JSON:' + (ConvertTo-Json -Compress -InputObject @{ ok = $false; cancelled = $true })); exit }
  } else {
    $dm = New-Object -ComObject WIA.DeviceManager
    $info = $null
    foreach ($d in $dm.DeviceInfos) {
      if ($d.Type -eq 1 -and ([string]::IsNullOrEmpty($env:WMS_SCAN_DEVICE) -or $d.DeviceID -eq $env:WMS_SCAN_DEVICE)) { $info = $d; break }
    }
    if ($info -eq $null) { Write-Output ('JSON:' + (ConvertTo-Json -Compress -InputObject @{ ok = $false; code = '80210015'; error = 'no scanner' })); exit }
    $dev = $info.Connect()
    $item = $dev.Items.Item(1)
    foreach ($p in $item.Properties) {
      try {
        if ($p.PropertyID -eq 6146) { $p.Value = $intent }
        elseif ($p.PropertyID -eq 6147 -or $p.PropertyID -eq 6148) { $p.Value = $dpi }
      } catch {}
    }
    $img = $item.Transfer($fmt)
  }
  if ($img.FormatID -ne $fmt) {
    $ip = New-Object -ComObject WIA.ImageProcess
    $ip.Filters.Add($ip.FilterInfos.Item('Convert').FilterID)
    $ip.Filters.Item(1).Properties.Item('FormatID').Value = $fmt
    $ip.Filters.Item(1).Properties.Item('Quality').Value = 85
    $img = $ip.Apply($img)
  }
  if (Test-Path -LiteralPath $out) { Remove-Item -LiteralPath $out -Force }
  $img.SaveFile($out)
  Write-Output ('JSON:' + (ConvertTo-Json -Compress -InputObject @{ ok = $true; width = $img.Width; height = $img.Height }))
} catch {
  Write-Output ('JSON:' + (ConvertTo-Json -Compress -InputObject @{ ok = $false; error = $_.Exception.Message; code = ('{0:X8}' -f $_.Exception.HResult) }))
}
'''


def available():
    return os.name == 'nt'


def _run(script, env_extra, timeout):
    if not available():
        raise AppError('المسح الضوئي يعمل على جهاز Windows الذي يُشغّل النظام والماسح موصول به. من أي جهاز آخر استخدم «إرفاق ملف» أو «تصوير بالكاميرا».')
    enc = base64.b64encode(script.encode('utf-16-le')).decode('ascii')
    env = dict(os.environ)
    env.update({k: str(v) for k, v in env_extra.items()})
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    try:
        r = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-STA', '-EncodedCommand', enc],
                           capture_output=True, timeout=timeout, env=env, creationflags=flags)
    except FileNotFoundError:
        raise AppError('لم يُعثر على PowerShell في هذا الجهاز، وهو مطلوب للمسح الضوئي.')
    except subprocess.TimeoutExpired:
        raise AppError('انتهت مهلة المسح الضوئي. تأكد أن الماسح يعمل ثم أعد المحاولة.')
    text = (r.stdout or b'').decode('utf-8', 'replace')
    for line in reversed(text.splitlines()):
        line = line.strip()
        if line.startswith('JSON:'):
            try:
                return json.loads(line[5:])
            except ValueError:
                break
    err = (r.stderr or b'').decode('utf-8', 'replace').strip()
    raise AppError('تعذّر تشغيل المسح الضوئي: %s' % (err[:300] or 'لا توجد تفاصيل'))


def _error(res):
    code = str(res.get('code') or '').upper()[-8:]
    if code in WIA_ERRORS:
        return WIA_ERRORS[code]
    msg = res.get('error') or ''
    if 'WIA' in msg and ('class' in msg.lower() or '80040154' in code):
        return 'خدمة الماسح الضوئي في Windows (WIA) غير متاحة على هذا الجهاز.'
    return 'تعذّر المسح الضوئي: %s' % (msg or code or 'خطأ غير معروف')


def list_devices():
    with _LOCK:
        res = _run(LIST_PS, {}, 60)
    if not res.get('ok'):
        raise AppError(_error(res))
    devs = res.get('devices') or []
    if isinstance(devs, dict):
        devs = [devs]
    return [{'id': d.get('id', ''), 'name': d.get('name') or d.get('id', '')} for d in devs if d.get('id')]


def scan(settings):
    """يمسح صفحة واحدة ويعيد محتوى صورة JPG"""
    if not _LOCK.acquire(blocking=False):
        raise AppError('الماسح مشغول بمسح آخر الآن، انتظر حتى ينتهي.')
    tmp = os.path.join(tempfile.gettempdir(), 'wms_scan_%s.jpg' % uuid.uuid4().hex)
    try:
        mode = settings.get('scanner_mode') if settings.get('scanner_mode') in ('direct', 'dialog') else 'direct'
        env = {'WMS_SCAN_OUT': tmp, 'WMS_SCAN_MODE': mode, 'WMS_SCAN_DEVICE': settings.get('scanner_device') or '',
               'WMS_SCAN_DPI': settings.get('scanner_dpi') or '200', 'WMS_SCAN_INTENT': INTENT.get(settings.get('scanner_color') or 'color', 1)}
        res = _run(SCAN_PS, env, 300)
        if res.get('cancelled'):
            raise AppError('أُلغي المسح.')
        if not res.get('ok'):
            raise AppError(_error(res))
        if not os.path.isfile(tmp) or os.path.getsize(tmp) < 100:
            raise AppError('لم يُنتج الماسح صورة. أعد المحاولة.')
        with open(tmp, 'rb') as f:
            return f.read()
    finally:
        _LOCK.release()
        try:
            os.remove(tmp)
        except OSError:
            pass
