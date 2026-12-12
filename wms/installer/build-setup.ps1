# Builds ArkanWMS-Setup-x.y.z.exe on the developer's Windows computer.
# Needs: internet (to download the embeddable Python once) and Inno Setup 6.3+ (free: https://jrsoftware.org/isdl.php).
# Run from this "installer" folder inside a SIGNED release folder (MANIFEST.json + MANIFEST.sig present).
# Python 3.13.17 = the last 3.13 release with Windows binaries (3.13.18+ are source-only security releases); same 3.13 line
# the test suite runs on. Its verified SHA-256 is kept next to this script (python-<ver>-embed-amd64.sha256).
# PySha256: the SHA-256 of python-<ver>-embed-amd64.zip as published on the python.org release page (Files table).
# -AllowUnsigned: test builds only (GitHub Actions on a pull request). The output name gets -UNSIGNED and must never be shipped.
param([string]$PyVer = '3.13.17', [string]$PySha256 = '', [switch]$AllowUnsigned)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$release = Split-Path -Parent $here
$build = Join-Path $here 'build'
$suffix = ''
if (-not (Test-Path (Join-Path $release 'MANIFEST.sig'))) {
    if (-not $AllowUnsigned) { throw 'This release is not signed (MANIFEST.sig missing). Sign it first with sign_release.py.' }
    $suffix = '-UNSIGNED'
    Write-Warning 'UNSIGNED test build: for checking only, never install it on the site.'
}
Remove-Item -Recurse -Force $build -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force -Path $build | Out-Null

$zip = Join-Path $here "python-$PyVer-embed-amd64.zip"
if (-not (Test-Path $zip)) {
    Write-Host "Downloading Python $PyVer (embeddable) ..."
    Invoke-WebRequest -UseBasicParsing "https://www.python.org/ftp/python/$PyVer/python-$PyVer-embed-amd64.zip" -OutFile $zip
}
# Supply-chain check: the downloaded runtime must match the published SHA-256, otherwise nothing is built.
$hashFile = Join-Path $here "python-$PyVer-embed-amd64.sha256"
if (-not $PySha256 -and (Test-Path $hashFile)) { $PySha256 = (Get-Content $hashFile -Raw).Trim() }
if (-not $PySha256) {
    throw "Missing the SHA-256 of python-$PyVer-embed-amd64.zip. Copy it from https://www.python.org/downloads/release/python-$($PyVer -replace '\.', '')/ and run again with -PySha256 <value> (it is then saved next to this script)."
}
$actual = (Get-FileHash -Algorithm SHA256 -Path $zip).Hash
if ($actual -ne $PySha256.ToUpper()) {
    Remove-Item -Force $zip
    throw "SHA-256 mismatch for the Python download (expected $PySha256, got $actual). The file was deleted; check the value and try again."
}
Set-Content -Path $hashFile -Value $PySha256.ToUpper() -Encoding ascii
Write-Host "Python $PyVer verified (SHA-256 OK)."
Expand-Archive -Path $zip -DestinationPath (Join-Path $build 'python') -Force
$pth = Get-ChildItem (Join-Path $build 'python') -Filter 'python*._pth' | Select-Object -First 1
Add-Content -Path $pth.FullName -Value '..'          # the program folder (server.py, app\) is the parent of python\

Write-Host 'Copying the program ...'
$dst = Join-Path $build 'ArkanWarehouse'
robocopy $release $dst /E /XD data _previous _update_tmp installer __pycache__ /XF config.ini *.zip *.pyc | Out-Null

# Find ISCC.exe: all-users or "install for me only" (per-user), version 6 or later, PATH, or the uninstall registry
$cands = @()
foreach ($root in @(${env:ProgramFiles(x86)}, $env:ProgramFiles, (Join-Path $env:LOCALAPPDATA 'Programs'))) {
    if ($root -and (Test-Path $root)) {
        $cands += Get-ChildItem -Path $root -Directory -Filter 'Inno Setup*' -ErrorAction SilentlyContinue | Sort-Object Name -Descending | ForEach-Object { Join-Path $_.FullName 'ISCC.exe' }
    }
}
$cmd = Get-Command ISCC.exe -ErrorAction SilentlyContinue
if ($cmd) { $cands += $cmd.Source }
foreach ($k in @('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*')) {
    Get-ItemProperty $k -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -like 'Inno Setup*' -and $_.InstallLocation } | ForEach-Object { $cands += Join-Path $_.InstallLocation 'ISCC.exe' }
}
$iscc = $cands | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $iscc) { throw 'Inno Setup (ISCC.exe) was not found. Install Inno Setup 6.3 or later from https://jrsoftware.org/isdl.php, then run this again.' }
Write-Host "Using $iscc"
& $iscc "/DOutSuffix=$suffix" (Join-Path $here 'ArkanWMS.iss')
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed ($LASTEXITCODE)" }
Write-Host ''
Write-Host 'Done: ' (Join-Path $here 'output')
