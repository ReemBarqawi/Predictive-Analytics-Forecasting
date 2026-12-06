<#
One-time setup so Report Server can refresh the published report by itself (needed by the save service's
"refresh after save", tools/refresh_scenarios_server.ps1, and by any scheduled refresh).

It does two things on the report named in config.local.toml [scenarios] report_path:
  1. Saves a Windows sign-in on every data source of the report (the CSV files), so Report Server can read them
     without anyone there. You type the password in a Windows prompt; it goes straight to Report Server (stored
     encrypted there) and is not written anywhere else.
  2. Creates a scheduled refresh plan (daily at -DailyAt) if the report has none. "Refresh now" and the save
     service reuse that plan.

    powershell -ExecutionPolicy Bypass -File tools\setup_report_server_refresh.ps1
    powershell -ExecutionPolicy Bypass -File tools\setup_report_server_refresh.ps1 -DailyAt 03:00

Run it again after republishing the report from Desktop if the sources ask for a sign-in again, or when the
password changes. The account must be able to read the data folder (the CSVs); an IT service account is better
than a personal one for a server that others use.
#>
param(
    [string]$PortalUrl = "",
    [string]$ReportPath = "",
    [string]$DailyAt = "02:00",
    [switch]$PlanOnly          # skip the sign-in step (already saved): only create the refresh plan
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "report_server_common.ps1")
$cfg = Get-ReportServerSettings -PortalUrl $PortalUrl -ReportPath $ReportPath
$api = "$($cfg.PortalUrl)/api/v2.0"

$report = Get-PbiReport $api $cfg.ReportPath
"Report: $($cfg.ReportPath)  ($($report.Id))"

# 1. Saved sign-in on every data source
if (-not $PlanOnly) {
$sources = (Invoke-RestMethod "$api/PowerBIReports($($report.Id))/DataSources" -UseDefaultCredentials -TimeoutSec 120).value
"Data sources: $($sources.Count)"
$cred = Get-Credential -UserName "$env:USERDOMAIN\$env:USERNAME" -Message "Windows sign-in Report Server uses to read the report's data files"
if (-not $cred) { "Cancelled: nothing changed."; exit 1 }
foreach ($ds in $sources) {
    # Power BI reports read the sign-in from DataModelDataSource; Report Server also checks CredentialsInServer
    $ds.CredentialRetrieval = "store"
    $ds.CredentialsInServer = [pscustomobject]@{
        UserName = $cred.UserName; Password = $cred.GetNetworkCredential().Password
        UseAsWindowsCredentials = $true; ImpersonateAuthenticatedUser = $false
    }
    $ds.DataModelDataSource.AuthType = "Windows"
    $ds.DataModelDataSource.Username = $cred.UserName
    $ds.DataModelDataSource.Secret = $cred.GetNetworkCredential().Password
}
$body = ConvertTo-Json @($sources) -Depth 6
Invoke-RestMethod "$api/PowerBIReports($($report.Id))/DataSources" -Method Patch -Body ([Text.Encoding]::UTF8.GetBytes($body)) `
    -ContentType "application/json; charset=utf-8" -UseDefaultCredentials -TimeoutSec 300 | Out-Null
$body = $null; $sources = $null
$check = (Invoke-RestMethod "$api/PowerBIReports($($report.Id))/DataSources" -UseDefaultCredentials -TimeoutSec 120).value
$notStored = @($check | Where-Object { $_.CredentialRetrieval -ne "store" }).Count
if ($notStored) {
    "Report Server did not keep the sign-in on $notStored of $($check.Count) data sources. Set it in the web portal: " +
    "the report's ... menu > Manage > Data sources > 'Use the following credentials' (Windows), then run this again with -PlanOnly."
    exit 1
}
"Saved the sign-in of $($cred.UserName) on every data source."
}

# 2. A refresh plan (the save service runs it on request)
$plans = (Invoke-RestMethod "$api/PowerBIReports($($report.Id))/CacheRefreshPlans" -UseDefaultCredentials -TimeoutSec 120).value
if ($plans.Count -gt 0) {
    "Refresh plan already there: '$($plans[0].Description)' ($($plans[0].Id)). Not changed."
} else {
    $start = [datetime]::Today.AddDays(1).Add([timespan]::Parse($DailyAt)).ToString("yyyy-MM-ddTHH:mm:sszzz")
    $plan = @{
        CatalogItemPath = $cfg.ReportPath
        EventType       = "DataModelRefresh"
        Description     = "Daily refresh (also run by the scenario save service)"
        Schedule        = @{ Definition = @{ StartDateTime = $start; Recurrence = @{ DailyRecurrence = @{ DaysInterval = 1 } } } }
    } | ConvertTo-Json -Depth 6
    $new = Invoke-RestMethod "$api/CacheRefreshPlans" -Method Post -Body $plan -ContentType "application/json" `
        -UseDefaultCredentials -TimeoutSec 120
    "Created refresh plan $($new.Id): daily at $DailyAt."
}
"Done. Test it: powershell -ExecutionPolicy Bypass -File tools\refresh_scenarios_server.ps1"
