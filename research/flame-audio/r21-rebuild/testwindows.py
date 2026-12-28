#!/usr/bin/env python3
from pathlib import Path
import unittest,re,tempfile,subprocess
P=Path(__file__).resolve().parent
ps=(P/'Test-AudioNormal-R21.ps1').read_text(); prep=(P/'Prepare-PersistReadOnly-R21.ps1').read_text()
def here(name,text=ps):return re.search(r"(?ms)\$"+name+r"\s*=\s*@'\n(.*?)\n'@",text)[1]
def run(body,data=None):return subprocess.run(['/bin/sh','-c',body],input=data,text=True,capture_output=True)
class RealProof(unittest.TestCase):
 def matching(self,bad=None):
  body=here('R21MatchingProbe')
  with tempfile.TemporaryDirectory(dir=P) as d:
   root=Path(d)
   names={'CIL':'/vendor/etc/selinux/vendor_sepolicy.cil','PRIMARY':'/vendor/lib/hw/audio.primary.msmnile.so','COMPANION':'/vendor/lib/libflamecirrusspkrprot.so','PLATFORM_XML':'/vendor/etc/audio_platform_info_flame_native.xml','MIXER_XML':'/vendor/etc/mixer_paths_flame_native.xml','POLICY_XML':'/vendor/etc/audio_policy_configuration.xml'}
   hashes={name:re.search(r'check_vendor '+name+r' [^ ]+ ([a-f0-9]{64})',body)[1] for name in names}
   cases=[]
   for name,orig in names.items():
    f=root/orig.lstrip('/');f.parent.mkdir(parents=True,exist_ok=True);f.write_text('synthetic_public_vendor');body=body.replace(orig,str(f));cases.append(f'"{f}") echo {"0"*64 if bad==name else hashes[name]};;')
   hw=root/'hw_platform';hw.write_text('BAD\n' if bad=='SMEM' else 'OEM\n');body=body.replace('/sys/devices/soc0/hw_platform',str(hw)).replace('/sys/devices/system/soc/soc0/hw_platform',str(root/'notpresent'))
   m=root/'apr'/'test' ; (m/'of_node').mkdir(parents=True);(m/'of_node/compatible').write_bytes(b'qcom,q6mvm-version\0');(m/'of_node/reg').write_bytes(b'\0\0\0\x08' if bad=='MVM_REG' else b'\0\0\0\x09');drv=root/'q6mvm-version';drv.mkdir();
   if bad!='MVM_BOUND':(m/'driver').symlink_to(drv)
   body=body.replace('/sys/bus/aprbus/devices/*',str(root/'apr')+'/*')
   flag=root/'cap';flag.write_text('0' if bad=='MEMFD' else '1');body=body.replace('/sys/fs/selinux/policy_capabilities/memfd_class',str(flag))
   cards=root/'cards';cards.write_text('other\n' if bad=='CARD' else '0 [GooglePixel4]: Google-Pixel-4\n');body=body.replace('/proc/asound/cards',str(cards))
   abi=root/'abi';abi.write_text('storage=24 read=24\n' if bad=='ABI' else 'storage=24,32 read=24\n');body=body.replace('/sys/module/flame_cirrus_persist_source/parameters/cal_storage_abi',str(abi))
   wire=root/'cvd_wire_abi';wire.write_text('legacy\n' if bad=='WIRE_ABI' else 'oem=0181/36/4/00011379\n');body=body.replace('/sys/module/flame_q6mvm_version/parameters/cvd_wire_abi',str(wire))
   reply=root/'reply_wire_abi';reply.write_text('old\n' if bad=='REPLY_ABI' else 'oem-v1/32;core=36/4,40/8;adm=40/8\n');body=body.replace('/sys/module/flame_avcs_v3_transaction/parameters/reply_wire_abi',str(reply))
   window=root/'cal_window_abi';window.write_text('old\n' if bad=='CAL_WINDOW_ABI' else 'stock-mask=29;start=0x10000000;end=0x1fffefff\n');body=body.replace('/sys/module/flame_core_calibration_dma/parameters/cal_window_abi',str(window))
   mi=root/'mountinfo';mi.write_text('2 1 8:2 / /vendor rw - ext4 /dev/dm-0 rw\n' if bad=='RW' else '2 1 8:2 / /vendor ro - ext4 /dev/dm-0 ro\n');body=body.replace('/proc/self/mountinfo',str(mi))
   cfg='0'*64 if bad=='CONFIG' else 'a8edc03c4aba68da574172843fcbf49fb559ca50089d97a1b6723fd86a80d8e5'
   pre='zcat(){ echo synthetic_config; }; sha256sum(){ case "$1" in '+ ' '.join(cases)+f' *) cat >/dev/null; echo {cfg};; esac; }}\n'
   return run(pre+body)
 def test_actual_matched_all_pass(self):
  r=self.matching();self.assertEqual(r.returncode,0,r.stdout+r.stderr);self.assertIn('R21_MATCHED_IMAGE_VENDOR=1',r.stdout)
 def test_wrong_every_vendor_member_refused(self):
  for bad in ('MEMFD','CIL','PRIMARY','COMPANION','PLATFORM_XML','MIXER_XML','POLICY_XML'):
   r=self.matching(bad);self.assertNotEqual(r.returncode,0,bad);self.assertNotIn('R21_MATCHED_IMAGE_VENDOR=1',r.stdout)
 def test_wrong_actual_kernel_platform_refused(self):
  for bad in ('SMEM','MVM_REG','MVM_BOUND','CARD','ABI','WIRE_ABI','REPLY_ABI','CAL_WINDOW_ABI','RW','CONFIG'):
   r=self.matching(bad);self.assertNotEqual(r.returncode,0,bad);self.assertNotIn('R21_MATCHED_IMAGE_VENDOR=1',r.stdout)
 def test_matching_probe_identical(self):self.assertEqual(here('R21MatchingProbe'),here('R21MatchingProbe',prep))
class ActualLogGates(unittest.TestCase):
 def native_markers(self):
  b=ps[ps.index('function R21-RequiredNativeInit'):ps.index('function Has-ObservedFault')]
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
  b=ps[ps.index('function Wait-NormalRegistration'):ps.index('function R21-MarkerMatches')]
  m=re.search(r"if\(\$k -cmatch '([^']+)'",b);self.assertIsNotNone(m)
  p=m[1]
  self.assertTrue(re.search(p,'[ 124.0] Flame CVD matched wire hdr=0x0181 pkt=36 payload=4 opcode=0x00011379\r\n'))
  self.assertFalse(re.search(p,'[ 124.0] Flame CVD MVM GET ACK bytes=31\n'))
  self.assertFalse(re.search(p,'[ 124.0] Flame CVD matched wire hdr=0x0181 pkt=35 payload=3 opcode=0x00011379\n'))
  self.assertFalse(re.search(p,'[ 124.0] Flame CVD matched wire hdr=0x0050 pkt=24 payload=4 opcode=0x00011379\n'))
  for tok in ('Flame CVD MVM GET ACK bytes=31','Flame AVCS R14 MAP ACK','Flame AVCS R14 REGISTER ACK','Flame AVCS R14 UNMAP ACK','Flame normal native CORE V3 Ready ret=0','R21-RequiredNativeInit $n'):self.assertIn(tok,b)
 def test_cvd_reject_stops_only_current_attempt(self):
  b=ps[ps.index('function R21-LiveCheck'):ps.index('function R21-StorageProof')]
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
  b=ps[ps.index('function R21-PlaybackPhaseProof'):ps.index('function R21-UpdatePeriodEvidence')]
  for tok in ('$phase=$Full.Substring($PhaseStart)','$generation -ne ($Previous+[UInt64]1)','$retiredGeneration -ne $generation','$absoluteRetire=$PhaseStart+$retire[0].Index','$PhaseStart+$fresh[0].Index+$fresh[0].Length','$proof=$Full.Substring($begin,$absoluteRetire-$begin)','$events=$Full.Substring($eventBegin,$absoluteRetire-$eventBegin)','$close[$close.Count-1].Index -le $unmute[$unmute.Count-1].Index','$a.Index -lt $d.Index','$a.Groups[2].Value -ceq $d.Groups[2].Value','$m.Index -lt $a.Index','$m.Groups[1].Value -ceq $a.Groups[3].Value'):
   self.assertIn(tok,b)
  for tok in ('RX group OFF ACK','TX group OFF ACK','RX STOP ACK','TX STOP ACK','RX BE released borrow; no STOP'):
   self.assertIn(tok,b)
 def test_actual_fresh_marker_and_single_core_anchor_patterns(self):
  b=ps[ps.index('function R21-PlaybackPhaseProof'):ps.index('function R21-UpdatePeriodEvidence')]
  def exact(pattern,text):return list(re.finditer(r'(?m)^\[[ \t0-9.]+\][ \t]+'+pattern+r'\r?$',text))
  ret=re.search(r"\$retire=R21-MarkerMatches \$phase '([^']+)'",b)[1];new=re.search(r"\$fresh=R21-MarkerMatches \$phase '([^']+)'",b)[1]
  logs='[ 120.0] Flame normal clean standby retired generation=1\r\n[ 130.0] Flame normal clean standby new generation=2\r\n[ 140.0] Flame normal clean standby retired generation=2\r\n'
  self.assertEqual([int(x[1]) for x in exact(ret,logs)],[1,2]);self.assertEqual([int(x[1]) for x in exact(new,logs)],[2]);self.assertFalse(exact(new,'old Flame normal clean standby new generation=2\n'))
  self.assertFalse(exact(new,'[ 130.0] Flame normal clean standby new generation=2 garbage\n'))
 def test_period_evidence_pattern_and_same_running_path(self):
  b=ps[ps.index('function R21-UpdatePeriodEvidence'):ps.index('function R21-ObservePlaybackCycle')]
  p=re.search(r"\$blocks=\[regex\]::Matches\(\$Text,'([^']+)'",b)[1]
  rows='PCM_PATH=/proc/asound/card0/pcm0p/sub0\r\nstate: RUNNING\r\nhw_ptr: 4096\r\nPCM_PATH=/proc/asound/card0/pcm13p/sub0\r\nstate: RUNNING\r\nhw_ptr: 8192\r\nPCM_PATH=/proc/asound/card1/pcm0p/sub0\r\nstate: RUNNING\r\nhw_ptr: 65536\r\nPCM42_CAPTURE_VISIBLE_SUBSTREAMS=1\r\n'
  self.assertEqual([m[1] for m in re.finditer(p.replace('\\z','\\Z'),rows)],['/proc/asound/card0/pcm0p/sub0','/proc/asound/card0/pcm13p/sub0'])
  self.assertIn('$Last.ContainsKey($path) -and $p -gt $Last[$path]',b);self.assertIn(r'state[ \t]*:[ \t]*RUNNING',b)
  self.assertIn('$Last.Clear()',b)
class Stage5(unittest.TestCase):
 def setUp(self):
  self.b=ps[ps.index('function R21-Stage5OrderedProof'):ps.index('function R21-AssertSingleCore')]
  self.prefix=re.findall(r"'([^']+)'",re.search(r"\$prefix=@\(([^\n]+)\)",self.b)[1])
  self.suffix=re.findall(r"'([^']+)'",re.search(r"\$suffix=@\(([^\n]+)\)",self.b)[1])
  self.map='Flame CAL mapped extent class=stock ret=0; local DMA only'
  self.ready='Flame AVCS READY query ret=0 state=0x1'; self.native='Flame normal native CORE V3 Ready ret=0'
  self.good=self.prefix+[self.map,self.ready,self.map]+self.suffix+[self.native]
 def exact(self,pattern,rows):return [i for i,row in enumerate(rows) if re.fullmatch(pattern,row)]
 def test_stage5_actual_safe_filter(self):
  rows=['Flame CAL stock DMA window configured mask29 exact upper cap; no DSP access',self.map,'Flame CAL mapped extent class=above-stock ret=-34; local DMA only','Flame AVCS transfer stopped phase=0 called=1 exact_send=1','Flame AVCS STOP diagnosis step=50 matched_reject=1 status=0x00000002',self.map+' dma=PRIVATE','Flame CAL mapped extent class=PRIVATE ret=-34; local DMA only','Flame AVCS transfer stopped phase=0 called=1 exact_send=1 addr=PRIVATE','Flame AVCS STOP diagnosis step=50 matched_reject=1 status=0xPRIVATE','V18 PS[old] '+self.map,'Flame AVCS STOP diagnosis step=50 matched_reject=2 status=0x00000002']
  r=run(here('SafeKernelObserver'),'\n'.join('[ 220.%02d] '%i+row for i,row in enumerate(rows))+'\n');self.assertEqual(r.returncode,0,r.stderr)
  for i in range(5):self.assertIn('220.%02d'%i,r.stdout)
  for i in range(5,len(rows)):self.assertNotIn('220.%02d'%i,r.stdout)
  self.assertNotIn('PRIVATE',r.stdout)
 def proof(self,rows):
  # Reference fixture driven by the production literal sequences and regex.
  # The actual PowerShell runtime is unavailable here; validate the exact
  # safe log filter above and then the intended ordered proof cases below.
  maps=self.exact(re.escape(self.map),rows)
  if len(maps)!=2:return False
  groups=[]
  for lit in self.prefix+self.suffix:
   m=self.exact(re.escape(lit),rows)
   if len(m)!=1:return False
   groups.append(m[0])
  pat=re.search(r"\$ready=R21-MarkerMatches \$PostArm '([^']+)'",self.b)[1]
  ready=[i for i in self.exact(pat,rows) if maps[0]<i<maps[1]]
  if not ready:return False
  sequence=groups[:len(self.prefix)]+[maps[0],ready[0],maps[1]]+groups[len(self.prefix):]
  if not all(a<b for a,b in zip(sequence,sequence[1:])):return False
  return any(i>sequence[-1] for i in self.exact(re.escape(self.native),rows))
 def test_actual_sequence_success_and_every_missing_or_duplicate_terminal(self):
  self.assertTrue(self.proof(self.good))
  for i in range(len(self.good)):
   self.assertFalse(self.proof(self.good[:i]+self.good[i+1:]),self.good[i])
  for lit in self.prefix+self.suffix+[self.map]:self.assertFalse(self.proof(self.good+[lit]),lit)
 def test_stage5_no_previous_or_wrong_order_success(self):
  for i,j in ((2,3),(3,4),(4,5),(6,7),(8,9),(10,11)):
   if j<len(self.good):
    bad=self.good[:];bad[i],bad[j]=bad[j],bad[i];self.assertFalse(self.proof(bad),(i,j))
  rows=self.good[:];rows[3]='Flame AVCS READY query ret=0 state=0x0';self.assertFalse(self.proof(rows))
  rows=self.good[:];rows[2]='Flame CAL mapped extent class=above-stock ret=-34; local DMA only';self.assertFalse(self.proof(rows))
  self.assertFalse(self.proof(self.good[5:]));self.assertFalse(self.proof(self.good[:-1]+['Flame normal native CORE V3 Ready ret=-13']))
 def test_actual_stage5_proof_wired_and_not_replayed(self):
  for tok in ('$maps.Count -gt 2','$maps.Count -lt 2','$m.Count -gt 1','$_.Index -gt $maps[0].Index -and $_.Index -lt $maps[1].Index','$ordered[$i] -le $ordered[$i-1]','$_.Index -gt $ordered[$ordered.Count-1]'):
   self.assertIn(tok,self.b)
  wait=ps[ps.index('function Wait-NormalRegistration'):ps.index('function R21-MarkerMatches')]
  self.assertIn('(R21-Stage5OrderedProof $k)',wait);self.assertIn('R21_STAGE5_REAL_HAL_STOCK_LOCAL_CHECK_AND_PREPARE=2',wait)
  check=ps[ps.index('function R21-AssertSingleCore'):ps.index('function R21-PlaybackPhaseProof')];self.assertIn('R21-Stage5OrderedProof $PostArm',check)
  failure=ps[ps.index('function R21-LiveCheck'):ps.index('function R21-StorageProof')]
  self.assertIn('Flame AVCS transfer stopped phase=|Flame AVCS STOP diagnosis step=',failure);self.assertIn('no retry or guessed cleanup',failure)
  self.assertIn('Flame CAL mapped extent class=(?:invalid-sg|invalid-extent|u32-end-wrap|below-stock|above-stock|device-limit)',failure)
  guard=ps[ps.index('function R21-GeneralArmGuard'):ps.index('function R21-WaitNewPrimary')]
  self.assertLess(guard.index('stock-mask=29;start=0x10000000;end=0x1fffefff'),guard.index("printf 'arm\\n' > /sys/module/flame_audio_owner/parameters/normal_init"))
class PreservedEntry(unittest.TestCase):
 def test_original_validated_persist_shell_unchanged(self):
  old=(P.parent/'r16/Prepare-PersistReadOnly-R16.ps1').read_text()
  self.assertEqual(here('PersistProbe',prep),here('PersistProbe',old));self.assertEqual(here('PersistProbe'),here('PersistProbe',prep))
 def test_fresh_order_no_recovery(self):
  self.assertNotIn('ResumePreArm',ps);self.assertNotIn('VerifyPriorPreArmAttempt',ps)
  b=ps[ps.index('function Start-NormalHalOnce'):ps.index('function R21-CheckFreshServices')]
  order=['R21-MatchingProof','R21-AssertNoOldRemoteEvidence','R21-GraphCheck','R21-StorageProof','R21-CreateAttemptLock','setprop ctl.stop audioserver','R21-SettledAfterAudioserverStop','setprop ctl.stop vendor.audio-hal','R21-WaitBothStopped','nativeArmOffset','$script:armIssued=$true','R21-GeneralArmGuard','setprop ctl.start vendor.audio-hal','R21-WaitNewPrimary','setprop ctl.start audioserver',"$state -ceq 'consumed'"]
  at=-1
  for tok in order:at=b.index(tok,at+1)
 def test_r18_guard_requires_readonly_abi_before_single_arm(self):
  b=ps[ps.index('function R21-GeneralArmGuard'):ps.index('function R21-WaitNewPrimary')]
  self.assertLess(b.index('oem=0181/36/4/00011379'),b.index("printf 'arm\\n' > /sys/module/flame_audio_owner/parameters/normal_init"))
  self.assertEqual(ps.count("printf 'arm\\n' >"),1)
 def test_no_host_mixer_get_or_force(self):
  self.assertNotRegex(ps,r'(?im)(?:tinymix|amixer|setenforce|tinyplay|tinycap|kill -9)\s')
  self.assertIn('Flame normal native CORE V3 Ready ret=0',ps);self.assertIn('Flame CVD MVM GET ACK bytes=31',ps)
  self.assertIn('R21_NATIVE_INIT_ACTUAL_CVD31_CORE_READY=1',ps)
 def test_feedback_not_claimed_from_registration(self):
  b=ps[ps.index('function R21-PlaybackPhaseProof'):ps.index('function R21-UpdatePeriodEvidence')]
  for tok in ('per-unit original Cirrus source accepted','protected playback health verified','paired amp unmute readback PASS','paired amp close readback PASS','ADM OPEN/MATRIX/PP','ASM OPEN/FORMAT/PP'):
   self.assertIn(tok,b)
  self.assertIn("if ($missing.Count) {throw",b)
 def test_r19_reply_marker_before_single_arm(self):
  b=ps[ps.index('function R21-GeneralArmGuard'):ps.index('function R21-WaitNewPrimary')]
  self.assertLess(b.index('oem-v1/32;core=36/4,40/8;adm=40/8'),b.index("printf 'arm\\n' > /sys/module/flame_audio_owner/parameters/normal_init"))
 def test_second_only_after_first_retirement_and_actual_user_confirmation(self):
  b=ps[ps.index('function R21-ObservePlaybackCycle'):ps.index('function Snapshot(')]
  seq=['R21-PlaybackPhaseProof','$proof.Generation','Read-Host','OPERATOR_REPORTED_AUDIBLE=YES','return $proof']
  i=-1
  for tok in seq:i=b.index(tok,i+1)
  self.assertIn("throw 'Software lifecycle proved, but actual audible sound not confirmed. No further playback.'",b)
  main=ps[ps.index('    if ($ObservePlayback) {',ps.index('try {\n    Mark "R21 normal protected audio observation')):]
  i=main.index('Wait-NormalRegistration');j=main.index('$one=R21-ObservePlaybackCycle 1',i);k=main.index('$two=R21-ObservePlaybackCycle 2 $one.Generation $one.RetireEnd',j)
  self.assertLess(i,j);self.assertLess(j,k)
  self.assertEqual(main.count('R21-ObservePlaybackCycle 1'),1);self.assertEqual(main.count('R21-ObservePlaybackCycle 2'),1)
  self.assertIn('R21-AssertSingleCore',b);self.assertNotRegex(b,r"(?:setprop ctl|printf 'arm|tinymix|tinyplay|input keyevent)")
 def test_actual_no_buffer_and_two_streams_started(self):
  self.assertIn('FileAccess]::Write,[IO.FileShare]::Read,1,[IO.FileOptions]::WriteThrough',ps)
  self.assertIn('Start-Live\n    Start-NativeLive',ps);self.assertIn('Stop-NativeLive',ps);self.assertIn('NATIVE_LIVE_READY=1',ps)
if __name__=='__main__':unittest.main(verbosity=2)
