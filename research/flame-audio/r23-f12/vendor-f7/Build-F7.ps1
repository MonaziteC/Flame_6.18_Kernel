[CmdletBinding()]
param([string]$Source)

$ErrorActionPreference = 'Stop'
# Windows PowerShell 5.1: resolve script directory only AFTER parameter binding.
$Here = $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($Here)) {
    $scriptPath = $MyInvocation.MyCommand.Path
    if ([string]::IsNullOrWhiteSpace($scriptPath)) { throw 'Run this saved script using powershell -File.' }
    $Here = [IO.Path]::GetDirectoryName([IO.Path]::GetFullPath($scriptPath))
}
if ([string]::IsNullOrWhiteSpace($Source)) {
    $Source = Join-Path $Here 'vendor_Flame_R23-F6.img'
}
$srcHash = 'ab5a7da5bccbd081ed6b4e4e60fe4754f576b31999018cfa3a15779f839c67e1'
$dstHash = '2851d1cf1b3cb99afa60f2edc7721486b9d369a1f764f89ca8640196ca604d06'
[long]$size = 941215744
$dest = Join-Path $Here 'vendor_Flame_R23-F7.img'

function Verify-Exact([string]$Path, [long]$Size, [string]$Hash) {
    if (!(Test-Path -LiteralPath $Path -PathType Leaf)) { throw "Required file missing: $Path" }
    if ((Get-Item -LiteralPath $Path).Length -ne $Size) { throw "Wrong file length: $Path" }
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ine $Hash) { throw "SHA-256 mismatch: $Path. No device action performed." }
}

$sourcePath = (Resolve-Path -LiteralPath $Source).Path
if ([string]::Equals([IO.Path]::GetFullPath($sourcePath), [IO.Path]::GetFullPath($dest), [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Source and destination must be different files.'
}
Verify-Exact $sourcePath $size $srcHash
if (Test-Path -LiteralPath $dest) {
    Verify-Exact $dest $size $dstHash
    Verify-Exact $sourcePath $size $srcHash
    Write-Host "VERIFIED existing image: $dest" -ForegroundColor Green
    Write-Host "SHA-256: $dstHash"
    Write-Host 'Original source preserved. No device action performed.'
    return
}

$tmp = $dest + '.' + [Guid]::NewGuid().ToString('N') + '.partial'
$created = $false
try {
    $sourceStream = [IO.File]::Open($sourcePath, 'Open', 'Read', 'Read')
    try {
        $out = [IO.File]::Open($tmp, 'CreateNew', 'Write', 'None')
        $created = $true
        try {
            $sourceStream.CopyTo($out)
            $out.Flush($true)
        } finally { $out.Dispose() }
    } finally { $sourceStream.Dispose() }

    Verify-Exact $tmp $size $srcHash
    $stream = [IO.File]::Open($tmp, 'Open', 'ReadWrite', 'None')
    try {
        $stream.Position = 68583843
        $data = [Convert]::FromBase64String('ICAgIDx2b2x1bWUgc3RyZWFtPSJBVURJT19TVFJFQU1fQVNTSVNUQU5UIiBkZXZpY2VDYXRlZ29yeT0iREVWSUNFX0NBVEVHT1JZX0hFQURTRVQiPgogICAgICAgIDxwb2ludD4xLC01ODAwPC9wb2ludD4KICAgICAgICA8cG9pbnQ+MjAsLTQwMDA8L3BvaW50PgogICAgICAgIDxwb2ludD42MCwtMTcwMDwvcG9pbnQ+CiAgICAgICAgPHBvaW50PjEwMCwwPC9wb2ludD4KICAgIDwvdm9sdW1lPgogICAgPHZvbHVtZSBzdHJlYW09IkFVRElPX1NUUkVBTV9BU1NJU1RBTlQiIGRldmljZUNhdGVnb3J5PSJERVZJQ0VfQ0FURUdPUllfU1BFQUtFUiI+CiAgICAgICAgPHBvaW50PjEsLTU4MDA8L3BvaW50PgogICAgICAgIDxwb2ludD4yMCwtNDAwMDwvcG9pbnQ+CiAgICAgICAgPHBvaW50PjYwLC0xNzAwPC9wb2ludD4KICAgICAgICA8cG9pbnQ+MTAwLDA8L3BvaW50PgogICAgPC92b2x1bWU+CiAgICA8dm9sdW1lIHN0cmVhbT0iQVVESU9fU1RSRUFNX0FTU0lTVEFOVCIgZGV2aWNlQ2F0ZWdvcnk9IkRFVklDRV9DQVRFR09SWV9FQVJQSUVDRSI+CiAgICAgICAgPHBvaW50PjEsLTU4MDA8L3BvaW50PgogICAgICAgIDxwb2ludD4yMCwtNDAwMDwvcG9pbnQ+CiAgICAgICAgPHBvaW50PjYwLC0xNzAwPC9wb2ludD4KICAgICAgICA8cG9pbnQ+MTAwLDA8L3BvaW50PgogICAgPC92b2x1bWU+CiAgICA8dm9sdW1lIHN0cmVhbT0iQVVESU9fU1RSRUFNX0FTU0lTVEFOVCIgZGV2aWNlQ2F0ZWdvcnk9IkRFVklDRV9DQVRFR09SWV9FWFRfTUVESUEiPgogICAgICAgIDxwb2ludD4xLC01ODAwPC9wb2ludD4KICAgICAgICA8cG9pbnQ+MjAsLTQwMDA8L3BvaW50PgogICAgICAgIDxwb2ludD42MCwtMTcwMDwvcG9pbnQ+CiAgICAgICAgPHBvaW50PjEwMCwwPC9wb2ludD4KICAgIDwvdm9sdW1lPgogICAgPHZvbHVtZSBzdHJlYW09IkFVRElPX1NUUkVBTV9BU1NJU1RBTlQiIGRldmljZUNhdGVnb3J5PSJERVZJQ0VfQ0FURUdPUllfSEVBUklOR19BSUQiPgogICAgICAgIDxwb2ludD4xLC0xMjcwMDwvcG9pbnQ+CiAgICAgICAgPHBvaW50PjIwLC04MDAwPC9wb2ludD4KICAgICAgICA8cG9pbnQ+NjAsLTQwMDA8L3BvaW50PgogICAgICAgIDxwb2ludD4xMDAsMDwvcG9pbnQ+CiAgICA8L3ZvbHVtZT4KPC92b2x1bWVzPgoK')
        $stream.Write($data,0,$data.Length)
        $stream.Position = 134269188
        $data = [Convert]::FromBase64String('FzYAAA==')
        $stream.Write($data,0,$data.Length)
        $stream.Flush($true)
    } finally { $stream.Dispose() }
    Verify-Exact $tmp $size $dstHash
    Verify-Exact $sourcePath $size $srcHash
    [IO.File]::Move($tmp,$dest)
    Write-Host "Verified F7 $dest SHA256 $dstHash"
    Write-Host 'Original F6 retained. No device command executed.'
} finally {
    if ($created -and (Test-Path -LiteralPath $tmp -PathType Leaf)) { Remove-Item -LiteralPath $tmp -Force }
}
