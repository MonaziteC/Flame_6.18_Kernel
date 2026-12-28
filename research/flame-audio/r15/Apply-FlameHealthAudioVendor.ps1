# Requires Windows PowerShell 5.1+, no WSL or e2fsprogs.
# Creates a separate candidate only; never mounts, flashes or changes source.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Source,
    [string]$Output = '.\vendor_618_v29r5_R15-health-audio.img'
)
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
$Delta = Join-Path $PSScriptRoot 'Flame-R15-Health-Audio-Delta.json'
$ExpectedDelta='ff383c72c617623aeb46c2ee350e2bff2586c411a8e56b844df90e662594a6ab'
function Get-Sha([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function Convert-Hex([string]$Hex) {
    if (($Hex.Length % 2) -ne 0 -or $Hex -cnotmatch '^[0-9a-f]+$') { throw 'Invalid patch binary.' }
    $bytes=New-Object byte[] ($Hex.Length / 2)
    for($i=0;$i -lt $bytes.Length;$i++){ $bytes[$i]=[Convert]::ToByte($Hex.Substring($i*2,2),16) }
    return ,$bytes
}
function Read-Exact([System.IO.Stream]$Stream,[byte[]]$Buffer) {
    $n=0
    while($n -lt $Buffer.Length) {
        $r=$Stream.Read($Buffer,$n,$Buffer.Length-$n)
        if($r -le 0){throw 'Unexpected end of file.'};$n+=$r
    }
}
if ((Get-Sha $Delta) -ne $ExpectedDelta) { throw 'Delta SHA-256 mismatch.' }
$j=Get-Content -LiteralPath $Delta -Raw | ConvertFrom-Json
$inPath=[IO.Path]::GetFullPath((Resolve-Path -LiteralPath $Source).Path)
$outPath=if ([IO.Path]::IsPathRooted($Output)) { [IO.Path]::GetFullPath($Output) } else { [IO.Path]::GetFullPath((Join-Path (Get-Location).Path $Output)) }
if ($inPath -ieq $outPath -or (Test-Path -LiteralPath $outPath)) { throw 'Output already exists or matches input. No overwrite.' }
if ($j.base_size -ne 941215744 -or @($j.hunks).Count -ne 2) { throw 'Unexpected plan.' }
$zip=([IO.Path]::GetExtension($inPath) -ieq '.zip')
$expected=if($zip){$j.source_zip_sha256}else{$j.base_sha256}
if ((Get-Sha $inPath) -ne $expected) { throw 'Original vendor SHA-256 does not match the verified R15 baseline.' }
$created=$false
try {
    $dst=[IO.File]::Open($outPath,[IO.FileMode]::CreateNew,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
    $created=$true
    try {
        if ($zip) {
            Add-Type -AssemblyName System.IO.Compression.FileSystem
            $archive=[IO.Compression.ZipFile]::OpenRead($inPath)
            try {
                if ($archive.Entries.Count -ne 1){throw 'Unexpected ZIP contents.'}
                $entry=$archive.GetEntry('vendor_618_v29r5.img')
                if ($null -eq $entry -or $entry.Length -ne $j.base_size){throw 'Unexpected raw image entry.'}
                $src=$entry.Open()
                try{$src.CopyTo($dst)}finally{$src.Dispose()}
            } finally{$archive.Dispose()}
        } else {
            $src=[IO.File]::Open($inPath,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::Read)
            try{$src.CopyTo($dst)}finally{$src.Dispose()}
        }
        if($dst.Length -ne $j.base_size){throw 'Unexpected original raw size.'}
        $dst.Flush()
    } finally{$dst.Dispose()}
    if ((Get-Sha $outPath) -ne $j.base_sha256){throw 'Original raw SHA-256 mismatch after copying.'}
    $dst=[IO.File]::Open($outPath,[IO.FileMode]::Open,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
    try {
        foreach($h in $j.hunks) {
            [byte[]]$old=Convert-Hex $h.old
            [byte[]]$new=Convert-Hex $h.new
            [long]$offset=$h.offset
            if($offset -lt 0 -or $old.Length -ne $new.Length -or $offset+$old.Length -gt $dst.Length){throw 'Patch range is invalid.'}
            [byte[]]$actual=New-Object byte[] $old.Length
            $dst.Position=$offset;Read-Exact $dst $actual
            for($i=0;$i -lt $old.Length;$i++){if($actual[$i] -ne $old[$i]){throw 'Original block mismatch.'}}
            $dst.Position=$offset;$dst.Write($new,0,$new.Length)
        }
        $dst.Flush($true)
        if($dst.Length -ne $j.candidate_raw_size){throw 'Unexpected final image size.'}
    } finally{$dst.Dispose()}
    $actualSha=Get-Sha $outPath
    if ($actualSha -ne $j.candidate_raw_sha256){throw 'Candidate final SHA-256 mismatch.'}
    Write-Host "Verified new candidate: $outPath"
    Write-Host "SHA-256: $actualSha"
    Write-Host 'Source was not modified. Candidate is exactly the expected independent development image. No device action performed.'
} catch {
    if($created -and (Test-Path -LiteralPath $outPath)){ Remove-Item -LiteralPath $outPath -Force }
    throw
}
