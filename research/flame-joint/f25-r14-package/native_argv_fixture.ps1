param([string]$Kit,[string]$Fixture)
$ErrorActionPreference='Stop';Set-StrictMode -Version Latest
$child=Join-Path $Kit 'R14Awake/Probe-Venus.ps1'
$tok=$null;$err=$null;$ast=[Management.Automation.Language.Parser]::ParseFile($child,[ref]$tok,[ref]$err)
if($err){throw ($err|Out-String)}
foreach($name in @('Arg','Read-GuardJson','A','S','Need','Read-WakeState','Suspend-Counters','Assert-AwakePM','Need-Awake')){
 $f=$ast.FindAll({param($x) $x -is [Management.Automation.Language.FunctionDefinitionAst] -and $x.Name -ceq $name},$true)
 if(@($f).Count -ne 1){throw "missing actual function $name"}
 . ([scriptblock]::Create($f[0].Extent.Text))
}
$script:actualArgs=@()
function Call-Adb([string[]]$Av,[string]$N,[int]$T){
 # Call the actual standalone child's token serializer, not the parent one. Check the two-arg boundaries.
 if($Av.Count -ne 2 -or $Av[0] -cne 'shell'){throw "wrong argv: $N"}
 foreach($v in $Av){$got=Arg $v;if($got -cne ('"'+$v+'"')){throw "argv quoting changed: $N"}}
 $script:actualArgs+=,$Av[1]
 if($Av[1].StartsWith('dumpsys power |')){$f='wake'}
 elseif($Av[1].StartsWith('dumpsys window policy |')){$f='keyguard'}
 elseif($Av[1].StartsWith('printf mem_sleep=')){$f=$script:actualPM}
 else{throw "unexpected command for fixture: $N"}
 return [pscustomobject]@{Code=0;Text=[IO.File]::ReadAllText((Join-Path $Fixture $f))}
}
function Must-Adb([string[]]$Av,[string]$N,[int]$T){return (Call-Adb $Av $N $T).Text.Trim()}
$script:actualPM='before';$script:pmBaseline=$null
$baseline=Suspend-Counters 'replay-original'
$parent=Join-Path $Fixture 'run';[void](New-Item -Path $parent -ItemType Directory)
$logroot=Join-Path $parent 'hardware-output';[void](New-Item -Path $logroot -ItemType Directory)
$path=Join-Path $parent 'awake-pm-baseline.json'
$baseline|ConvertTo-Json|Set-Content -LiteralPath $path -Encoding UTF8
$script:pmBaseline=Read-GuardJson (Join-Path (Split-Path -Parent $logroot) 'awake-pm-baseline.json')
Need ($null -ne $script:pmBaseline) 'baseline load failed'
Need-Awake 'actual-native-dispatch'
$script:actualPM='after'
$stopped=$false
try{Need-Awake 'actual-native-dispatch'}catch{if($_.Exception.Message -notlike 'New PM transition or failure during awake run:*'){throw};$stopped=$true}
if(!$stopped -or $script:actualArgs.Count -ne 7){throw 'expected original PM delta rejected; seven transport commands'}
if($null -ne (Read-GuardJson (Join-Path $Fixture 'missing-baseline.json'))){throw 'missing baseline accepted'}
'PASS: real child functions + its actual argv serializer on seven calls; actual R13 Awake/keyguard accepted, actual PM counter delta rejected, real parent baseline reloaded and absent file refused.'
