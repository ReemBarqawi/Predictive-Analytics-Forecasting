# Adds the Claims drivers page's switch table and measures (measures.json) to the open Power BI Desktop model.
# Port: %LOCALAPPDATA%\Microsoft\Power BI Desktop SSRS\AnalysisServicesWorkspaces\*\Data\msmdsrv.port.txt
param([Parameter(Mandatory)][int]$Port)
$ErrorActionPreference = 'Stop'
$bin = 'C:\Program Files\Microsoft Power BI Desktop RS\bin'
[void][Reflection.Assembly]::LoadFrom("$bin\Microsoft.AnalysisServices.Server.Tabular.dll")
$items = [IO.File]::ReadAllText("$PSScriptRoot\measures.json") | ConvertFrom-Json
$srv = New-Object Microsoft.AnalysisServices.Tabular.Server
$srv.Connect("Data Source=localhost:$Port")
$model = $srv.Databases[0].Model
# the page's slicer: With / Without large claims
if ($null -eq $model.Tables.Find('CD Large Claims')) {
  $t = New-Object Microsoft.AnalysisServices.Tabular.Table
  $t.Name = 'CD Large Claims'; $t.LineageTag = [guid]::NewGuid().ToString()
  $t.Description = 'Claims drivers page slicer: With or Without large claims (the part of each claim above its limit).'
  $p = New-Object Microsoft.AnalysisServices.Tabular.Partition
  $p.Name = 'CD Large Claims'
  $src = New-Object Microsoft.AnalysisServices.Tabular.CalculatedPartitionSource
  $src.Expression = 'DATATABLE ( "Large claims", STRING, "Order", INTEGER, { { "With", 1 }, { "Without", 2 } } )'
  $p.Source = $src; $t.Partitions.Add($p); $model.Tables.Add($t)
  $model.SaveChanges() | Out-Null
  $model.RequestRefresh([Microsoft.AnalysisServices.Tabular.RefreshType]::Calculate); $model.SaveChanges() | Out-Null
  $t = $model.Tables['CD Large Claims']
  $t.Columns['Large claims'].SortByColumn = $t.Columns['Order']; $t.Columns['Order'].IsHidden = $true
}
$mt = $model.Tables['measures table']
foreach ($i in $items) {
  $m = $mt.Measures.Find($i.name)
  if ($null -eq $m) {
    $m = New-Object Microsoft.AnalysisServices.Tabular.Measure
    $m.Name = $i.name; $m.LineageTag = [guid]::NewGuid().ToString(); $mt.Measures.Add($m)
  }
  $m.Expression = $i.expr; $m.Description = $i.desc; $m.DisplayFolder = '14 Claims Drivers'
  if ($i.fmt) { $m.FormatString = $i.fmt }
}
$model.SaveChanges() | Out-Null
$bad = @($mt.Measures | Where-Object { $_.DisplayFolder -eq '14 Claims Drivers' -and "$($_.State)" -ne 'Ready' })
"applied $($items.Count); not ready: $($bad.Count)"
$bad | ForEach-Object { $_.Name + ': ' + $_.ErrorMessage }
$srv.Disconnect()
