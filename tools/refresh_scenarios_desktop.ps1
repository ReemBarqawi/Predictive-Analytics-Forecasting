<#
Reloads only the dim_scenario table (the What-If Scenario slicer) in every open Power BI Desktop model that has it, so
a scenario just saved shows on the next click without refreshing the whole report. The save service
(pipeline/save_service.py) runs this after each save when [scenarios] refresh_desktop = true.

    powershell -ExecutionPolicy Bypass -File tools\refresh_scenarios_desktop.ps1

Report Server cannot do this per table (and cannot mix DirectQuery with import tables): there the published report
shows new scenarios after its scheduled refresh.
#>
param([string]$BinDir = "C:\Program Files\Microsoft Power BI Desktop RS\bin")
$ErrorActionPreference = "Stop"
$ports = Get-ChildItem (Join-Path $env:LOCALAPPDATA "Microsoft\Power BI Desktop SSRS\AnalysisServicesWorkspaces") `
            -Recurse -Filter msmdsrv.port.txt -ErrorAction SilentlyContinue |
         ForEach-Object { [IO.File]::ReadAllText($_.FullName, [Text.Encoding]::Unicode).Trim() }
if (-not $ports) { "no open Power BI Desktop"; exit 0 }
Add-Type -Path (Join-Path $BinDir "Microsoft.PowerBI.Tabular.dll")
foreach ($port in $ports) {
    $srv = New-Object Microsoft.AnalysisServices.Tabular.Server
    try {
        $srv.Connect("Data Source=localhost:$port")
        foreach ($db in $srv.Databases) {
            $t = $db.Model.Tables.Find("dim_scenario")
            if ($t) {
                $t.RequestRefresh([Microsoft.AnalysisServices.Tabular.RefreshType]::Full)
                $db.Model.SaveChanges() | Out-Null
                "refreshed dim_scenario on port $port"
            }
        }
    } catch { "port ${port}: $($_.Exception.Message)" } finally { $srv.Disconnect() }
}
