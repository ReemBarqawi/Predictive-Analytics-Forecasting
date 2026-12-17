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
  $cards += [Net.WebUtility]::HtmlEncode($h)
}
$conn.Close()
# each card in its own frame, like a Power BI visual, at two sizes: the design size and a smaller one
$row = { param($w, $h) "<div class='r'>" + (($cards | ForEach-Object { "<iframe style='width:${w}px;height:${h}px' srcdoc=""$_""></iframe>" }) -join '') + "</div>" }
$page = "<!doctype html><html><head><meta charset='utf-8'><title>Outlook cards preview</title><style>body{margin:0;background:#E6E6E6;padding:20px}.r{display:flex;gap:20px;margin-bottom:20px;align-items:flex-start}iframe{border:0;border-radius:15px;background:#fff}</style></head><body>" + (& $row 580 760) + (& $row 400 560) + "</body></html>"
[IO.File]::WriteAllText((Join-Path $dir 'preview.html'), $page, [Text.UTF8Encoding]::new($false))
