[CmdletBinding()]
param([string]$Source)
$ErrorActionPreference='Stop'
# Windows PowerShell 5.1 may not populate $PSScriptRoot during param binding.
$scriptDir = Split-Path -LiteralPath $MyInvocation.MyCommand.Path
if ([string]::IsNullOrWhiteSpace($scriptDir)) { throw 'Run this script using powershell.exe -File.' }
if ([string]::IsNullOrWhiteSpace($Source)) {
 $Source = Join-Path $scriptDir 'vendor_618_v29r5_R17-native-audio-AOD.img'
}
if (-not (Test-Path -LiteralPath $Source -PathType Leaf)) {
 throw "R17 vendor image missing: $Source"
}
$inputHash='ce0eb118e47965b20998109c671826acc980233d9cf424fc91b12a8aea00da88'
$newHash='3b5e56e51aa715ea3e12e3c9f70952537e763195c298cf47b7d31e369cd9e4dc'
$deltaHash='174093ca3698bd086530e45a4abd5d20b252598060b518c014930cad2720738b'
$size=941215744
$delta=Join-Path $scriptDir 'R21.delta.gz'
$dest=Join-Path $scriptDir 'vendor_Flame_R21-Rebuild.img'
function Verify-LocalFile($file,$sha) {
 if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ine $sha) {throw "SHA256 mismatch: $file"}
}
Verify-LocalFile $Source $inputHash
Verify-LocalFile $delta $deltaHash
if (Test-Path -LiteralPath $dest) {Verify-LocalFile $dest $newHash;Write-Host "Already verified $dest";exit 0}
$tmp=$dest+'.'+[Guid]::NewGuid().ToString('N')+'.partial'
try {
 [IO.File]::Copy((Resolve-Path -LiteralPath $Source).Path,$tmp,$false)
 Verify-LocalFile $tmp $inputHash
 $stream=[IO.File]::Open($tmp,'Open','ReadWrite','None')
 try {
  $raw=[IO.File]::OpenRead($delta)
  try {
   $gz=[IO.Compression.GZipStream]::new($raw,[IO.Compression.CompressionMode]::Decompress)
   $rd=[IO.BinaryReader]::new($gz)
   try {
    [long]$prev=0
    for($i=0;$i -lt 66333;$i++){
     [long]$offset=$rd.ReadUInt32()
     [int]$n=$rd.ReadUInt32()
     if($offset -lt $prev -or $n -lt 1 -or $n -gt 1048576 -or ($offset+$n) -gt $size){throw 'Invalid delta'}
     $buf=$rd.ReadBytes($n)
     if($buf.Length -ne $n){throw 'Incomplete delta'}
     $stream.Position=$offset
     $stream.Write($buf,0,$n)
     $prev=$offset+$n
    }
    if($gz.ReadByte() -ne -1){throw 'Unexpected delta tail'}
    $stream.Flush($true)
   } finally {$rd.Dispose();$gz.Dispose()}
  } finally {$raw.Dispose()}
 } finally {$stream.Dispose()}
 Verify-LocalFile $tmp $newHash
 [IO.File]::Move($tmp,$dest)
 Write-Host "VERIFIED $dest" -ForegroundColor Green
 Write-Host "SHA256 $newHash"
 Write-Host 'Original preserved. No device command executed.'
} finally {if(Test-Path -LiteralPath $tmp){Remove-Item -LiteralPath $tmp}}
