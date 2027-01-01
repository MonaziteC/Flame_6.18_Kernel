[CmdletBinding()]
param([string]$Serial,[string]$LoaderSerial,[switch]$CheckOnly)
$ErrorActionPreference='Stop'
$commonFile=Join-Path $PSScriptRoot 'Common.ps1'
if ((Get-FileHash -LiteralPath $commonFile -Algorithm SHA256).Hash.ToLowerInvariant() -cne 'FINAL_COMMON_SHA') { throw 'Wrong R16 support library; STOP.' }
. $commonFile
$lock=Get-ReleaseLock
if ($LoaderSerial -and $LoaderSerial -cnotmatch '^[A-Za-z0-9][A-Za-z0-9_.:-]*$') { throw 'Invalid optional U-Boot serial.' }
$kit=@();$vendor=$null
try {
    $kit=@(Get-KitGuards $lock)
    $vendor=Open-ExactFile (Join-Path $script:PackageRoot $script:TargetName) $script:VendorSHA $script:VendorSize
    Set-FastbootTool
    $device=Get-OnlyFastbootSerial
    if ($Serial -and $Serial -cne $device) { throw 'Requested fastboot -Serial differs from unique connected serial.' }
    Confirm-OriginalBootloader $device
    Write-Host "Exact local R16 kit verified; original bootloader $device, slot b. Intended only for a successfully written R16 vendor_b."
    if ($CheckOnly) { Write-Host 'CheckOnly. No image sent.'; return }
    $loader=$kit[0];$ram=$kit[1]
    if ((Get-StreamSHA $loader.Stream) -cne $loader.Hash -or (Get-StreamSHA $ram.Stream) -cne $ram.Hash) { throw 'Kit changed; STOP.' }
    Confirm-OriginalBootloader $device
    Write-Host 'Sending temporary U-Boot loader; no partition flash.'
    $r=Invoke-Fastboot @('-s',$device,'boot',$loader.Path) 45
    Write-Host $r.All
    Start-Sleep -Seconds 4
    $ready=$false;$actualLoaderSerial=$null
    $deadline=(Get-Date).AddSeconds(75)
    while ((Get-Date) -lt $deadline) {
        $cur=Get-OnlyFastbootSerial -AllowNone
        if ($null -eq $cur) { Start-Sleep -Seconds 1; continue }
        $version=Get-FastbootVariable $cur 'version-bootloader'
        if ($version -cmatch '^U-Boot(?:\s|$)') {
            if ($LoaderSerial -and $cur -cne $LoaderSerial) { throw 'U-Boot serial differs from explicitly requested loader serial; STOP.' }
            $actualLoaderSerial=$cur;$ready=$true;break
        }
        # The original fastboot can remain visible briefly during USB re-enumeration.
        if ($cur -cne $device) { throw 'Unexpected fastboot device before U-Boot verification; STOP.' }
        Start-Sleep -Seconds 1
    }
    if (!$ready) { throw 'U-Boot not detected; second image withheld. No automated retry.' }
    Confirm-SameDevice $actualLoaderSerial
    if ((Get-FastbootVariable $actualLoaderSerial 'version-bootloader') -cnotmatch '^U-Boot(?:\s|$)') { throw 'U-Boot disappeared; second image withheld.' }
    if ((Get-StreamSHA $ram.Stream) -cne $ram.Hash) { throw 'RAM image changed; STOP.' }
    Write-Host 'U-Boot verified. Sending exact temporary R16 RAM image ONCE.'
    $r=Invoke-Fastboot @('-s',$actualLoaderSerial,'boot',$ram.Path) 45
    Write-Host $r.All
    Write-Host 'RAM image sent. Wait for desktop; this is not proof that any camera/codec feature works.'
} finally {
    if ($null -ne $vendor) { $vendor.Dispose() }
    foreach ($k in $kit) { $k.Stream.Dispose() }
}
