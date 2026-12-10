param([int]$Port = 51162)
# Runs each Outlook card measure (as a query-defined measure, nothing written to the model)
# and writes the HTML it returns into preview.html, three cards side by side.
$dir = $PSScriptRoot
Add-Type -Path "C:\Program Files\Microsoft Power BI Desktop RS\bin\Microsoft.PowerBI.AdomdClient.dll"
$conn = New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection("Data Source=localhost:$Port"); $conn.Open()
$m = Get-Content (Join-Path $dir 'outlook_measures.json') -Raw -Encoding utf8 | ConvertFrom-Json
$cards = @()
foreach ($p in $m.PSObject.Properties) {
  $dax = "DEFINE MEASURE 'measures table'[__card] = $($p.Value)`nEVALUATE ROW ( ""h"", [__card] )"
  $cmd = $conn.CreateCommand(); $cmd.CommandText = $dax
  $sw = [Diagnostics.Stopwatch]::StartNew()
  try { $r = $cmd.ExecuteReader(); $null = $r.Read(); $h = "$($r.GetValue(0))"; $r.Close(); $sw.Stop()
        "{0,-26} OK {1,5} ms {2,6} chars" -f $p.Name, $sw.ElapsedMilliseconds, $h.Length }
  catch { "{0,-26} ERROR {1}" -f $p.Name, $_.Exception.Message; $h = "<pre>error</pre>" }
  $cards += "<div class='v'>$h</div>"
}
$conn.Close()
$page = "<!doctype html><html><head><meta charset='utf-8'><title>Outlook cards preview</title><style>body{margin:0;background:#E6E6E6;padding:20px;display:flex;gap:20px}.v{width:580px;height:760px;border-radius:15px;overflow:hidden;background:#fff}</style></head><body>" + ($cards -join '') + "</body></html>"
[IO.File]::WriteAllText((Join-Path $dir 'preview.html'), $page, [Text.UTF8Encoding]::new($false))
