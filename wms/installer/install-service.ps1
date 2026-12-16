# Installs/refreshes the ARKAN WMS server as a start-up task running as SYSTEM, opens the firewall for the local
# network, locks down the program and data folders, disables sleep, starts the system and writes the network addresses.
# The training copy (a separate folder next to the system) uses -Task 'ARKAN WMS Training'.
param([Parameter(Mandatory = $true)][string]$App, [Parameter(Mandatory = $true)][string]$Data, [int]$Port = 8080,
      [string]$Task = 'ARKAN WMS')
$ErrorActionPreference = 'Stop'
$task = $Task
$info = Join-Path $App 'install-info.txt'
$log = @()
try {
    New-Item -ItemType Directory -Force -Path $Data | Out-Null
    if (Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue) {
        Stop-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue
        Unregister-ScheduledTask -TaskName $task -Confirm:$false
        Start-Sleep -Seconds 2
    }
    $py = Join-Path $App 'python\pythonw.exe'
    $action = New-ScheduledTaskAction -Execute $py -Argument ('"' + (Join-Path $App 'server.py') + '" --no-browser') -WorkingDirectory $App
    $trigger = New-ScheduledTaskTrigger -AtStartup
    $principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
        -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName $task -Action $action -Trigger $trigger -Principal $principal -Settings $settings `
        -Description 'ARKAN Warehouse & Maintenance System server' | Out-Null
    $log += 'Service task registered.'

    Get-NetFirewallRule -DisplayName $task -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    New-NetFirewallRule -DisplayName $task -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port -Profile Domain, Private | Out-Null
    $log += "Firewall opened for TCP $Port (domain and private networks)."

    # Only SYSTEM (the service) and Administrators may change anything; normal users only use the browser.
    & icacls "$Data" /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' | Out-Null
    & icacls "$App" /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-32-545:(OI)(CI)RX' | Out-Null
    $log += 'Folder permissions locked (data: SYSTEM + Administrators only; program: read-only for users).'

    & powercfg /change standby-timeout-ac 0 | Out-Null
    & powercfg /change hibernate-timeout-ac 0 | Out-Null
    $log += 'Sleep disabled on AC power.'

    Start-ScheduledTask -TaskName $task
    $ok = $false
    # 127.0.0.1, not localhost: localhost may resolve to IPv6 (::1) first while the server listens on IPv4 only
    # the first start can take a few minutes (antivirus scans the new Python files): wait up to 5 minutes
    $t0 = Get-Date
    while (((Get-Date) - $t0).TotalSeconds -lt 300) {
        try { Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:$Port/api/status" -TimeoutSec 5 | Out-Null; $ok = $true; break } catch { Start-Sleep -Seconds 1 }
    }
    $log += ('Waited for the system: ' + [int]((Get-Date) - $t0).TotalSeconds + ' s.')
    $ips = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } |
        ForEach-Object { "  http://$($_.IPAddress):$Port" }
    $title = $(if ($task -ne 'ARKAN WMS') { 'ARKAN Warehouse & Maintenance System - TRAINING COPY (demo data)' } else { 'ARKAN Warehouse & Maintenance System' })
    $text = @($title, '', ('On this computer:  http://localhost:' + $Port), '',
        'Other computers and phones on the same network:') + $ips + @('',
        'Tip: reserve this computer''s IP address in the router (DHCP reservation) so the address never changes.', '',
        ('Data folder: ' + $Data), '', 'Setup log:') + $log + @('', ('System started: ' + $(if ($ok) { 'YES' } else { 'NO - see error.log in the data folder' })))
    Set-Content -Path $info -Value $text -Encoding UTF8
    if (-not $ok) { exit 3 }
    exit 0
} catch {
    Set-Content -Path $info -Value (@('Setup error: ' + $_.Exception.Message) + $log) -Encoding UTF8
    exit 2
}
