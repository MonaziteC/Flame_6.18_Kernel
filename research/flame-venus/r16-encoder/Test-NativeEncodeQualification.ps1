# Offline parser fixtures; never opens ADB or performs hardware tests.
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'NativeEncodeQualification.ps1')
function Assert($ok,$why){if(!$ok){throw $why}}
$m=Test-R16NativeMask 'valid=1 raw=0x2002 admitted=0x2002 optin=1 ready=1'
Assert (@(Get-R16NativePlan $m).Count -eq 4) 'both format plan'
$m=Test-R16NativeMask 'valid=1 raw=0x802 admitted=0x2 optin=1 ready=1'
Assert (@(Get-R16NativePlan $m).Count -eq 2) 'AVC only'
$m=Test-R16NativeMask 'valid=1 raw=0 admitted=0 optin=1 ready=1'
Assert (@(Get-R16NativePlan $m).Count -eq 0) 'none supported'
function Negative([scriptblock]$f){$rejected=$false;try{& $f}catch{$rejected=$true};Assert $rejected 'negative accepted'}
Negative {Test-R16NativeMask 'valid=1 raw=0 admitted=0x2 optin=1 ready=1'}
Negative {Test-R16NativeMask 'valid=0 raw=0x2002 admitted=0x2002 optin=1 ready=1'}
$rows=@('BEGIN codec=avc geometry=640x480 fps=30 frames=24')
for($i=0;$i -lt 24;$i++){$rows+="FRAME index=$i pts_us=$(1000000+33333*$i) bytes=128 flags=0"}
$rows+=@('EOS payload=0','NATIVE_RESULT PASS coded=24 input_returned=25 eos=1 eos_returned=1 sets=6 cleanup=ioctl_ok')
$log=$rows -join "`n"
Test-R16NativeRows $log 'avc' '640x480'
Negative {Test-R16NativeRows ($log -replace 'index=0 pts_us=1000000','index=0 pts_us=1000001') 'avc' '640x480'}
Negative {Test-R16NativeRows ($log -replace 'coded=24','coded=23') 'avc' '640x480'}
$end='[ 301.000] qcom-venus aa00000.video-codec: SM8150 encoder release outcome=END status=0'
Assert ((Get-R16EncoderKernelWindow "$end`n$end" 300).Contains('outcome=END')) 'dedupe same exact kernel line'
Negative {Get-R16EncoderKernelWindow "$end`n[ 302.000] qcom-venus aa00000.video-codec: SM8150 encoder release outcome=END status=0" 300}
Negative {Get-R16EncoderKernelWindow ($end -replace 'encoder','decoder') 300}
Negative {Get-R16EncoderKernelWindow "$end`n[ 302.000] qcom-venus aa00000.video-codec: SM8150 encoder release failed phase=END" 300}
$boot='00000000-1111-4222-8333-444444444444';$stage="/data/local/tmp/flame-venus-r16-stage-$boot-"+('a'*32)
$cmd=Build-R16EncoderDispatchCommand $boot '1234' 5678 $stage '/dev/video17' ('a'*64) 'avc' '640x480' $true
Assert ($cmd.Contains('$(id -u)') -and $cmd.Contains('$(pidof system_server)') -and $cmd.Contains('mWakefulness') -and $cmd.Contains('inputRestricted') -and !$cmd.Contains('"')) 'literal remote shell, wake/epoch and no doublequotes'
Assert ($cmd.IndexOf('inputRestricted') -lt $cmd.IndexOf("mkdir /data/local/tmp/flame-r16-encoder-$boot")) 'no marker before same-shell actual wake guard'
$second=Build-R16EncoderDispatchCommand $boot '1234' 5678 $stage '/dev/video17' ('a'*64) 'hevc' '1280x720' $false
Assert (!$second.Contains("mkdir /data/local/tmp/flame-r16-encoder-$boot &&") -and $second.Contains("mkdir /data/local/tmp/flame-r16-encoder-$boot/hevc-1280x720")) 'only unique next tuple, never batch marker deletion'
Negative {Build-R16EncoderDispatchCommand $boot '1234' 5678 $stage '/dev/video17;reboot' ('a'*64) 'avc' '640x480' $true}
'PASS 15 parser/dispatch fixtures; no device action, no hardware proof' 
