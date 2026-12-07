param([int]$Port,[string]$Out)
Add-Type -Path "C:\Program Files\Microsoft Power BI Desktop RS\bin\Microsoft.PowerBI.AdomdClient.dll"
$conn = New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection("Data Source=localhost:$Port"); $conn.Open()
$q = @{
 tables='EVALUATE INFO.TABLES()'; columns='EVALUATE INFO.COLUMNS()'; measures='EVALUATE INFO.MEASURES()';
 rels='EVALUATE INFO.RELATIONSHIPS()'; parts='EVALUATE INFO.PARTITIONS()'; exprs='EVALUATE INFO.EXPRESSIONS()';
 deps='EVALUATE INFO.CALCDEPENDENCY()'; model='EVALUATE INFO.MODEL()'
}
foreach($k in $q.Keys){
 $cmd=$conn.CreateCommand(); $cmd.CommandText=$q[$k]; $r=$cmd.ExecuteReader(); $rows=@()
 while($r.Read()){ $o=[ordered]@{}; for($i=0;$i -lt $r.FieldCount;$i++){ $v=$r.GetValue($i); if($v -is [DBNull]){$v=$null}; $o[$r.GetName($i).Trim('[',']')]=$v }; $rows+=[pscustomobject]$o }
 $r.Close(); $rows | ConvertTo-Json -Depth 3 | Out-File "$Out\$k.json" -Encoding utf8; "$k $($rows.Count)"
}
$conn.Close()
