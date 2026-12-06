<#
Publishes (or replaces) a paginated report (.rdl) on Report Server through its REST API, with the Windows sign-in of
whoever runs it (needs Content Manager on the folder).

    powershell -ExecutionPolicy Bypass -File tools\publish_paginated.ps1 -Rdl "powerbi\paginated\Saved Scenarios.rdl"
    powershell -ExecutionPolicy Bypass -File tools\publish_paginated.ps1 -Rdl "..." -Folder "/Aman" -PortalUrl "http://server/Reports"

The portal address defaults to config [scenarios] report_portal_url. The report keeps the file's name.
Its data source is embedded in the .rdl (Windows sign-in of the viewer, no saved password).
#>
param(
    [Parameter(Mandatory = $true)][string]$Rdl,
    [string]$Folder = "/",
    [string]$PortalUrl = ""
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "report_server_common.ps1")
if (-not $PortalUrl) { $PortalUrl = (Get-ReportServerSettings -PortalUrl "" -ReportPath "/unused").PortalUrl }
$api = "$($PortalUrl.TrimEnd('/'))/api/v2.0"
$file = Get-Item $Rdl
$name = [IO.Path]::GetFileNameWithoutExtension($file.Name)
$path = ($Folder.TrimEnd('/') + "/" + $name)
$content = [Convert]::ToBase64String([IO.File]::ReadAllBytes($file.FullName))

$quoted = [Uri]::EscapeDataString($path.Replace("'", "''"))
$existing = $null
try { $existing = Invoke-RestMethod "$api/CatalogItems(Path='$quoted')" -UseDefaultCredentials -TimeoutSec 120 } catch { }
if ($existing) {
    $body = @{ "@odata.type" = "#Model.Report"; Content = $content } | ConvertTo-Json
    Invoke-RestMethod "$api/Reports($($existing.Id))" -Method Patch -Body $body -ContentType "application/json" `
        -UseDefaultCredentials -TimeoutSec 300 | Out-Null
    "Replaced $path"
} else {
    $body = @{ "@odata.type" = "#Model.Report"; Name = $name; Path = $path; Content = $content } | ConvertTo-Json
    Invoke-RestMethod "$api/CatalogItems" -Method Post -Body $body -ContentType "application/json" `
        -UseDefaultCredentials -TimeoutSec 300 | Out-Null
    "Published $path"
}
"Open: $($PortalUrl.TrimEnd('/'))/report$([Uri]::EscapeUriString($path))"
