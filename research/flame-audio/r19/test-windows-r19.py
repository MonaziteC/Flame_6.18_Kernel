#!/usr/bin/env python3
from pathlib import Path
import unittest,re,tempfile,subprocess
P=Path(__file__).resolve().parent
ps=(P/'Test-AudioNormal-R19.ps1').read_text(); prep=(P/'Prepare-PersistReadOnly-R19.ps1').read_text()
def here(name,text=ps):return re.search(r"(?ms)\$"+name+r"\s*=\s*@'\n(.*?)\n'@",text)[1]
def run(body,data=None):return subprocess.run(['/bin/sh','-c',body],input=data,text=True,capture_output=True)
class RealProof(unittest.TestCase):
 def matching(self,bad=None):
  body=here('R19MatchingProbe')
  with tempfile.TemporaryDirectory(dir=P) as d:
   root=Path(d)
   names={'PRIMARY':'/vendor/lib/hw/audio.primary.msmnile.so','COMPANION':'/vendor/lib/libflamecirrusspkrprot.so','PLATFORM_XML':'/vendor/etc/audio_platform_info_flame_native.xml','MIXER_XML':'/vendor/etc/mixer_paths_flame_native.xml','POLICY_XML':'/vendor/etc/audio_policy_configuration.xml'}
   hashes={name:re.search(r'check_vendor '+name+r' [^ ]+ ([a-f0-9]{64})',body)[1] for name in names}
   cases=[]
   for name,orig in names.items():
    f=root/orig.lstrip('/');f.parent.mkdir(parents=True,exist_ok=True);f.write_text('synthetic_public_vendor');body=body.replace(orig,str(f));cases.append(f'"{f}") echo {"0"*64 if bad==name else hashes[name]};;')
   hw=root/'hw_platform';hw.write_text('BAD\n' if bad=='SMEM' else 'OEM\n');body=body.replace('/sys/devices/soc0/hw_platform',str(hw)).replace('/sys/devices/system/soc/soc0/hw_platform',str(root/'notpresent'))
   m=root/'apr'/'test' ; (m/'of_node').mkdir(parents=True);(m/'of_node/compatible').write_bytes(b'qcom,q6mvm-version\0');(m/'of_node/reg').write_bytes(b'\0\0\0\x08' if bad=='MVM_REG' else b'\0\0\0\x09');drv=root/'q6mvm-version';drv.mkdir();
   if bad!='MVM_BOUND':(m/'driver').symlink_to(drv)
   body=body.replace('/sys/bus/aprbus/devices/*',str(root/'apr')+'/*')
   cards=root/'cards';cards.write_text('other\n' if bad=='CARD' else '0 [GooglePixel4]: Google-Pixel-4\n');body=body.replace('/proc/asound/cards',str(cards))
   abi=root/'abi';abi.write_text('storage=24 read=24\n' if bad=='ABI' else 'storage=24,32 read=24\n');body=body.replace('/sys/module/flame_cirrus_persist_source/parameters/cal_storage_abi',str(abi))
   wire=root/'cvd_wire_abi';wire.write_text('legacy\n' if bad=='WIRE_ABI' else 'oem=0181/36/4/00011379\n');body=body.replace('/sys/module/flame_q6mvm_version/parameters/cvd_wire_abi',str(wire))
   reply=root/'reply_wire_abi';reply.write_text('old\n' if bad=='REPLY_ABI' else 'oem-v1/32;core=36/4,40/8;adm=40/8\n');body=body.replace('/sys/module/flame_avcs_v3_transaction/parameters/reply_wire_abi',str(reply))
   mi=root/'mountinfo';mi.write_text('2 1 8:2 / /vendor rw - ext4 /dev/dm-0 rw\n' if bad=='RW' else '2 1 8:2 / /vendor ro - ext4 /dev/dm-0 ro\n');body=body.replace('/proc/self/mountinfo',str(mi))
   cfg='0'*64 if bad=='CONFIG' else 'e434f39d396fd301621b4f6a2750decc04c7d13a0d5e0468d0ca619f11ee85d3'
   pre='zcat(){ echo synthetic_config; }; sha256sum(){ case "$1" in '+ ' '.join(cases)+f' *) cat >/dev/null; echo {cfg};; esac; }}\n'
   return run(pre+body)
 def test_actual_matched_all_pass(self):
  r=self.matching();self.assertEqual(r.returncode,0,r.stdout+r.stderr);self.assertIn('R19_MATCHED_IMAGE_VENDOR=1',r.stdout)
 def test_wrong_every_vendor_member_refused(self):
  for bad in ('PRIMARY','COMPANION','PLATFORM_XML','MIXER_XML','POLICY_XML'):
   r=self.matching(bad);self.assertNotEqual(r.returncode,0,bad);self.assertNotIn('R19_MATCHED_IMAGE_VENDOR=1',r.stdout)
 def test_wrong_actual_kernel_platform_refused(self):
  for bad in ('SMEM','MVM_REG','MVM_BOUND','CARD','ABI','WIRE_ABI','REPLY_ABI','RW','CONFIG'):
   r=self.matching(bad);self.assertNotEqual(r.returncode,0,bad);self.assertNotIn('R19_MATCHED_IMAGE_VENDOR=1',r.stdout)
 def test_matching_probe_identical(self):self.assertEqual(here('R19MatchingProbe'),here('R19MatchingProbe',prep))
class ActualLogGates(unittest.TestCase):
 def native_markers(self):
  b=ps[ps.index('function R19-RequiredNativeInit'):ps.index('function Has-ObservedFault')]
  return re.findall(r"'((?:Flame Native)[^']+)'",b.split('foreach($marker in @(')[1].split(')){')[0])
 def test_every_real_native_success_marker_and_pid(self):
  markers=self.native_markers();self.assertEqual(len(markers),13)
  log='\n'.join('12-29 01:01:10.000 17919 18100 I FlameNative: '+m for m in markers)+'\n'
  r=run(here('NativeHalObserver'),log);self.assertEqual(r.returncode,0,r.stderr)
  for marker in markers:self.assertIn('pid=17919 '+marker,r.stdout)
 def test_native_failure_and_raw_payload_excluded(self):
  rows=['12-29 01:00:00.000 17919 17919 E FlameNative: Flame Native init genuine CORE V3 proof rejected ret=-13','12-29 01:00:00.100 17919 17919 E FlameNative: Flame Native init real CVD 31-byte ABI verified data=PRIVATE','12-29 01:00:00.200 17919 17919 I Cirrus: impedance PRIVATE']
  r=run(here('NativeHalObserver'),'\n'.join(rows)+'\n');self.assertIn('proof rejected ret=-13',r.stdout);self.assertNotIn('PRIVATE',r.stdout);self.assertNotIn('real CVD 31-byte ABI verified',r.stdout)
 def test_matched_kernel_cvd_core_and_no_raw(self):
  rows=['[ 123.0] Flame CVD MVM GET ACK bytes=31','[ 123.1] Flame normal native CORE V3 Ready ret=0','[ 123.2] Flame CVD MVM GET unavailable err=-19','[ 123.3] Flame AVCS R14 MAP ACK','[ 123.4] Flame CVD MVM GET ACK bytes=31 data=PRIVATE','[ 123.5] V18 PS[old] Flame CVD MVM GET ACK bytes=31']
  r=run(here('SafeKernelObserver'),'\n'.join(rows)+'\n');self.assertIn('GET ACK bytes=31',r.stdout);self.assertIn('CORE V3 Ready ret=0',r.stdout);self.assertIn('GET unavailable err=-19',r.stdout);self.assertNotIn('PRIVATE',r.stdout);self.assertNotIn('123.5',r.stdout)
 def test_matched_oem_structural_markers_no_raw(self):
  rows=['[ 124.0] Flame CVD matched wire hdr=0x0181 pkt=36 payload=4 opcode=0x00011379','[ 124.1] Flame CVD MVM GET ACK bytes=31','[ 124.2] Flame CVD matched wire reject reason=envelope hdr=0x0181 pkt=35 payload=3 opcode=0x00011379 err=-71','[ 124.3] Flame CVD matched wire reject reason=nonprintable hdr=0x0181 pkt=36 payload=4 opcode=0x00011379 err=-71','[ 124.4] Flame CVD matched wire hdr=0x0181 pkt=36 payload=4 opcode=0x00011379 version=PRIVATE','[ 124.5] Flame CVD matched wire reject reason=PRIVATE hdr=0x0181 pkt=36 payload=4 opcode=0x00011379 err=-71','[ 124.6] V18 PS[old] Flame CVD matched wire hdr=0x0181 pkt=36 payload=4 opcode=0x00011379']
  r=run(here('SafeKernelObserver'),'\n'.join(rows)+'\n');self.assertEqual(r.returncode,0,r.stderr)
  for i in range(4):self.assertIn('124.'+str(i),r.stdout)
  for i in range(4,7):self.assertNotIn('124.'+str(i),r.stdout)
  self.assertNotIn('PRIVATE',r.stdout)
 def test_no_old_r17_ack_or_wrong_tuple_satisfies_success(self):
  b=ps[ps.index('function Wait-NormalRegistration'):ps.index('function R19-MarkerMatches')]
  m=re.search(r"if\(\$k -cmatch '([^']+)'",b);self.assertIsNotNone(m)
  p=m[1]
  self.assertTrue(re.search(p,'[ 124.0] Flame CVD matched wire hdr=0x0181 pkt=36 payload=4 opcode=0x00011379\r\n'))
  self.assertFalse(re.search(p,'[ 124.0] Flame CVD MVM GET ACK bytes=31\n'))
  self.assertFalse(re.search(p,'[ 124.0] Flame CVD matched wire hdr=0x0181 pkt=35 payload=3 opcode=0x00011379\n'))
  self.assertFalse(re.search(p,'[ 124.0] Flame CVD matched wire hdr=0x0050 pkt=24 payload=4 opcode=0x00011379\n'))
  for tok in ('Flame CVD MVM GET ACK bytes=31','Flame AVCS R14 MAP ACK','Flame AVCS R14 REGISTER ACK','Flame AVCS R14 UNMAP ACK','Flame normal native CORE V3 Ready ret=0','R19-RequiredNativeInit $n'):self.assertIn(tok,b)
 def test_cvd_reject_stops_only_current_attempt(self):
  b=ps[ps.index('function R19-LiveCheck'):ps.index('function R19-StorageProof')]
  self.assertLess(b.index('$current=$safe.Substring($script:armOffset)'),b.index('Flame CVD matched wire reject reason='))
  self.assertIn('Current actual native CVD wire/GET rejected. No retry or extra DSP query',b)
 def test_multiple_lines_and_new_pid_only(self):
  markers=self.native_markers();new='\n'.join('pid=17919 '+x for x in markers)
  old='\n'.join('pid=811 '+x for x in markers)
  current='\n'.join(x for x in (old+'\n'+new).splitlines() if re.search(r'(?:^|\s)pid=17919\s',x))
  self.assertTrue(all(re.search(re.escape(m)+r'\r?$',current,re.M) for m in markers))
  self.assertFalse(all(re.search(re.escape(m)+r'\r?$','\n'.join(current.splitlines()[:-1]),re.M) for m in markers))
  self.assertNotIn('pid=811',current)
class RepeatMarkers(unittest.TestCase):
 def test_clean_generations_exact_filter(self):
  rows=['[ 200.0] Flame normal clean standby retired generation=1','[ 200.1] Flame normal clean standby new generation=2','[ 200.2] Flame normal clean standby retired generation=2','[ 200.3] Flame normal clean standby retired generation=9 raw=PRIVATE','[ 200.4] V18 PS[old] Flame normal clean standby new generation=3','[ 200.5] Flame normal clean standby new generation=PRIVATE']
  r=run(here('SafeKernelObserver'),'\n'.join(rows)+'\n');self.assertEqual(r.returncode,0,r.stderr)
  for i in range(3):self.assertIn('200.'+str(i),r.stdout)
  for i in range(3,6):self.assertNotIn('200.'+str(i),r.stdout)
  self.assertNotIn('PRIVATE',r.stdout)
 def test_real_phase_proof_markers_and_boundaries(self):
  b=ps[ps.index('function R19-PlaybackPhaseProof'):ps.index('function R19-UpdatePeriodEvidence')]
  for tok in ('$phase=$Full.Substring($PhaseStart)','$generation -ne ($Previous+[UInt64]1)','$retiredGeneration -ne $generation','$absoluteRetire=$PhaseStart+$retire[0].Index','$PhaseStart+$fresh[0].Index+$fresh[0].Length','$proof=$Full.Substring($begin,$absoluteRetire-$begin)','$events=$Full.Substring($eventBegin,$absoluteRetire-$eventBegin)','$close[$close.Count-1].Index -le $unmute[$unmute.Count-1].Index','$a.Index -lt $d.Index','$a.Groups[2].Value -ceq $d.Groups[2].Value','$m.Index -lt $a.Index','$m.Groups[1].Value -ceq $a.Groups[3].Value'):
   self.assertIn(tok,b)
  for tok in ('RX group OFF ACK','TX group OFF ACK','RX STOP ACK','TX STOP ACK','RX BE released borrow; no STOP'):
   self.assertIn(tok,b)
 def test_actual_fresh_marker_and_single_core_anchor_patterns(self):
  b=ps[ps.index('function R19-PlaybackPhaseProof'):ps.index('function R19-UpdatePeriodEvidence')]
  def exact(pattern,text):return list(re.finditer(r'(?m)^\[[ \t0-9.]+\][ \t]+'+pattern+r'\r?$',text))
  ret=re.search(r"\$retire=R19-MarkerMatches \$phase '([^']+)'",b)[1];new=re.search(r"\$fresh=R19-MarkerMatches \$phase '([^']+)'",b)[1]
  logs='[ 120.0] Flame normal clean standby retired generation=1\r\n[ 130.0] Flame normal clean standby new generation=2\r\n[ 140.0] Flame normal clean standby retired generation=2\r\n'
  self.assertEqual([int(x[1]) for x in exact(ret,logs)],[1,2]);self.assertEqual([int(x[1]) for x in exact(new,logs)],[2]);self.assertFalse(exact(new,'old Flame normal clean standby new generation=2\n'))
  self.assertFalse(exact(new,'[ 130.0] Flame normal clean standby new generation=2 garbage\n'))
 def test_period_evidence_pattern_and_same_running_path(self):
  b=ps[ps.index('function R19-UpdatePeriodEvidence'):ps.index('function R19-ObservePlaybackCycle')]
  p=re.search(r"\$blocks=\[regex\]::Matches\(\$Text,'([^']+)'",b)[1]
  rows='PCM_PATH=/proc/asound/card0/pcm0p/sub0\r\nstate: RUNNING\r\nhw_ptr: 4096\r\nPCM_PATH=/proc/asound/card0/pcm13p/sub0\r\nstate: RUNNING\r\nhw_ptr: 8192\r\nPCM_PATH=/proc/asound/card1/pcm0p/sub0\r\nstate: RUNNING\r\nhw_ptr: 65536\r\nPCM42_CAPTURE_VISIBLE_SUBSTREAMS=1\r\n'
  self.assertEqual([m[1] for m in re.finditer(p.replace('\\z','\\Z'),rows)],['/proc/asound/card0/pcm0p/sub0','/proc/asound/card0/pcm13p/sub0'])
  self.assertIn('$Last.ContainsKey($path) -and $p -gt $Last[$path]',b);self.assertIn(r'state[ \t]*:[ \t]*RUNNING',b)
  self.assertIn('$Last.Clear()',b)
class PreservedEntry(unittest.TestCase):
 def test_original_validated_persist_shell_unchanged(self):
  old=Path('/tmp/r15-agent4/repair/Prepare-PersistReadOnly-R16.ps1').read_text()
  self.assertEqual(here('PersistProbe',prep),here('PersistProbe',old));self.assertEqual(here('PersistProbe'),here('PersistProbe',prep))
 def test_fresh_order_no_recovery(self):
  self.assertNotIn('ResumePreArm',ps);self.assertNotIn('VerifyPriorPreArmAttempt',ps)
  b=ps[ps.index('function Start-NormalHalOnce'):ps.index('function R19-CheckFreshServices')]
  order=['R19-MatchingProof','R19-AssertNoOldRemoteEvidence','R19-GraphCheck','R19-StorageProof','R19-CreateAttemptLock','setprop ctl.stop audioserver','R19-SettledAfterAudioserverStop','setprop ctl.stop vendor.audio-hal','R19-WaitBothStopped','nativeArmOffset','$script:armIssued=$true','R19-GeneralArmGuard','setprop ctl.start vendor.audio-hal','R19-WaitNewPrimary','setprop ctl.start audioserver',"$state -ceq 'consumed'"]
  at=-1
  for tok in order:at=b.index(tok,at+1)
 def test_r18_guard_requires_readonly_abi_before_single_arm(self):
  b=ps[ps.index('function R19-GeneralArmGuard'):ps.index('function R19-WaitNewPrimary')]
  self.assertLess(b.index('oem=0181/36/4/00011379'),b.index("printf 'arm\\n' > /sys/module/flame_audio_owner/parameters/normal_init"))
  self.assertEqual(ps.count("printf 'arm\\n' >"),1)
 def test_no_host_mixer_get_or_force(self):
  self.assertNotRegex(ps,r'(?im)(?:tinymix|amixer|setenforce|tinyplay|tinycap|kill -9)\s')
  self.assertIn('Flame normal native CORE V3 Ready ret=0',ps);self.assertIn('Flame CVD MVM GET ACK bytes=31',ps)
  self.assertIn('R19_NATIVE_INIT_ACTUAL_CVD31_CORE_READY=1',ps)
 def test_feedback_not_claimed_from_registration(self):
  b=ps[ps.index('function R19-PlaybackPhaseProof'):ps.index('function R19-UpdatePeriodEvidence')]
  for tok in ('per-unit original Cirrus source accepted','protected playback health verified','paired amp unmute readback PASS','paired amp close readback PASS','ADM OPEN/MATRIX/PP','ASM OPEN/FORMAT/PP'):
   self.assertIn(tok,b)
  self.assertIn("if ($missing.Count) {throw",b)
 def test_r19_reply_marker_before_single_arm(self):
  b=ps[ps.index('function R19-GeneralArmGuard'):ps.index('function R19-WaitNewPrimary')]
  self.assertLess(b.index('oem-v1/32;core=36/4,40/8;adm=40/8'),b.index("printf 'arm\\n' > /sys/module/flame_audio_owner/parameters/normal_init"))
 def test_second_only_after_first_retirement_and_actual_user_confirmation(self):
  b=ps[ps.index('function R19-ObservePlaybackCycle'):ps.index('function Snapshot(')]
  seq=['R19-PlaybackPhaseProof','$proof.Generation','Read-Host','OPERATOR_REPORTED_AUDIBLE=YES','return $proof']
  i=-1
  for tok in seq:i=b.index(tok,i+1)
  self.assertIn("throw 'Software lifecycle proved, but actual audible sound not confirmed. No further playback.'",b)
  main=ps[ps.index('    if ($ObservePlayback) {',ps.index('try {\n    Mark "R19 normal protected audio observation')):]
  i=main.index('Wait-NormalRegistration');j=main.index('$one=R19-ObservePlaybackCycle 1',i);k=main.index('$two=R19-ObservePlaybackCycle 2 $one.Generation $one.RetireEnd',j)
  self.assertLess(i,j);self.assertLess(j,k)
  self.assertEqual(main.count('R19-ObservePlaybackCycle 1'),1);self.assertEqual(main.count('R19-ObservePlaybackCycle 2'),1)
  self.assertIn('R19-AssertSingleCore',b);self.assertNotRegex(b,r"(?:setprop ctl|printf 'arm|tinymix|tinyplay|input keyevent)")
 def test_actual_no_buffer_and_two_streams_started(self):
  self.assertIn('FileAccess]::Write,[IO.FileShare]::Read,1,[IO.FileOptions]::WriteThrough',ps)
  self.assertIn('Start-Live\n    Start-NativeLive',ps);self.assertIn('Stop-NativeLive',ps);self.assertIn('NATIVE_LIVE_READY=1',ps)
if __name__=='__main__':unittest.main(verbosity=2)
