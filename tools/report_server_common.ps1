# Shared by tools\setup_report_server_refresh.ps1 and tools\refresh_scenarios_server.ps1 (dot-sourced).
# Report Server settings come from config.toml / config.local.toml [scenarios] (report_portal_url, report_path),
# read through pipeline/settings.py so the merge rules are the same as the pipeline's.

function Get-ReportServerSettings([string]$PortalUrl, [string]$ReportPath) {
    if (-not $PortalUrl -or -not $ReportPath) {
        $root = Split-Path -Parent $PSScriptRoot
        $py = Join-Path $root ".venv\Scripts\python.exe"
        $code = "import sys; sys.path.insert(0, r'$root\pipeline'); from settings import S; c = S.config.get('scenarios', {}); " +
                "print(c.get('report_portal_url', '')); print(c.get('report_path', ''))"
        $lines = & $py -c $code
        if (-not $PortalUrl) { $PortalUrl = $lines[0] }
        if (-not $ReportPath) { $ReportPath = $lines[1] }
    }
    if (-not $PortalUrl -or -not $ReportPath) {
        throw "Set [scenarios] report_portal_url and report_path in config.local.toml (or pass -PortalUrl and -ReportPath)."
    }
    [pscustomobject]@{ PortalUrl = $PortalUrl.TrimEnd("/"); ReportPath = $ReportPath }
}

function Get-PbiReport([string]$api, [string]$path) {
    $quoted = [Uri]::EscapeDataString($path.Replace("'", "''"))
    Invoke-RestMethod "$api/PowerBIReports(Path='$quoted')" -UseDefaultCredentials -TimeoutSec 120
}
