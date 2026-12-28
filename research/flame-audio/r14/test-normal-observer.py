#!/usr/bin/env python3
"""Execute the actual safe AWK allowlist and PCM metadata probes on fixtures."""
from pathlib import Path
import unittest,re,tempfile,subprocess
p=Path(__file__).parent
ps=(p/'Test-AudioNormal.ps1').read_text()
def here(name):return re.search(r"(?ms)^\$"+name+r" = @'\n(.*?)\n'@$",ps).group(1)
class Filter(unittest.TestCase):
 def run_filter(self,rows):
  return subprocess.run(['/bin/sh','-c',here('SafeKernelObserver')],input='\n'.join(rows)+'\n',capture_output=True,text=True,check=True).stdout
 def test_actual_success_markers(self):
  rows=[
   'Flame normal HAL type39 V3 step=53 ret=0 stage=3',
   'Flame AVCS R14 local release complete; genuine HAL type39 V3 registered; no playback',
   'Flame normal per-unit original Cirrus source accepted',
   'Flame normal media source app=69936 type=9 captured mask=0xf',
   'Flame normal AFE RX source verified','Flame normal AFE TX topology/common ACK',
   'Flame AFE protected RX group ON ACK','Flame AFE protected TX START ACK',
   'Flame normal Cirrus paired config/usecase ACK',
   'Flame normal stock VI report flags/R/Z matches accepted source',
   'Flame normal protected playback health verified',
   'Flame AFE normal RX BE adopted existing START ACK; no new START',
   'Flame normal ASM OPEN/FORMAT/PP ACK fe=1 session=2 app=69940',
   'Flame normal ADM OPEN/MATRIX/PP ACK fe=1 session=2 app=69940',
   'Flame protected paired amp unmute readback PASS','Flame protected paired amp close readback PASS',
  ]
  out=self.run_filter([f'[  12.{i:06}] private-hardware-prefix-0xdeadbeef: '+x for i,x in enumerate(rows)])
  for x in rows:self.assertIn(x,out)
  self.assertNotIn('0xdeadbeef',out)
 def test_calibration_contents_never_exported(self):
  out=self.run_filter(['[ 9.2] audio.cal bytes=3784ab0 SECRET','[ 9.3] voltage current R/Z = PRIVATE','[ 9.4] Flame normal protected playback health verified data=PRIVATE','[ 9.5] arbitrary app=123 type=9 payload=PRIVATE'])
  self.assertNotIn('PRIVATE',out);self.assertNotIn('SECRET',out)
 def test_factory_not_genuine(self):
  out=self.run_filter(['[ 1.0] Flame AVCS R14 local release complete; factory V3 registered; no playback'])
  self.assertNotIn('factory V3',out)
 def test_fault_sanitized(self):
  out=self.run_filter(['[ 2.0] arm-smmu translation fault 0xSECRET'])
  self.assertIn('KERNEL_IOMMU_FAULT_OBSERVED',out);self.assertNotIn('SECRET',out)
 def test_gate_error_markers(self):
  rows=['Flame protected paired amp open failed=-5 close=0/-1','Flame protected paired amp health failed=-19 close=0/0','Flame protected paired amp close failed=-5']
  out=self.run_filter(rows)
  for x in rows:self.assertIn(x,out)
 def test_wrong_app(self):
  out=self.run_filter(['Flame normal media source app=1234 type=9 captured mask=0xf'])
  self.assertNotIn('1234',out)
class Pcm(unittest.TestCase):
 def test_actual_metadata_only(self):
  with tempfile.TemporaryDirectory(dir=p) as t:
   r=Path(t); a=r/'proc/asound/card1/pcm42c/sub0';a.mkdir(parents=True)
   (a/'status').write_text('state: RUNNING\nowner_pid: 4321\nhw_ptr: 128\nappl_ptr: 256\nsecret: PCMData\n')
   (a/'hw_params').write_text('access: RW_INTERLEAVED\nformat: S16_LE\nchannels: 2\nrate: 48000\n')
   b=r/'proc/asound/card1/pcm0p/sub0';b.mkdir(parents=True);(b/'status').write_text('closed\n')
   out=subprocess.run(['/bin/sh','-c',here('PcmProbe').replace('/proc/asound',str(r/'proc/asound'))],capture_output=True,text=True,check=True).stdout
   for x in ('PCM42_CAPTURE_NODE_COUNT=1','state: RUNNING','hw_ptr: 128','appl_ptr: 256','format: S16_LE','channels: 2','rate: 48000','closed'):self.assertIn(x,out)
   for x in ('4321','PCMData'):self.assertNotIn(x,out)
class Static(unittest.TestCase):
 def test_no_mixer_or_pcm_write(self):
  self.assertNotRegex(ps,r'(?im)(?:tinymix|tinyplay|tinycap|am start|setenforce|blockdev|dd\s+if=|adb\s+pull|adb\s+push)\s')
  self.assertNotIn('audio.cal content',here('SafeKernelObserver'))
  self.assertIn('Physical sound audible is unverified',ps)
 def test_output_gate_distinct(self):
  self.assertIn('Paired_amp_unmute_actual_readback',ps)
  self.assertIn('Paired_amp_close_actual_readback',ps)
  self.assertIn('Normal_ASM_actual_ACK',ps)
  self.assertIn('Normal_ADM_actual_ACK',ps)
 def test_charging_and_actual_pcm(self):
  for token in ('dumpsys battery','PowerSupplyProbe','PCM42_CAPTURE_NODE_COUNT','ObservePlayback','Genuine_HAL_registration'):
   self.assertIn(token,ps)
if __name__=='__main__':unittest.main(verbosity=2)
