[CmdletBinding()]
param([switch]$BuildOnly,[ValidateSet('R13')][string]$Restore,[string]$OldVendor,[string]$Serial)
$ErrorActionPreference='Stop'
$commonFile=Join-Path $PSScriptRoot 'Common.ps1'
if ((Get-FileHash -LiteralPath $commonFile -Algorithm SHA256).Hash.ToLowerInvariant() -cne '__COMMON_SHA__') { throw 'Wrong R15 support library; STOP.' }
. $commonFile
if ($BuildOnly -and $Restore) { throw 'Choose BuildOnly OR Restore, not both.' }
if ($BuildOnly -and $Serial) { throw 'BuildOnly is offline; do not supply a serial.' }
if (!$BuildOnly -and !$Restore -and $OldVendor) { throw 'Use -BuildOnly -OldVendor first; normal flash uses only the verified R15 target.' }
$lock=Get-ReleaseLock
if ($BuildOnly) {
    # Build-only validates the paired final kit but never opens fastboot/ADB.
    $kit=@(Get-KitGuards $lock)
    try { New-R15Vendor $OldVendor } finally { foreach ($k in $kit) { $k.Stream.Dispose() } }
    return
}
Set-FastbootTool
$kit=@();$guard=$null
try {
    if ($Restore) {
        $orig=Open-OriginalVendor $OldVendor $Restore
        $guard=$orig.Stream;$img=$orig.Path;$hash=$orig.Hash;$word="RESTORE-$Restore"
        Write-Host "Recovery: use original R13 RAM kit for $Restore after this."
    } else {
        $kit=@(Get-KitGuards $lock)
        $img=Join-Path $script:PackageRoot $script:TargetName
        $guard=Open-ExactFile $img $script:VendorSHA $script:VendorSize
        $hash=$script:VendorSHA;$word='FLASH-F25-R15-PUBLIC-QUALIFICATION'
        Write-Host "Experimental R15 diagnostic vendor + matching $($lock.kernel_release) RAM kit. RAW capability remains OFF."
    }
    $device=Get-OnlyFastbootSerial
    if ($Serial -and $Serial -cne $device) { throw 'Requested fastboot -Serial differs from the unique connected serial.' }
    Confirm-FlashDevice $device
    Write-Host "ONLY vendor_b will be overwritten on $device, while current slot is A (fastbootd)."
    Write-Host "Image: $img"
    Write-Host "SHA256: $hash"
    Write-Host 'No slot change, no writes to vendor_a, system, boot, persist or other partitions.'
    if ((Read-Host "Type $word to proceed") -cne $word) { throw 'Cancelled; no partition written.' }
    # No retries. Revalidate the unique observed device and held read-only file handles.
    Confirm-FlashDevice $device
    if ($guard.Length -ne $script:VendorSize -or (Get-StreamSHA $guard) -cne $hash) { throw 'Image changed; STOP.' }
    foreach ($k in $kit) {
        if ($k.Stream.Length -ne $k.Length -or (Get-StreamSHA $k.Stream) -cne $k.Hash) { throw 'RAM kit changed; STOP.' }
    }
    Write-Host 'Writing vendor_b ONCE. Do not disconnect. Output follows when fastboot exits.'
    $r=Invoke-Fastboot @('-s',$device,'flash','vendor_b',$img) 0
    Write-Host $r.All
    Write-Host 'vendor_b write succeeded. No other partition was written.'
    Confirm-FlashDevice $device
    $r=Invoke-Fastboot @('-s',$device,'reboot','bootloader') 30
    Write-Host $r.All
    if ($Restore) { Write-Host 'Recovery write completed. Explicitly select slot b and use ONLY the old R13 matched RAM kit.' }
    else { Write-Host 'Returned to original bootloader. Explicitly select b, then run 02-Boot-R15.cmd. Do not boot normal persistent boot by mistake.' }
} finally {
    if ($null -ne $guard) { $guard.Dispose() }
    foreach ($k in $kit) { $k.Stream.Dispose() }
}
