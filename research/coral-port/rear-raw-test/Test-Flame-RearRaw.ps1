#requires -Version 5.1
[CmdletBinding()]
param(
 [ValidateSet('capture','pattern','inspect')][string]$Mode='capture',
 [ValidatePattern('^[A-Za-z0-9._:-]+$')][string]$Serial='FLAME618',
 [string]$AdbPath)
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
$base=$PSScriptRoot
if(-not $base){$base=Split-Path -Parent $MyInvocation.MyCommand.Path}
if(-not $AdbPath){
 if(Test-Path -LiteralPath (Join-Path $base 'adb.exe')){$AdbPath=Join-Path $base 'adb.exe'}
 else{$AdbPath=(Get-Command adb.exe -CommandType Application).Source}
}
$adb=(Get-Item -LiteralPath $AdbPath).FullName
$bin=(Get-Item -LiteralPath (Join-Path $base 'flame-rear-raw')).FullName
$sha='2a6895e52e58ead4dc968feaba2bc5a561c2d7a2333508bffa06b47be954f89b'
if((Get-FileHash -LiteralPath $bin -Algorithm SHA256).Hash -ne $sha){throw 'Invalid diagnostic executable SHA-256. Stop.'}
$remote='/data/local/tmp/flame-rear-raw-'+[Guid]::NewGuid().ToString('N')
$log=Join-Path $base ("Flame-RearRaw-$Mode-"+(Get-Date -Format 'yyyyMMdd-HHmmss-fff')+'.txt')
$writer=New-Object System.IO.StreamWriter($log,$false,(New-Object System.Text.UTF8Encoding($true)))
function Call-Adb([string]$Label,[string]$ArgString,[int]$Seconds,[string]$Script='') {
 $p=New-Object System.Diagnostics.Process
 $psi=New-Object System.Diagnostics.ProcessStartInfo
 $psi.FileName=$adb;$psi.Arguments="-s $Serial $ArgString"
 $psi.UseShellExecute=$false;$psi.CreateNoWindow=$true
 $psi.RedirectStandardOutput=$true;$psi.RedirectStandardError=$true;$psi.RedirectStandardInput=$true
 $p.StartInfo=$psi
 Write-Host "$Label..."
 $rc=1;$output=''
 try{
  if(-not $p.Start()){throw 'Failed to start adb'}
  $out=$p.StandardOutput.ReadToEndAsync();$err=$p.StandardError.ReadToEndAsync()
  try{
   if($Script.Length){$p.StandardInput.Write(($Script.Replace("`r","")+"`n"))}
   $p.StandardInput.Close()
  }catch{}
  if(-not $p.WaitForExit(1000*$Seconds)){try{$p.Kill()}catch{};$rc=124;$output='HOST_TIMEOUT; stop, do not retry on this boot.'}
  elseif(-not $out.Wait(1000) -or -not $err.Wait(1000)){$rc=124;$output='PIPE_TIMEOUT; stop, do not retry on this boot.'}
  else{$rc=$p.ExitCode;$output=($out.Result+$err.Result).Trim()}
 }catch{$output=$_.Exception.Message}finally{$p.Dispose()}
 $writer.WriteLine("=== $Label rc=$rc ===")
 $writer.WriteLine($output);$writer.Flush()
 if($output.Length){Write-Host $output}
 return @{Code=$rc;Text=$output}
}
function Need($Result,[string]$Reason){if($Result.Code -ne 0){throw "STOP: $Reason (rc=$($Result.Code)). Do not retry capture on this boot."}}
$created=$false;$ran=$false
try {
 $writer.WriteLine("rear RGB only, mode=$Mode, binary SHA256=$sha; no frame contents, no flash, no system/vendor or SELinux changes.")
 $r=Call-Adb 'device' 'shell timeout 5 getprop ro.product.device' 8
 Need $r 'device check';if($r.Text -cne 'flame'){throw 'Only Pixel 4 flame is accepted.'}
 $r=Call-Adb 'root-check' 'shell timeout 5 id -u' 8
 Need $r 'UID check';if($r.Text -cne '0'){throw 'Root not active. If authorized, run .\adb.exe -s FLAME618 root, then launch once; this script will never restart adbd.'}
 $r=Call-Adb 'SELinux' 'shell timeout 4 getenforce' 7
 Need $r 'SELinux check';if($r.Text -cne 'Enforcing'){throw 'Expected SELinux Enforcing. No change made.'}
 # The device path is unique and all subsequent commands target that exact file only.
 $created=$true
 $r=Call-Adb 'push-tool' ('push "'+$bin+'" '+$remote) 12;Need $r 'tool push'
 $r=Call-Adb 'chmod-tool' "shell timeout 4 chmod 700 $remote" 7;Need $r 'tool mode'
 $r=Call-Adb 'verify-tool' "shell timeout 6 sha256sum $remote" 9;Need $r 'on-device digest'
 if($r.Text -notmatch ('(?m)^'+$sha+'\s+'+[regex]::Escape($remote)+'$')){throw 'On-device digest mismatch. No capture was started.'}
 $ran=$true
 $r=Call-Adb 'rear-raw-single-test' "shell timeout -k 5 35 $remote $Mode" 45
 Need $r 'native test'
 $expect=switch($Mode){'capture'{'OPTICAL_RAW10_PASS'}'pattern'{'PATTERN_RAW10_PASS'}'inspect'{'REAR_GRAPH_PASS'}}
 if($r.Text -notmatch ('(?m)^RESULT='+$expect+'\r?$') -or $r.Text -notmatch '(?m)^cleanup=PASS errors=0\r?$'){throw 'Missing success/cleanup marker; do not retry on this boot.'}
} finally {
 if($ran){
  $null=Call-Adb 'kernel-diagnostics' 'shell timeout 6 sh' 10 @'
if dmesg >/dev/null; then
 dmesg | grep -Ei 'camss|imx363|csiphy|csid|camnoc|qcom.cci|vfe.*(error|timeout)|arm.smmu.*fault' | tail -100
else echo 'dmesg unreadable, no policy changes'; fi
'@
 }
 if($created){$null=Call-Adb 'remove-only-test-binary' "shell timeout 4 rm -f $remote" 7}
 $writer.WriteLine('=== END ===');$writer.Dispose();Write-Host "Saved $log"
}
