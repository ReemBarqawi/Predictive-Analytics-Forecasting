<#
Starts the scenario save service (pipeline/save_service.py): the What-If page's "Save as scenario" button sends the
slider values here, and it adds them to dbo.Scenarios. Leave the window open while people save; Ctrl+C stops it.

    powershell -ExecutionPolicy Bypass -File tools\start_save_service.ps1            # Oracle data
    powershell -ExecutionPolicy Bypass -File tools\start_save_service.ps1 -Source synthetic

The report's button uses [scenarios] save_url (config.local.toml on this computer: http://localhost:8050/save).
#>
param([string]$Source = "oracle")
$root = Split-Path -Parent $PSScriptRoot
$env:AMAN_SOURCE = $Source
& (Join-Path $root ".venv\Scripts\python.exe") (Join-Path $root "pipeline\save_service.py")
