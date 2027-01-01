#requires -Version 5.1
# Source-only R13 local ComponentStore proof helper. Not a standalone entry.
# Requires the outer reviewed exact native result and actual kernel END.
# Do not enable until exact AArch64 executable, path/namespace and AV are reviewed.
function Invoke-R13LocalCodec2([string]$Executable,[string]$ExecutableSHA,[string]$NativeStdout,[string]$FixtureLocal,[string]$FixtureSHA,[string[]]$NativeEnds){
 $ErrorActionPreference='Stop'
 $script:localC2Status='UNPROVEN_OR_FAILED'
 $script:localC2Exit=-1
 $script:localC2EndCount=0
 Need ($release.kernel_release -ceq '6.18.39-4k-g3dd93d5f1d92-dirty-f25-r13-joint') 'Wrong R13 joint kernel identity'
 $proofRemote='/data/local/tmp/flame-r13-native-c2.proof'
 $proofStage="$remote/native-c2.proof"
 $fixtureRemote="$remote/c2-fixture.h264"
 # Only a final lock-pinned, explicit absolute vendor executable. Never a service
 # registration, loader bypass, shell substitute, chmod of vendor, or policy edit.
 Need ($Executable -ceq '/vendor/bin/flame_c2_probe' -and $ExecutableSHA -ceq '87a203dfd812917eeccc592ff3f4ab5b1af9c8eb5b944f7a92689815afaaf995') 'Bad reviewed local C2 executable path/hash'
 Need ($script:nativeStatus -ceq 'PASS_NATIVE_VENUS_24' -and $NativeEnds.Count -eq 1 -and $script:nativeEndCount -eq 1 -and $null -eq $script:live) 'Local C2 requires complete native 24 frames plus one actual drained END'
 Need ($FixtureSHA -ceq '57663a584bd979aa91154849f93bdc441e6b9e20287bf1407c1a8f7037ffdafd' -and (Get-FileHash -LiteralPath $FixtureLocal -Algorithm SHA256).Hash.ToLowerInvariant() -ceq $FixtureSHA) 'Local C2 fixture not exact original'
 Need ((S 'cat /sys/module/venus_dec/parameters/flame_android_c2' 'local-c2-global-off') -ceq 'N') 'Public Android Codec2 unexpectedly enabled'
 Need ((A @('shell','test ! -d /sys/module/venus_enc') 'local-c2-no-encoder' 8 -Optional).Code -eq 0) 'Encoder unexpectedly loaded'
 Healthy
 Need ((S 'id -Z' 'local-c2-existing-debug-domain') -ceq 'u:r:su:s0') 'Local C2 requires existing authorized debug root domain'
 Need ((S 'getprop ro.hardware.gralloc' 'local-c2-gralloc') -ceq 'minigbm') 'Local C2 expected existing minigbm allocator'
 Need ((S 'getprop init.svc.vendor.graphics.allocator' 'local-c2-allocator-running') -ceq 'running') 'Local C2 required allocator is not running'
 Need ((S 'service check android.hardware.graphics.allocator.IAllocator/default' 'local-c2-allocator-service') -ceq 'Service android.hardware.graphics.allocator.IAllocator/default: found') 'Local C2 required allocator service unavailable'
 Need ((S 'cat /sys/bus/platform/devices/aa00000.video-codec/flame_status' 'local-c2-before-hfi') -ceq 'HFI_READY_UNVERIFIED_FRAME profile=456') 'Local C2 core not HFI-ready'
 Check-Hash $Executable $ExecutableSHA
 Need ((A @('shell',"test -f $Executable && test ! -L $Executable && test -x $Executable") 'local-c2-executable' 8 -Optional).Code -eq 0) 'Reviewed local C2 executable absent'
 Need ((S "stat -c '%s' $Executable" 'local-c2-executable-size') -ceq '994552') 'Local C2 executable size mismatch'
 # Exact captured bytes, not a reconstructed success transcript. The gate in
 # the binary independently parses all native Y samples/PTS/counters and END receipt.
 $raw=[IO.File]::ReadAllBytes($NativeStdout)
 Need ($raw.Length -gt 0 -and $raw.Length -lt 510000) 'Native transcript length invalid'
 $ascii=[Text.Encoding]::GetEncoding(20127,[Text.EncoderFallback]::ExceptionFallback,[Text.DecoderFallback]::ExceptionFallback)
 $txt=$ascii.GetString($raw)
 Need ($txt -cnotmatch '[^\x09\x0a\x0d\x20-\x7e]') 'Native transcript is not its real ASCII logger'
 $lines=@(($txt -split '\r?\n')|Where-Object{$_ -ne ''})
 $physical="physical gate node=$node parent=/sys/devices/platform/soc/aa00000.video-codec boot_id=$boot"
 $result='RESULT status=PASS_HW_DECODE code=0 stage=complete submitted=24 consumed=24 frames=24 matched=24 ts_matches=24 source=1 stop=1 last=1 eos=1 cleaned=1'
 Need (@($lines|Where-Object{$_ -cmatch '^T\+[0-9]+ms physical gate '}).Count -eq 1 -and @($lines|Where-Object{$_ -cmatch ('^T\+[0-9]+ms '+[regex]::Escape($physical)+'$')}).Count -eq 1) 'Native physical receipt missing or duplicate'
 Need ($lines[-1] -cmatch ('^T\+[0-9]+ms '+[regex]::Escape($result)+'$') -and @($lines|Where-Object{$_ -cmatch '^T\+[0-9]+ms RESULT '}).Count -eq 1) 'Native terminal result invalid'
 $frames=@($lines|Where-Object{$_ -cmatch '^T\+[0-9]+ms FRAME '})
 Need ($frames.Count -eq 24) 'Native transcript frame count mismatch'
 for($i=0;$i -lt 24;$i++){Need ($frames[$i] -cmatch ('^T\+[0-9]+ms FRAME n='+$i+'\s.* content=match timestamp=match$')) 'Native transcript ordered frame match missing'}
 $receipt="FLAME_C2_NATIVE_END_VERIFIED boot_id=$boot kernel=$($release.kernel_release) node=$node profile=456 outcome=END status=0"
 $suffix=$receipt+"`n";if($raw[$raw.Length-1] -ne 10){$suffix="`n"+$suffix}
 $extra=[Text.Encoding]::ASCII.GetBytes($suffix)
 $joined=New-Object byte[] ($raw.Length+$extra.Length)
 [Array]::Copy($raw,0,$joined,0,$raw.Length)
 [Array]::Copy($extra,0,$joined,$raw.Length,$extra.Length)
 $proofLocal=Join-Path $run 'local-c2-native-proof.txt'
 Need (!(Test-Path -LiteralPath $proofLocal)) 'Local proof already exists'
 [IO.File]::WriteAllBytes($proofLocal,$joined)
 $proofSHA=(Get-FileHash -LiteralPath $proofLocal -Algorithm SHA256).Hash.ToLowerInvariant()
 # Do not overwrite a pre-existing proof or symlink. Stage privately in the
 # already owned once directory, link to fixed gate path atomically, unlink
 # the staging link before execution (gate requires root:0600, nlink=1).
 Need ((A @('shell',"test ! -e $proofRemote && test ! -L $proofRemote && test ! -e $proofStage && test ! -L $proofStage && test ! -e $fixtureRemote && test ! -L $fixtureRemote") 'local-c2-no-proof-collision' 8 -Optional).Code -eq 0) 'Old local C2 proof/fixture exists; no overwrite or retry'
 [void](A @('push',$proofLocal,$proofStage) 'local-c2-stage-native-receipt' 15)
 [void](A @('shell',"chmod 600 $proofStage") 'local-c2-private-receipt' 8)
 Check-Hash $proofStage $proofSHA
 Need ((S "stat -c '%u:%h:%a' $proofStage" 'local-c2-stage-mode') -ceq '0:1:600') 'Local receipt stage ownership/mode mismatch'
 [void](A @('shell',"ln $proofStage $proofRemote && rm $proofStage") 'local-c2-commit-receipt' 8)
 Need ((A @('shell',"test -f $proofRemote && test ! -L $proofRemote") 'local-c2-proof-regular' 8 -Optional).Code -eq 0) 'Local receipt not regular'
 Need ((S "stat -c '%u:%h:%a' $proofRemote" 'local-c2-proof-mode') -ceq '0:1:600') 'Local receipt ownership/mode mismatch'
 Check-Hash $proofRemote $proofSHA
 [void](A @('push',$FixtureLocal,$fixtureRemote) 'local-c2-stage-fixture' 15)
 [void](A @('shell',"chmod 400 $fixtureRemote") 'local-c2-fixture-mode' 8)
 Check-Hash $fixtureRemote $FixtureSHA
 # Keep exact prior native/core history independent of a rolling dmesg ring.
 $prior=$script:lastKernelText
 $before=S 'dmesg' 'before-local-c2-dmesg' 10
 $anchor=Kernel-LastStamp $before
 Need ($anchor -ge $nativeStart) 'Cannot anchor local C2 printk phase'
 Scan-KernelText ($prior+"`n"+$before) 'before-local-c2'
 Need (@(Native-EndRows $script:lastKernelText $nativeStart).Count -eq 1) 'Extra or lost native END before local C2'
 $script:live=Start-HostAdb @('shell','dmesg -w | head -n 50000') 'local-c2-kernel-live'
 Start-Sleep -Milliseconds 500
 Need ($script:live.Host.Alive -and (Get-Item -LiteralPath $script:live.Out).Length -gt 0) 'Local C2 kernel log unavailable'
 Healthy;Check-Hash $Executable $ExecutableSHA
 # Revalidate existing concurrent guard heartbeat just before sole invocation.
 # No new nonce, stage, or extra observation wait.
 Need ($null -ne $sg -and $sg.Job.Alive) 'Sensor guard stopped before local C2'
 $guardNow=Read-GuardJson (Join-Path $sg.Dir 'guard-status.json')
 Need ($null -ne $guardNow -and @('OBSERVING','READY') -ccontains $guardNow.state) 'Sensor guard not observing before local C2'
 Assert-GuardState $sg $guardNow $guardNow.state
 # Exactly one execution, no global Android discovery/registration.
 Request-R10SensorStage $sg 'before-local-c2-open'
 Need-Awake 'dispatch-local-c2'
 $cmd=@('shell',$Executable,'--reviewed-local',$fixtureRemote,$boot,[string]$release.kernel_release,$node,'456',$proofRemote)
 $rr=A $cmd 'local-c2-actual' 75 -Optional
 $script:localC2Exit=$rr.Code
 Step "Local C2 child exit=$($rr.Code) drained=$($rr.DrainComplete)"
 # Exact immutable binary's dedicated stderr explains the first failed
 # operation. Save observed milestones even when it failed before a frame.
 # These are diagnostics, not a second arbitrary timing/order gate.
 $diagFiles=@(Get-ChildItem -LiteralPath $run -Filter '*-local-c2-actual.err' -File -ErrorAction SilentlyContinue)
 $diag='';if($diagFiles.Count -eq 1){$diag=[FlameR13JointHost.Job]::ReadText($diagFiles[0].FullName)}
 $diagLines=@($diag -split '\r?\n')
 $d=[ordered]@{stderr_files=$diagFiles.Count;csd_held=@($diagLines|Where-Object{$_ -ceq 'C2_DECODER_CSD_HELD id=1 bytes=34'}).Count;first_au_merged=@($diagLines|Where-Object{$_ -ceq 'C2_DECODER_MERGED_FIRST_AU csd_id=1 frame_id=2 csd=34 frame=850 payload=884'}).Count;initial_streamon_four=@($diagLines|Where-Object{$_ -ceq 'C2_DECODER_STREAMON_OUTPUT_OK queued=4'}).Count;csd_actual_dqbuf=@($diagLines|Where-Object{$_ -ceq 'C2_DECODER_CSD_CONSUMED_WITH_FRAME id=2'}).Count;source_events=@($diagLines|Where-Object{$_ -cmatch '^C2_DECODER_DQEVENT_SOURCE changes=0x[0-9a-f]+$'}).Count;capture_ready=@($diagLines|Where-Object{$_ -cmatch '^C2_DECODER_CAPTURE_READY '}).Count;capture_payloads=@($diagLines|Where-Object{$_ -cmatch '^C2_DECODER_DQBUF_CAPTURE '}).Count;actual_eos_events=@($diagLines|Where-Object{$_ -ceq 'C2_DECODER_DQEVENT_EOS'}).Count;ioctl_close_ok=@($diagLines|Where-Object{$_ -ceq 'C2_DECODER_DRAIN_IOCTL_CLOSE_OK host_END_required=1'}).Count;failure_stage_lines=@($diagLines|Where-Object{$_ -cmatch '^C2_(?:DECODER_FAIL|DECODER_ERROR|COMPONENT_ERROR|COPY_FAIL|POOL_FAIL|TERMINATE) '})}
 $d|ConvertTo-Json -Depth 4|Set-Content -LiteralPath (Join-Path $run 'local-c2-output-stages.json') -Encoding UTF8
 # Preserve actual output and kernel evidence on *every* child exit.
 $after=S 'dmesg' 'after-local-c2-dmesg' 10
 $logPath=$script:live.Out
 $wasLive=$script:live.Host.Alive
 $ld=$script:live.Host.End(0,$true);$script:live=$null
 $liveText=[FlameR13JointHost.Job]::ReadText($logPath)
 $all=$prior+"`n"+$before+"`n"+$after+"`n"+$liveText
 Scan-KernelText $all 'after-local-c2'
 $allEnds=@(Native-EndRows $all $nativeStart)
 $newEnds=@($allEnds|Where-Object{$NativeEnds -cnotcontains $_})
 $newEnds|Set-Content -LiteralPath (Join-Path $run 'local-c2-end-ack.txt') -Encoding UTF8
 $script:localC2EndCount=$newEnds.Count
 Need ($wasLive -and !$ld.NaturalExit -and $ld.DrainComplete -and $ld.Exited -and @($liveText -split '\r?\n').Count -lt 50000) 'Local C2 kernel collector drain/cap failed'
 Need ($allEnds.Count -eq 2 -and $allEnds -ccontains $NativeEnds[0] -and $newEnds.Count -eq 1 -and @(Native-EndRows $newEnds[0] $anchor).Count -eq 1) 'Unique second actual local C2 firmware END not proven'
 Need ($rr.Code -eq 0 -and $rr.DrainComplete) 'Local C2 child unsuccessful or incomplete'
 Same-Boot
 $out=@(($rr.Text -split '\r?\n')|Where-Object{$_ -ne ''})
 $accepted="LOCAL_C2_GATE_ACCEPTED boot_id=$boot kernel=$($release.kernel_release) node=$node profile=456 native_transcript=24 host_END_receipt=verified local_only=true no_global_registration=true"
 $final='RESULT status=LOCAL_C2_OUTPUT_OK code=0 stage=complete queued=26 returned=26 frames=24 matched=24 ts_matches=24 csd=1 eos=1 stop=1 release=1 hfi_ready=1 host_end_required=1'
 Need (@($out|Where-Object{$_ -cmatch '^LOCAL_C2_GATE_(?:ACCEPTED|REFUSED)'}).Count -eq 1 -and $out -ccontains $accepted) 'Local C2 native gate not verified'
 Need (@($out|Where-Object{$_ -cmatch '^RESULT '}).Count -eq 1 -and $out[-1] -ceq $final) 'Local C2 exact result or cleanup counters not proven'
 $c2Frames=@($out|Where-Object{$_ -cmatch '^C2_FRAME '})
 $pixels=@($out|Where-Object{$_ -cmatch '^C2_PIXELS '})
 Need ($pixels.Count -eq 24) 'Local C2 actual mapped graphic pixel evidence missing'
 foreach($e in @('C2_START rc=0','C2_QUEUE requested=26 accepted=26 rc=0','C2_STOP rc=0','C2_DETACH_LISTENER rc=0','C2_RELEASE rc=0')){Need (@($out|Where-Object{$_ -ceq $e}).Count -eq 1) 'Local C2 actual component start/queue/stop/release missing or duplicate'}
 Need ($c2Frames.Count -eq 24) 'Local C2 real frame count missing'
 $callbacks=@($out|Where-Object{$_ -cmatch '^C2_CALLBACK_SUMMARY '})
 Need ($callbacks.Count -eq 1 -and $callbacks[0] -cmatch '^C2_CALLBACK_SUMMARY received=26 batches=[1-9][0-9]* failed_works=0 errors=0 last_error=0 tripped=0 invalid_batches=0 pending=0 sealed=1$') 'Local C2 real callback ownership/teardown summary not proven'
 for($i=0;$i -lt 24;$i++){
  $idx=$i+2;$pts=1000000+125000*$i
  Need ($pixels[$i] -cmatch ('^C2_PIXELS frame='+$i+' Y=[0-9,]+ U=[0-9]+ V=[0-9]+ expected=[0-9,]+ row=[0-9,]+ col=[0-9,]+ content=match$')) 'Local C2 mapped pixel match missing'
  Need ($c2Frames[$i] -ceq "C2_FRAME n=$i index=$idx pts_us=$pts content=match timestamp=match") 'Local C2 ordered content/PTS not proven'
 }
 Healthy
 Need ((S 'cat /sys/bus/platform/devices/aa00000.video-codec/flame_status' 'local-c2-post-hfi') -ceq 'HFI_READY_UNVERIFIED_FRAME profile=456') 'Local C2 post-release core not ready'
 Need ((S 'cat /sys/module/venus_dec/parameters/flame_android_c2' 'local-c2-post-public-off') -ceq 'N') 'Public C2 gate changed'
 Need ((A @('shell','test ! -d /sys/module/venus_enc') 'local-c2-post-no-encoder' 8 -Optional).Code -eq 0) 'Unexpected encoder after proof'
 # Success only: remove the two test-owned temporary files, never remove
 # either marker or reload/unbind any kernel driver. On failure retain evidence.
 Check-Hash $proofRemote $proofSHA;Check-Hash $fixtureRemote $FixtureSHA
 [void](A @('shell',"rm $proofRemote $fixtureRemote") 'local-c2-clean-test-files' 8)
 Need ((A @('shell',"test ! -e $proofRemote && test ! -e $fixtureRemote") 'local-c2-clean-confirmed' 8 -Optional).Code -eq 0) 'Local C2 temporary cleanup unverified'
 $script:localC2Status='PASS_LOCAL_CODEC2_24'
 Step 'Actual local ComponentStore 24-frame output and independent second firmware END confirmed; global Android MediaCodec discovery remains OFF/unproven.'
}
