# Internal to generated R14 native child; no separate probe or retry.
# Resume proof is not required or implied by this awake qualification.
function Wait-ActualNativeGuard([string]$Dir,[string]$ExpectedBoot,[string]$ExpectedPid,[long]$ExpectedTicks){
 $stageName='before-native-open';$id=[guid]::NewGuid().ToString('N')
 $req=Join-Path $Dir ("guard-request-"+$id+".json")
 $replyPath=Join-Path $Dir ("guard-response-"+$id+".json")
 $ref='e13bbd34dc14c6645b3168eb2a170f3b7c5a5843bc98d6e8774531c8d81a3cd4'
 Need (!(Test-Path -LiteralPath $replyPath)) 'SSC reply already present before request'
 $guardStatusPath=Join-Path $Dir 'guard-status.json'
 $s=Read-GuardJson $guardStatusPath
 Need ($null -ne $s -and @('OBSERVING','READY') -ccontains $s.state -and $s.boot -ceq $ExpectedBoot) 'SSC observer absent or stopped before native open'
 New-GuardMarker $req @{stage=$stageName;nonce=$id}
 $clock=[Diagnostics.Stopwatch]::StartNew()
 while($clock.ElapsedMilliseconds -lt 38000){
  $s=Read-GuardJson $guardStatusPath
  Need ($null -ne $s -and @('OBSERVING','READY') -ccontains $s.state) 'SSC observer stopped before native open'
  $reply=Read-GuardJson $replyPath
  if($null -ne $reply){
   $age=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()-[long]$reply.host_epoch_ms
   Need ($age -ge 0 -and $age -le 15000 -and $reply.nonce -ceq $id -and $reply.stage -ceq $stageName -and @('OBSERVING','READY') -ccontains $reply.state -and $reply.window_complete -is [bool] -and $reply.window_complete -eq ($reply.state -ceq 'READY')) 'Stale/invalid actual SSC native-dispatch response'
   Need ($reply.boot -ceq $ExpectedBoot -and $reply.release -ceq '6.18.39-4k-g3dd93d5f1d92-dirty-f25-r13-joint' -and @('b','_b') -ccontains $reply.slot -and $reply.system_server.pid -ceq $ExpectedPid -and [long]$reply.system_server.start_ticks -eq $ExpectedTicks -and $reply.table_sha256 -ceq $ref -and $reply.sleep_pause_nonce -ceq '' -and ($reply.accepted_stages -join ',') -ceq 'before-gate,after-gate,after-core,after-decoder,before-native-open') 'Native boundary sensor table, identity or stage mismatch'
   return
  }
  Start-Sleep -Milliseconds 200
 }
 throw 'No new actual SSC sampling response; STOP before native open'
}
function A([string[]]$Argv,[string]$Name,[int]$Seconds=8,[switch]$Optional){return (Call-Adb $Argv $Name $Seconds)}
function S([string]$Command,[string]$Name,[int]$Seconds=8){return (Must-Adb @('shell',$Command) $Name $Seconds)}
function Need([bool]$Ok,[string]$Why){if(!$Ok){throw $Why}}
