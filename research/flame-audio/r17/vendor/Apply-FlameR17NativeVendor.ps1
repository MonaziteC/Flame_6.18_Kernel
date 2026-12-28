# Windows PowerShell 5.1+; makes new image only, never flashes device.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Source,
      [string]$Output='.\vendor_618_v29r5_R17-native-audio-AOD.img')
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
function Get-Sha([string]$P){(Get-FileHash -LiteralPath $P -Algorithm SHA256).Hash.ToLowerInvariant()}
function Read-Exact([IO.Stream]$Stream,[byte[]]$Buffer) {
    $n=0
    while($n -lt $Buffer.Length) {
        $r=$Stream.Read($Buffer,$n,$Buffer.Length-$n)
        if($r -le 0){throw 'Unexpected EOF.'};$n+=$r
    }
}
$planPath=Join-Path $PSScriptRoot 'Flame-R17-Native-Delta.json'
$patchPath=Join-Path $PSScriptRoot 'Flame-R17-Native-OnlyChanges.bin'
if ((Get-Sha $planPath) -ne 'a7a13bcc72f443e5b06f0f40049d1503d035993fe1047be35d3823a0274c47f9'){throw 'Unexpected plan SHA.'}
$j=Get-Content -LiteralPath $planPath -Raw | ConvertFrom-Json
if ((Get-Sha $patchPath) -ne $j.patch_sha256 -or (Get-Item -LiteralPath $patchPath).Length -ne $j.patch_size){throw 'Unexpected patch SHA/size.'}
$inPath=[IO.Path]::GetFullPath((Resolve-Path -LiteralPath $Source).Path)
$outPath=if([IO.Path]::IsPathRooted($Output)){[IO.Path]::GetFullPath($Output)}else{[IO.Path]::GetFullPath((Join-Path (Get-Location).Path $Output))}
if ($inPath -ieq $outPath -or (Test-Path -LiteralPath $outPath)){throw 'Output exists or matches input; no overwrite.'}
if ((Get-Item -LiteralPath $inPath).Length -ne 941215744 -or (Get-Sha $inPath) -ne $j.base_sha256){throw 'Input must be exact verified R15-health-audio-AOD image.'}
$created=$false
try {
    $out=[IO.File]::Open($outPath,[IO.FileMode]::CreateNew,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
    $created=$true
    try {
        $src=[IO.File]::Open($inPath,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::Read)
        try{$src.CopyTo($out)}finally{$src.Dispose()}
        if($out.Length -ne $j.base_size){throw 'Copy size mismatch.'}
        $delta=[IO.File]::Open($patchPath,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::Read)
        $br=[IO.BinaryReader]::new($delta)
        try {
            $magic=[Text.Encoding]::ASCII.GetString($br.ReadBytes(8))
            [long]$size=$br.ReadUInt64();[long]$changed=$br.ReadUInt64();[long]$count=$br.ReadUInt32()
            if($magic -cne 'FR17AUD1' -or $size -ne $j.base_size -or $count -ne $j.records -or $changed -ne $j.changed_bytes){throw 'Invalid delta header.'}
            [long]$last=0;[long]$total=0
            for($r=0;$r -lt $count;$r++){
                [long]$off=$br.ReadUInt64();[int]$n=$br.ReadUInt32()
                if($n -le 0 -or $n -gt 4096 -or $off -lt $last -or $off+$n -gt $size){throw 'Invalid delta range.'}
                [byte[]]$new=$br.ReadBytes($n)
                if($new.Length -ne $n){throw 'Truncated delta.'}
                [byte[]]$old=New-Object byte[] $n
                $out.Position=$off;Read-Exact $out $old
                for($i=0;$i -lt $n;$i++){if($old[$i] -eq $new[$i]){throw 'Delta includes unchanged byte.'}}
                $out.Position=$off;$out.Write($new,0,$n)
                $last=$off+$n;$total+=$n
            }
            if($total -ne $changed -or $delta.Position -ne $delta.Length){throw 'Invalid delta length.'}
        } finally{$br.Dispose()}
        $out.Flush($true)
        if($out.Length -ne $size){throw 'Output size mismatch.'}
    } finally{$out.Dispose()}
    $sha=Get-Sha $outPath
    if($sha -ne $j.candidate_sha256){throw 'Final output SHA-256 mismatch.'}
    Write-Host "Verified new R17 native audio vendor copy: $outPath"
    Write-Host "SHA-256: $sha"
    Write-Host 'Source unchanged; no device action performed.'
} catch {
    if($created -and (Test-Path -LiteralPath $outPath)){Remove-Item -LiteralPath $outPath -Force}
    throw
}
