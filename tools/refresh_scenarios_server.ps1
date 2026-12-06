<#
Refreshes the published report on Report Server now (its refresh plan, run on request) and waits until it is done, so
a scenario just saved is in the Scenario slicer after F5. The save service (pipeline/save_service.py) runs this after
each save when [scenarios] refresh_report_server = true. Report Server can only refresh the whole model, not one table.

    powershell -ExecutionPolicy Bypass -File tools\refresh_scenarios_server.ps1

Needs, once: tools\setup_report_server_refresh.ps1 (a saved sign-in on the data sources and a refresh plan).
Last line of output: "ok: ..." or "failed: ..." (exit code 0 / 1); the save service shows it to the user.
#>
param(
    [string]$PortalUrl = "",
    [string]$ReportPath = "",
    [int]$WaitSeconds = 900
)
$ErrorActionPreference = "Stop"
try {
    . (Join-Path $PSScriptRoot "report_server_common.ps1")
    $cfg = Get-ReportServerSettings -PortalUrl $PortalUrl -ReportPath $ReportPath
    $api = "$($cfg.PortalUrl)/api/v2.0"
    $report = Get-PbiReport $api $cfg.ReportPath
    $plans = (Invoke-RestMethod "$api/PowerBIReports($($report.Id))/CacheRefreshPlans" -UseDefaultCredentials -TimeoutSec 120).value
    if (-not $plans) { throw "the report has no refresh plan: run tools\setup_report_server_refresh.ps1 once" }
    $planId = $plans[0].Id
    $before = $plans[0].LastRunTime

    $started = Get-Date
    try {
        Invoke-RestMethod "$api/CacheRefreshPlans($planId)/Model.Execute" -Method Post -UseDefaultCredentials -TimeoutSec 120 | Out-Null
    } catch {
        # a refresh already running is fine: wait for it (the save is in the data it reads only if it started after
        # the save, so the service asks again when that happens)
        "Execute: $($_.Exception.Message)"
    }
    while ($true) {
        Start-Sleep -Seconds 5
        $p = Invoke-RestMethod "$api/CacheRefreshPlans($planId)" -UseDefaultCredentials -TimeoutSec 120
        $status = "$($p.LastStatus)"
        $ran = $p.LastRunTime -and ("$($p.LastRunTime)" -ne "$before")
        # done only on a final status: Report Server also reports middle steps ("Streaming model to Analysis Server",
        # "Refreshing data"), and the run time can change before the end
        if ($ran -and $status -match "(?i)complet|succe|error|fail") {
            $secs = [int]((Get-Date) - $started).TotalSeconds
            if ($status -match "(?i)error|fail") { "failed: $status"; exit 1 }
            "ok: $status ($secs s)"; exit 0
        }
        if (((Get-Date) - $started).TotalSeconds -gt $WaitSeconds) { "failed: still running after $WaitSeconds s ($status)"; exit 1 }
    }
} catch {
    "failed: $($_.Exception.Message)"; exit 1
}
