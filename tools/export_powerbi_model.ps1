<#
Plan G9: the Power BI model in git. Run after every change to the model, then commit powerbi/model and powerbi/report.

    powershell -ExecutionPolicy Bypass -File tools\export_powerbi_model.ps1
    powershell -ExecutionPolicy Bypass -File tools\export_powerbi_model.ps1 -Pbix "D:\other.pbix"

What it writes (read only on the model; nothing in Power BI changes):
  powerbi/model/   the semantic model as TMDL (tables, columns, measures, Power Query, relationships), from the
                   Power BI Desktop that is open. The DataFolder parameter (a per-machine path) is written as a
                   placeholder; set it in Power BI after rebuilding a model from these files.
  powerbi/report/layout.json   the report pages and visuals from the saved .pbix, as readable JSON (each visual's
                   settings unpacked) for history and review. It is a record, not a file Power BI can open.

Needs Power BI Desktop (Report Server edition) open with the model, and the .pbix saved: the model is read from
the open Desktop, the report from the saved file.
#>
param(
    [string]$Pbix = (Join-Path $env:USERPROFILE "Desktop\clean model.pbix"),
    [string]$BinDir = "C:\Program Files\Microsoft Power BI Desktop RS\bin"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$modelDir = Join-Path $root "powerbi\model"
$reportDir = Join-Path $root "powerbi\report"

# --- the open Desktop's port (one open model expected)
$ports = Get-ChildItem (Join-Path $env:LOCALAPPDATA "Microsoft\Power BI Desktop SSRS\AnalysisServicesWorkspaces") `
            -Recurse -Filter msmdsrv.port.txt -ErrorAction SilentlyContinue |
         ForEach-Object { [IO.File]::ReadAllText($_.FullName, [Text.Encoding]::Unicode).Trim() }
if (-not $ports) { throw "No open Power BI Desktop found: open the model first." }
if (@($ports).Count -gt 1) { throw "More than one Power BI Desktop is open (ports $($ports -join ', ')): keep only the model's." }

# --- model as TMDL
Add-Type -Path (Join-Path $BinDir "Microsoft.PowerBI.Tabular.dll")
$srv = New-Object Microsoft.AnalysisServices.Tabular.Server
$srv.Connect("Data Source=localhost:$ports")
try {
    $db = $srv.Databases[0]
    if (Test-Path $modelDir) { Remove-Item $modelDir -Recurse -Force }   # deleted tables / measures must disappear too
    [Microsoft.AnalysisServices.Tabular.TmdlSerializer]::SerializeDatabaseToFolder($db, $modelDir)
} finally { $srv.Disconnect() }

# the data folder is per machine: keep the path out of git
$expr = Join-Path $modelDir "expressions.tmdl"
$text = [IO.File]::ReadAllText($expr)
$text = [regex]::Replace($text, '(expression DataFolder = )"[^"]*"', '$1"<set per machine: the folder holding 02_facts and 03_dims>"')
[IO.File]::WriteAllText($expr, $text, (New-Object Text.UTF8Encoding $false))

# --- report layout from the saved .pbix
if (-not (Test-Path $Pbix)) { throw "Report file not found: $Pbix" }
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [IO.Compression.ZipFile]::OpenRead($Pbix)
try {
    $entry = $zip.GetEntry("Report/Layout")
    $reader = New-Object IO.StreamReader($entry.Open(), [Text.Encoding]::Unicode)
    $layoutText = $reader.ReadToEnd(); $reader.Close()
} finally { $zip.Dispose() }
New-Item -ItemType Directory -Force $reportDir | Out-Null
$tmp = Join-Path $reportDir "layout.raw.json"
[IO.File]::WriteAllText($tmp, $layoutText, (New-Object Text.UTF8Encoding $false))
# unpack the JSON-in-a-string settings and indent, with Python (the project's own interpreter)
$py = Join-Path $root ".venv\Scripts\python.exe"
$code = @'
import json, sys
src, dst = sys.argv[1], sys.argv[2]
def unpack(o):
    if isinstance(o, dict):
        return {k: unpack(v) for k, v in o.items()}
    if isinstance(o, list):
        return [unpack(v) for v in o]
    if isinstance(o, str) and o[:1] in "[{":
        try:
            return unpack(json.loads(o))
        except ValueError:
            return o
    return o
layout = unpack(json.load(open(src, encoding="utf-8")))
json.dump(layout, open(dst, "w", encoding="utf-8", newline="\n"), indent=1, ensure_ascii=False, sort_keys=True)
print(f"report: {len(layout['sections'])} pages, {sum(len(s['visualContainers']) for s in layout['sections'])} visuals")
'@
# (a file, not -c: Windows PowerShell 5.1 drops the quotes inside a native command's arguments)
$pyFile = Join-Path ([IO.Path]::GetTempPath()) "export_powerbi_layout.py"
[IO.File]::WriteAllText($pyFile, $code, (New-Object Text.UTF8Encoding $false))
& $py -I $pyFile $tmp (Join-Path $reportDir "layout.json")
$rc = $LASTEXITCODE
Remove-Item $pyFile, $tmp
if ($rc -ne 0) { throw "layout export failed" }

$n = (Get-ChildItem $modelDir -Recurse -File).Count
"model: $n TMDL files in powerbi\model (from the open Desktop, port $ports)"
"report saved: " + (Get-Item $Pbix).LastWriteTime.ToString("yyyy-MM-dd HH:mm") + " ($Pbix)"
