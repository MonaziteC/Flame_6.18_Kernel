# Actual Common implementation exercised with a small synthetic raw image.
param([Parameter(Mandatory)][string]$Common,[switch]$VerifyActualKit)
$ErrorActionPreference='Stop'
. $Common
if($VerifyActualKit){$lock=Get-ReleaseLock;$g=@(Get-KitGuards $lock);try{if($g.Count -ne 2){throw 'actual kit guards wrong'}}finally{foreach($k in $g){$k.Stream.Dispose()}}}
$d=Join-Path ([IO.Path]::GetTempPath()) ('r16-common-mock-'+[guid]::NewGuid().ToString('N'))
[void](New-Item -ItemType Directory -Path $d)
try{
 $script:PackageRoot=$d;$script:VendorSize=12288;$script:TargetName='target.img'
 $a=[byte[]]::new(12288);for($n=0;$n -lt $a.Length;$n++){$a[$n]=[byte]($n%251)}
 $b=[byte[]]$a.Clone();$b[0]=35;$b[8192]=21
 $base=Join-Path $d 'source.img';$target=Join-Path $d 'target.img';$delta=Join-Path $d 'delta.bin'
 [IO.File]::WriteAllBytes($base,$a);[IO.File]::WriteAllBytes($target,$b)
 $as=(Get-FileHash $base -Algorithm SHA256).Hash.ToLowerInvariant();$bs=(Get-FileHash $target -Algorithm SHA256).Hash.ToLowerInvariant();Remove-Item $target
 $f=[IO.File]::Open($delta,[IO.FileMode]::CreateNew);try{foreach($off in @(0,8192)){$f.Write([BitConverter]::GetBytes([uint32]$off),0,4);$f.Write($b,$off,4096)}}finally{$f.Dispose()}
 $ds=(Get-FileHash $delta -Algorithm SHA256).Hash.ToLowerInvariant()
 $script:VendorSHA=$bs;$script:Sources=@{R15=@{Hash=$as;Name='source.img';Delta='delta.bin';DeltaHash=$ds;DeltaBytes=8200;Records=2}}
 New-R16Vendor $base
 if((Get-FileHash $target -Algorithm SHA256).Hash.ToLowerInvariant() -cne $bs -or (Get-FileHash $base -Algorithm SHA256).Hash.ToLowerInvariant() -cne $as){throw 'reconstruction or source changed'}
 New-R16Vendor $base
 # Existing wrong target must not be overwritten.
 [IO.File]::WriteAllBytes($target,$a);$failed=$false;try{New-R16Vendor $base}catch{$failed=$true}
 if(!$failed -or (Get-FileHash $target -Algorithm SHA256).Hash.ToLowerInvariant() -cne $as){throw 'wrong target overwritten'}
 Remove-Item $target
 # Reversed records and duplicate offsets rejected, no destination.
 foreach($offsets in @(@(8192,0),@(0,0))){
  $f=[IO.File]::Open($delta,[IO.FileMode]::Create);try{foreach($off in $offsets){$f.Write([BitConverter]::GetBytes([uint32]$off),0,4);$f.Write($b,$off,4096)}}finally{$f.Dispose()}
  $script:Sources.R15.DeltaHash=(Get-FileHash $delta -Algorithm SHA256).Hash.ToLowerInvariant()
  $failed=$false;try{New-R16Vendor $base}catch{$failed=$true};if(!$failed -or (Test-Path $target)){throw 'invalid delta accepted'}
 }
 if($VerifyActualKit){'PASS actual paired release/RAM guards'}
 'PASS: reversible synthetic reconstruction, source unchanged, existing valid reuse, invalid destination preservation, reversed and duplicate records reject'
}finally{Remove-Item -LiteralPath $d -Recurse -Force}
