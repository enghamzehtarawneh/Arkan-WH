param([int]$Port = 8080)
$task = 'ARKAN WMS'
if (Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $task -Confirm:$false
}
Get-NetFirewallRule -DisplayName 'ARKAN WMS' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
exit 0
