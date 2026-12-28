#!/usr/bin/env python3
from pathlib import Path
import unittest,re,tempfile,subprocess
P=Path(__file__).resolve().parent
ps=(P/'Test-AudioNormal-R17.ps1').read_text(); prep=(P/'Prepare-PersistReadOnly-R17.ps1').read_text()
def here(name,text=ps):return re.search(r"(?ms)\$"+name+r"\s*=\s*@'\n(.*?)\n'@",text)[1]
def run(body,data=None):return subprocess.run(['/bin/sh','-c',body],input=data,text=True,capture_output=True)
class RealProof(unittest.TestCase):
 def matching(self,bad=None):
  body=here('R17MatchingProbe')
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
   mi=root/'mountinfo';mi.write_text('2 1 8:2 / /vendor rw - ext4 /dev/dm-0 rw\n' if bad=='RW' else '2 1 8:2 / /vendor ro - ext4 /dev/dm-0 ro\n');body=body.replace('/proc/self/mountinfo',str(mi))
   cfg='0'*64 if bad=='CONFIG' else 'e434f39d396fd301621b4f6a2750decc04c7d13a0d5e0468d0ca619f11ee85d3'
   pre='zcat(){ echo synthetic_config; }; sha256sum(){ case "$1" in '+ ' '.join(cases)+f' *) cat >/dev/null; echo {cfg};; esac; }}\n'
   return run(pre+body)
 def test_actual_matched_all_pass(self):
  r=self.matching();self.assertEqual(r.returncode,0,r.stdout+r.stderr);self.assertIn('R17_MATCHED_IMAGE_VENDOR=1',r.stdout)
 def test_wrong_every_vendor_member_refused(self):
  for bad in ('PRIMARY','COMPANION','PLATFORM_XML','MIXER_XML','POLICY_XML'):
   r=self.matching(bad);self.assertNotEqual(r.returncode,0,bad);self.assertNotIn('R17_MATCHED_IMAGE_VENDOR=1',r.stdout)
 def test_wrong_actual_kernel_platform_refused(self):
  for bad in ('SMEM','MVM_REG','MVM_BOUND','CARD','ABI','RW','CONFIG'):
   r=self.matching(bad);self.assertNotEqual(r.returncode,0,bad);self.assertNotIn('R17_MATCHED_IMAGE_VENDOR=1',r.stdout)
 def test_matching_probe_identical(self):self.assertEqual(here('R17MatchingProbe'),here('R17MatchingProbe',prep))
class ActualLogGates(unittest.TestCase):
 def native_markers(self):
  b=ps[ps.index('function R17-RequiredNativeInit'):ps.index('function Has-ObservedFault')]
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
 def test_multiple_lines_and_new_pid_only(self):
  markers=self.native_markers();new='\n'.join('pid=17919 '+x for x in markers)
  old='\n'.join('pid=811 '+x for x in markers)
  current='\n'.join(x for x in (old+'\n'+new).splitlines() if re.search(r'(?:^|\s)pid=17919\s',x))
  self.assertTrue(all(re.search(re.escape(m)+r'\r?$',current,re.M) for m in markers))
  self.assertFalse(all(re.search(re.escape(m)+r'\r?$','\n'.join(current.splitlines()[:-1]),re.M) for m in markers))
  self.assertNotIn('pid=811',current)
class PreservedEntry(unittest.TestCase):
 def test_original_validated_persist_shell_unchanged(self):
  old=Path('/tmp/r15-agent4/repair/Prepare-PersistReadOnly-R16.ps1').read_text()
  self.assertEqual(here('PersistProbe',prep),here('PersistProbe',old));self.assertEqual(here('PersistProbe'),here('PersistProbe',prep))
 def test_fresh_order_no_recovery(self):
  self.assertNotIn('ResumePreArm',ps);self.assertNotIn('VerifyPriorPreArmAttempt',ps)
  b=ps[ps.index('function Start-NormalHalOnce'):ps.index('function R17-CheckFreshServices')]
  order=['R17-MatchingProof','R17-AssertNoOldRemoteEvidence','R17-GraphCheck','R17-StorageProof','R17-CreateAttemptLock','setprop ctl.stop audioserver','R17-SettledAfterAudioserverStop','setprop ctl.stop vendor.audio-hal','R17-WaitBothStopped','nativeArmOffset','$script:armIssued=$true','R17-GeneralArmGuard','setprop ctl.start vendor.audio-hal','R17-WaitNewPrimary','setprop ctl.start audioserver',"$state -ceq 'consumed'"]
  at=-1
  for tok in order:at=b.index(tok,at+1)
 def test_no_host_mixer_get_or_force(self):
  self.assertNotRegex(ps,r'(?im)(?:tinymix|amixer|setenforce|tinyplay|tinycap|kill -9)\s')
  self.assertIn('Flame normal native CORE V3 Ready ret=0',ps);self.assertIn('Flame CVD MVM GET ACK bytes=31',ps)
  self.assertIn('R17_NATIVE_INIT_ACTUAL_CVD31_CORE_READY=1',ps)
 def test_feedback_not_claimed_from_registration(self):
  b=ps[ps.index('function R17-SummarizeNativeAndFeedback'):ps.index('function Snapshot(')]
  for tok in ('per-unit original Cirrus source accepted','protected playback health verified','paired amp unmute readback PASS','paired amp close readback PASS','ADM OPEN/MATRIX/PP','ASM OPEN/FORMAT/PP'):
   self.assertIn(tok,b)
  self.assertIn('if(!$ok -and $ObservePlayback){throw',b)
 def test_actual_no_buffer_and_two_streams_started(self):
  self.assertIn('FileAccess]::Write,[IO.FileShare]::Read,1,[IO.FileOptions]::WriteThrough',ps)
  self.assertIn('Start-Live\n    Start-NativeLive',ps);self.assertIn('Stop-NativeLive',ps);self.assertIn('NATIVE_LIVE_READY=1',ps)
if __name__=='__main__':unittest.main(verbosity=2)
