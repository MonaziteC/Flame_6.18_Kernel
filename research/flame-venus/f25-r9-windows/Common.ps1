# Requires Windows PowerShell 5.1+; shared fail-closed offline/fastboot helpers.
Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'
$script:PackageRoot = $PSScriptRoot
$script:FinalLockSHA = '@FINAL_LOCK_SHA256@'
[long]$script:VendorSize = 941215744
$script:VendorSHA = 'f87912ca40bccb2f6b686c189f8ae05501c944bbe681c9233b17946755e27fe9'
$script:TargetName = 'vendor_Flame_R23-F25-Camera-SSC-R9-DIAGNOSTIC.img'
$script:LoaderSHA = '0d59ef26bbf70e63d68a53dd1d30cab0590c1a7315c6183d2a0a216bb731badc'
$script:Sources = @{
    R7 = @{ Hash='be1d41f0f6f2a670fd80a9003e4611934d1d8ce1ed8ea72dd0ae9f6dc9669b53'; Name='vendor_Flame_R23-F25-Camera-SSC-R7.img'; Delta='r7-to-r9.delta.bin'; DeltaHash='a9ff607830de9624badd0a53e3e568b83d691e5bca58a8d79b1b941e1262865d'; DeltaBytes=2583000; Records=630 }
    R8 = @{ Hash='22a7835cc9990e2847331b698c2ddf7f8ee7c6a85288d9fe32d178a12fceac24'; Name='vendor_Flame_R23-F25-Camera-SSC-R8.img'; Delta='r8-to-r9.delta.bin'; DeltaHash='6cc508aac0794d22e8e3fa44105d366d90b3a3857b16496c9d0f529a116ad1e5'; DeltaBytes=2599400; Records=634 }
}

function Get-StreamSHA([IO.Stream]$Stream) {
    $h=[Security.Cryptography.SHA256]::Create()
    try {
        $Stream.Position=0
        return [BitConverter]::ToString($h.ComputeHash($Stream)).Replace('-','').ToLowerInvariant()
    } finally { $Stream.Position=0; $h.Dispose() }
}
function Open-ExactFile([string]$Path,[string]$SHA,[long]$Length) {
    if ($SHA -cnotmatch '^[0-9a-f]{64}$' -or $Length -le 0) { throw 'Invalid expected file digest/size.' }
    if (!(Test-Path -LiteralPath $Path -PathType Leaf)) { throw "Required file missing: $Path" }
    $f=[IO.File]::Open($Path,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::Read)
    try {
        if ($f.Length -ne $Length -or (Get-StreamSHA $f) -cne $SHA) { throw "Wrong exact size or SHA256: $Path" }
        return $f
    } catch { $f.Dispose(); throw }
}
function Assert-Fields($Object,[string[]]$Fields) {
    if ($null -eq $Object -or (@($Object.PSObject.Properties.Name | Sort-Object) -join ',') -cne (@($Fields | Sort-Object) -join ',')) { throw 'Invalid release lock schema.' }
}
function Get-ReleaseLock {
    # The source template never executes. Release integrator pins the exact JSON digest
    # once the separately reviewed final boot images have been validated.
    if ($script:FinalLockSHA -cnotmatch '^[0-9a-f]{64}$') { throw 'UNFINALIZED R9 source template. No build, flash, or boot permitted.' }
    $path=Join-Path $script:PackageRoot 'release-lock.json'
    if (!(Test-Path -LiteralPath $path -PathType Leaf)) { throw 'Missing final release-lock.json; STOP.' }
    $len=(Get-Item -LiteralPath $path).Length
    if ($len -lt 100 -or $len -gt 8192) { throw 'Invalid release lock length.' }
    $g=Open-ExactFile $path $script:FinalLockSHA $len
    try {
        $reader=[IO.StreamReader]::new($g,[Text.Encoding]::UTF8,$true,4096,$true)
        try { $lock=$reader.ReadToEnd() | ConvertFrom-Json -ErrorAction Stop } finally { $reader.Dispose() }
    } finally { $g.Dispose() }
    Assert-Fields $lock @('format','status','kernel_release','vendor','sources','kit')
    if ($lock.format -ne 1 -or $lock.status -cne 'R9_DIAGNOSTIC_LOCKED' -or $lock.kernel_release -cnotmatch '^[A-Za-z0-9._+\-]{1,120}$' -or $lock.kernel_release -cnotmatch 'f25-r9(?:-|$)') { throw 'Wrong final lock version or kernel release.' }
    Assert-Fields $lock.vendor @('bytes','sha256')
    if ($lock.vendor.bytes -ne $script:VendorSize -or $lock.vendor.sha256 -cne $script:VendorSHA) { throw 'Wrong R9 vendor lock.' }
    Assert-Fields $lock.sources @('R7','R8')
    foreach ($key in @('R7','R8')) {
        $pin=$script:Sources[$key];$e=$lock.sources.$key
        Assert-Fields $e @('sha256','delta_sha256','delta_bytes','records')
        if ($e.sha256 -cne $pin.Hash -or $e.delta_sha256 -cne $pin.DeltaHash -or $e.delta_bytes -ne $pin.DeltaBytes -or $e.records -ne $pin.Records) { throw "Wrong $key delta lock." }
    }
    Assert-Fields $lock.kit @('1-loader.img','2-ram.img')
    foreach ($n in @('1-loader.img','2-ram.img')) {
        $e=$lock.kit.$n
        Assert-Fields $e @('bytes','sha256')
        if ($e.sha256 -cnotmatch '^[0-9a-f]{64}$' -or $e.bytes -le 0 -or $e.bytes -gt 268435456) { throw "Invalid boot image lock: $n" }
    }
    if ($lock.kit.'1-loader.img'.sha256 -cne $script:LoaderSHA -or $lock.kit.'1-loader.img'.bytes -ne 610304) { throw 'Original U-Boot loader lock changed; STOP.' }
    if ($lock.kit.'2-ram.img'.sha256 -ceq '4bdd74448adb1ab9a36cabdadeaf0f81efa1ce8c84d71b1c598c11f25cdeb5c8') { throw 'Old R7 RAM image is not the matched R9 kit.' }
    return $lock
}
function Get-KitGuards($Lock) {
    $items=@()
    try {
        foreach ($name in @('1-loader.img','2-ram.img')) {
            $path=Join-Path (Join-Path $script:PackageRoot 'kit') $name
            $e=$Lock.kit.$name
            $g=Open-ExactFile $path $e.sha256 ([long]$e.bytes)
            $items+= [pscustomobject]@{ Path=$path; Hash=$e.sha256; Length=[long]$e.bytes; Stream=$g }
        }
        return $items
    } catch { foreach ($item in $items) { $item.Stream.Dispose() }; throw }
}
function Read-Exact([IO.Stream]$Stream,[byte[]]$Buffer,[int]$Count) {
    [int]$done=0
    while ($done -lt $Count) {
        $n=$Stream.Read($Buffer,$done,$Count-$done)
        if ($n -le 0) { throw 'Unexpected end of file.' }
        $done+=$n
    }
}
function Read-DeltaOffset([IO.Stream]$Delta,[byte[]]$Record,[long]$Last) {
    if ($Delta.Position -eq $Delta.Length) { return [long]-1 }
    Read-Exact $Delta $Record 4100
    [long]$next=[BitConverter]::ToUInt32($Record,0)
    if ($next -le $Last -or ($next % 4096) -ne 0 -or ($next+4096) -gt $script:VendorSize) { throw 'Bad, duplicate, unsorted, or out-of-range delta offset.' }
    return $next
}
function Resolve-OriginalVendor([string]$Path,[string]$Requested='') {
    if ([string]::IsNullOrWhiteSpace($Path)) {
        $found=@()
        foreach ($key in @('R8','R7')) {
            if ($Requested -and $Requested -cne $key) { continue }
            $name=$script:Sources[$key].Name
            foreach ($candidate in @((Join-Path $script:PackageRoot $name),(Join-Path (Join-Path (Split-Path -Parent $script:PackageRoot) ("Flame-"+$key)) $name))) {
                if (Test-Path -LiteralPath $candidate -PathType Leaf) { $found+=$candidate }
            }
        }
        if ($found.Count -eq 1) { $Path=$found[0] }
        else { $Path=(Read-Host "Drag the original R7 or R8 vendor .img here ($Requested) and press Enter").Trim().Trim('"').Trim("'") }
    }
    if ([string]::IsNullOrWhiteSpace($Path) -or !(Test-Path -LiteralPath $Path -PathType Leaf)) { throw 'Missing ORIGINAL vendor image. No operation performed.' }
    $p=(Resolve-Path -LiteralPath $Path -ErrorAction Stop).ProviderPath
    return $p
}
function Open-OriginalVendor([string]$Path,[string]$Requested='') {
    $p=Resolve-OriginalVendor $Path $Requested
    $f=[IO.File]::Open($p,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::Read)
    try {
        if ($f.Length -ne $script:VendorSize) { throw 'Original vendor raw size mismatch.' }
        $hash=Get-StreamSHA $f
        $key=''
        foreach ($k in @('R7','R8')) { if ($hash -ceq $script:Sources[$k].Hash) { $key=$k } }
        if (!$key -or ($Requested -and $key -cne $Requested)) { throw 'Wrong original vendor. Only exact R7 or R8 SHA256 is accepted.' }
        return [pscustomobject]@{ Path=$p; Name=$key; Hash=$hash; Stream=$f }
    } catch { $f.Dispose(); throw }
}
function New-R9Vendor([string]$OldVendor) {
    if (![BitConverter]::IsLittleEndian) { throw 'Unsupported host byte order.' }
    $original=Open-OriginalVendor $OldVendor
    $d=$null;$writer=$null;$tmp=$null;$ownTmp=$false
    try {
        $pin=$script:Sources[$original.Name]
        $d=Open-ExactFile (Join-Path $script:PackageRoot $pin.Delta) $pin.DeltaHash $pin.DeltaBytes
        if (($d.Length % 4100) -ne 0 -or ($d.Length/4100) -ne $pin.Records) { throw 'Bad delta record layout.' }
        $dest=Join-Path $script:PackageRoot $script:TargetName
        if (Test-Path -LiteralPath $dest) {
            $verified=Open-ExactFile $dest $script:VendorSHA $script:VendorSize
            try { Write-Host "Already verified exact R9 diagnostic image: $dest" } finally { $verified.Dispose() }
            return
        }
        $tmp=Join-Path $script:PackageRoot ([guid]::NewGuid().ToString('N')+'.r9.tmp')
        $writer=[IO.File]::Open($tmp,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
        $ownTmp=$true
        $block=[byte[]]::new(4096);$record=[byte[]]::new(4100)
        [long]$next=Read-DeltaOffset $d $record -1
        [int]$used=0
        Write-Host "Reconstructing ONLY R9 from exact $($original.Name). Keep original image; allow at least 1.1 GB free."
        for ([long]$off=0;$off -lt $script:VendorSize;$off+=4096) {
            Read-Exact $original.Stream $block 4096
            if ($next -eq $off) {
                $different=$false
                for ($i=0;$i -lt 4096;$i++) { if ($block[$i] -ne $record[$i+4]) { $different=$true; break } }
                if (!$different) { throw 'Redundant delta record.' }
                $writer.Write($record,4,4096)
                $used++
                $next=Read-DeltaOffset $d $record $off
            } else {
                if ($next -ge 0 -and $next -lt $off) { throw 'Missed delta record.' }
                $writer.Write($block,0,4096)
            }
        }
        if ($next -ne -1 -or $used -ne $pin.Records -or $original.Stream.Position -ne $script:VendorSize -or $d.Position -ne $d.Length -or $writer.Length -ne $script:VendorSize) { throw 'Incomplete reconstruction.' }
        $writer.Flush($true);$writer.Dispose();$writer=$null
        $g=Open-ExactFile $tmp $script:VendorSHA $script:VendorSize
        $g.Dispose()
        # Move never overwrites. Preserve any previous image, even if invalid.
        [IO.File]::Move($tmp,$dest);$ownTmp=$false
        $g=Open-ExactFile $dest $script:VendorSHA $script:VendorSize
        try { Write-Host "VERIFIED R9 $script:VendorSHA : $dest" } finally { $g.Dispose() }
    } finally {
        if ($null -ne $writer) { $writer.Dispose() }
        if ($ownTmp -and (Test-Path -LiteralPath $tmp -PathType Leaf)) { Remove-Item -LiteralPath $tmp -Force }
        if ($null -ne $d) { $d.Dispose() }
        $original.Stream.Dispose()
    }
}

function Set-FastbootTool {
    # No PATH search or implicit Android serial. ZIP is under platform-tools\Flame-R9.
    Remove-Item Env:ANDROID_SERIAL -ErrorAction SilentlyContinue
    $p=Join-Path (Split-Path -Parent $script:PackageRoot) 'fastboot.exe'
    if (!(Test-Path -LiteralPath $p -PathType Leaf)) { throw 'Use the existing platform-tools folder (fastboot.exe one directory above Flame-R9).' }
    $script:FastbootPath=(Resolve-Path -LiteralPath $p).ProviderPath
}
function Quote-ProcessArg([string]$Value) {
    if ($Value -match '[\x00-\x1f"]') { throw 'Unsafe process argument.' }
    # Absolute .img paths cannot end with backslash; quote Windows paths with spaces.
    if ($Value -match '\s' -or !$Value) { return '"'+($Value -replace '(\\+)$','$1$1')+'"' }
    return $Value
}
function Invoke-Fastboot([string[]]$Arguments,[int]$TimeoutSeconds=12) {
    $psi=[Diagnostics.ProcessStartInfo]::new()
    $psi.FileName=$script:FastbootPath
    $psi.Arguments=(@($Arguments | ForEach-Object { Quote-ProcessArg $_ }) -join ' ')
    $psi.UseShellExecute=$false;$psi.CreateNoWindow=$true
    $psi.RedirectStandardOutput=$true;$psi.RedirectStandardError=$true
    [void]$psi.EnvironmentVariables.Remove('ANDROID_SERIAL')
    $p=[Diagnostics.Process]::Start($psi)
    try {
        $ot=$p.StandardOutput.ReadToEndAsync();$et=$p.StandardError.ReadToEndAsync()
        # For a flash, no artificial kill timeout during partition write.
        if ($TimeoutSeconds -eq 0) { $p.WaitForExit() }
        elseif (!$p.WaitForExit(1000*$TimeoutSeconds)) {
            $p.Kill();[void]$p.WaitForExit(1000);throw "Fastboot timeout; STOP ($($Arguments -join ' '))."
        }
        if (!$ot.Wait(2000) -or !$et.Wait(2000)) { throw 'Fastboot output drain timed out; STOP.' }
        $stdout=$ot.Result;$stderr=$et.Result;$all=$stdout+"`n"+$stderr
        if ($p.ExitCode -ne 0 -or $all -match '(?i)\bFAILED\b|fastboot:\s*error:') { throw "Fastboot failed; STOP. $all" }
        return [pscustomobject]@{ Stdout=$stdout; Stderr=$stderr; All=$all }
    } finally { $p.Dispose() }
}
function Get-OnlyFastbootSerial([switch]$AllowNone) {
    $r=Invoke-Fastboot @('devices')
    $rows=@($r.Stdout -split '\r?\n' | Where-Object { $_ -match '\S' })
    if ($AllowNone -and $rows.Count -eq 0) { return $null }
    if ($rows.Count -ne 1 -or $rows[0] -cnotmatch '^([A-Za-z0-9][A-Za-z0-9_.:-]*)[ \t]+fastboot[ \t]*$') { throw 'Connect exactly one device in the expected fastboot stage.' }
    return [string]$Matches[1]
}
function Get-FastbootVariable([string]$Device,[string]$Key) {
    if ($Device -cnotmatch '^[A-Za-z0-9][A-Za-z0-9_.:-]*$' -or $Key -cnotmatch '^[a-z0-9_:-]+$') { throw 'Invalid fastboot query.' }
    $r=Invoke-Fastboot @('-s',$Device,'getvar',$Key)
    $pattern='(?m)^[ \t]*(?:\(bootloader\)[ \t]*)?'+[regex]::Escape($Key)+':[ \t]*(\S[^\r\n]*?)[ \t]*\r?$'
    $m=[regex]::Matches($r.All,$pattern)
    if ($m.Count -ne 1) { throw "Cannot uniquely verify fastboot variable $Key; STOP." }
    return $m[0].Groups[1].Value
}
function Confirm-Variable([string]$Device,[string]$Key,[string]$Value) {
    $v=Get-FastbootVariable $Device $Key
    if ($v -cne $Value) { throw "STOP: $Key expected '$Value', got '$v'." }
}
function Confirm-SameDevice([string]$Device) {
    if ((Get-OnlyFastbootSerial) -cne $Device) { throw 'Device changed; STOP.' }
}
function Confirm-FlashDevice([string]$Device) {
    Confirm-SameDevice $Device
    Confirm-Variable $Device 'product' 'flame'
    Confirm-Variable $Device 'unlocked' 'yes'
    Confirm-Variable $Device 'current-slot' 'a'
    Confirm-Variable $Device 'is-userspace' 'yes'
    Confirm-Variable $Device 'is-logical:vendor_b' 'yes'
    $s=Get-FastbootVariable $Device 'partition-size:vendor_b'
    if ($s -cmatch '^0[xX]([0-9a-fA-F]+)$') { $n=[Convert]::ToInt64($Matches[1],16) }
    elseif ($s -cmatch '^[0-9]+$') { $n=[Convert]::ToInt64($s,10) }
    else { throw 'Invalid vendor_b partition size.' }
    if ($n -ne $script:VendorSize) { throw 'Unexpected vendor_b partition size; STOP.' }
}
function Confirm-OriginalBootloader([string]$Device) {
    Confirm-SameDevice $Device
    Confirm-Variable $Device 'product' 'flame'
    Confirm-Variable $Device 'unlocked' 'yes'
    Confirm-Variable $Device 'current-slot' 'b'
    Confirm-Variable $Device 'is-userspace' 'no'
    if ((Get-FastbootVariable $Device 'version-bootloader') -match 'U-Boot') { throw 'Start at original Android bootloader, not U-Boot.' }
}
