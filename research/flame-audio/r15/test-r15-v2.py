#!/usr/bin/env python3
from pathlib import Path
import tempfile,subprocess,unittest,re
P=Path(__file__).resolve().parent
probe=(P/'PersistProbe-R15.sh').read_text()
funcs=probe.split('# Resolve actual original GPT child through normal stock by-name paths.')[0]
ps=(P/'Test-AudioNormal-R15-v2.ps1').read_text(); prep=(P/'Prepare-PersistReadOnly-R15.ps1').read_text()
base='/mnt/vendor/persist'; src='/mnt/vendor/flame-persist-ro'; audio=base+'/audio'; cal=audio+'/audio.cal'
ram='1 0 0:42 / /mnt rw,nosuid,nodev - tmpfs tmpfs rw,size=131072k'
flags='ro,nosuid,nodev,noexec,noatime'; sb='ro,norecovery'
def row(mp,root='/',dev='8:2',opts=flags,superopts=sb,fs='ext4'):
 return f'2 1 {dev} {root} {mp} {opts} - {fs} /dev/block/sda2 {superopts}'
def run_shell(body, env=None, data=None):
 return subprocess.run(['/bin/sh','-c',body],text=True,capture_output=True,input=data,env=env)
def here(name):return re.search(r"(?ms)^\$"+name+r" = @'\n(.*?)\n'@$",ps).group(1)
class MountParser(unittest.TestCase):
 def check(self,rows,call):
  with tempfile.TemporaryDirectory(dir=P) as d:
   f=Path(d)/'mountinfo';f.write_text('\n'.join(rows)+'\n')
   return run_shell(funcs+f'\nmajor=8:2\nfixture=\'{f}\'\n'+call+'\n')
 def state(self,rows,path,root):
  r=self.check(rows,f'mount_proof "$fixture" {path} {root}')
  self.assertEqual(r.returncode,0,r.stderr);return r.stdout.strip()
 def inv(self,rows,mode='alternate'):
  return self.check(rows,f'mount_inventory_ok "$fixture" {mode}').returncode
 def test_valid_original_source(self):self.assertEqual(self.state([ram,row(src)],src,'/'),'valid')
 def test_valid_audio_subtree(self):self.assertEqual(self.state([ram,row(src),row(audio,'/audio')],audio,'/audio'),'valid')
 def test_synonym_noload(self):self.assertEqual(self.state([ram,row(src,superopts='ro,noload')],src,'/'),'valid')
 def test_missing_mount(self):self.assertEqual(self.state([ram],src,'/'),'absent')
 def test_wrong_block(self):self.assertEqual(self.state([ram,row(src,dev='8:3')],src,'/'),'invalid')
 def test_wrong_root(self):self.assertEqual(self.state([ram,row(audio,'/')],audio,'/audio'),'invalid')
 def test_wrong_fs(self):self.assertEqual(self.state([ram,row(src,fs='f2fs')],src,'/'),'invalid')
 def test_no_noload(self):self.assertEqual(self.state([ram,row(src,superopts='ro')],src,'/'),'invalid')
 def test_rw_super(self):self.assertEqual(self.state([ram,row(src,superopts='rw,norecovery')],src,'/'),'invalid')
 def test_each_required_flag(self):
  for x in flags.split(','):
   self.assertEqual(self.state([ram,row(src,opts=','.join(y for y in flags.split(',') if y!=x))],src,'/'),'invalid',x)
 def test_stacked_mount_reject(self):self.assertEqual(self.state([ram,row(src),row(src)],src,'/'),'invalid')
 def test_inventory_whitelisted(self):self.assertEqual(self.inv([ram,row(src),row(audio,'/audio')]),0)
 def test_inventory_no_file_bind(self):self.assertNotEqual(self.inv([ram,row(src),row(cal,'/audio/audio.cal')]),0)
 def test_inventory_no_full_shadow(self):self.assertNotEqual(self.inv([ram,row(base)]),0)
 def test_inventory_existing_full(self):self.assertEqual(self.inv([ram,row(base)],'full'),0)
 def test_inventory_no_other_device_alias(self):self.assertNotEqual(self.inv([ram,row(src),row('/mnt/vendor/somewhere')]),0)
 def test_inventory_no_submount_under_audio(self):self.assertNotEqual(self.inv([ram,row(src),row(audio,'/audio'),row(audio+'/sub','/',dev='8:3')]),0)
 def test_inventory_leaves_unrelated_security_mount(self):self.assertEqual(self.inv([ram,row(src),row(audio,'/audio'),row(base+'/secnvm','/',dev='8:3')]),0)
 def test_mode_not_clobbered(self):
  r=self.check([ram,row(src),row(audio,'/audio')],'mode=audio-subtree; mount_inventory_ok "$fixture" alternate && printf "%s" "$mode"')
  self.assertEqual(r.stdout,'audio-subtree')
 def test_real_mnt_tmpfs(self):self.assertEqual(self.check([ram],'check_ram_mnt "$fixture"').returncode,0)
 def test_reject_wrong_mnt_fs(self):self.assertNotEqual(self.check([ram.replace('tmpfs tmpfs','ext4 ext4')],'check_ram_mnt "$fixture"').returncode,0)
class Observer(unittest.TestCase):
 def test_registration_without_readable_status(self):
  with tempfile.TemporaryDirectory(dir=P) as d:
   root=Path(d); (root/'pcm').write_text('00-42: Flame VI Hostless (*) :  : capture 1\n')
   r=run_shell(here('PcmProbe').replace('/proc/asound',str(root)))
   self.assertIn('PCM42_CAPTURE_REGISTRATION=PRESENT',r.stdout);self.assertIn('PCM42_CAPTURE_ACTIVITY=UNKNOWN',r.stdout)
 def test_registration_and_status(self):
  with tempfile.TemporaryDirectory(dir=P) as d:
   root=Path(d);(root/'pcm').write_text('00-42: Flame VI Hostless (*) :  : capture 1\n')
   rtd=root/'card0/pcm42c/sub0';rtd.mkdir(parents=True);(rtd/'status').write_text('state: RUNNING\nhw_ptr: 1000\nappl_ptr: 800\nowner_pid: private\n');(rtd/'hw_params').write_text('format: S16_LE\nchannels: 2\nrate: 48000\n')
   r=run_shell(here('PcmProbe').replace('/proc/asound',str(root)))
   self.assertIn('PCM42_CAPTURE_READABLE_STATUS=1',r.stdout);self.assertIn('state: RUNNING',r.stdout);self.assertNotIn('private',r.stdout)
 def filter(self,rows):return run_shell(here('SafeKernelObserver'),data='\n'.join(rows)+'\n').stdout
 def test_actual_postboot_logs(self):
  msgs=['Flame normal HAL deferred; no remote registration','Flame normal HAL postboot armed; no DSP command sent','Flame normal HAL postboot original source metadata ret=-13','Flame normal HAL postboot attempt consumed','Flame normal HAL type39 V3 step=53 ret=0 stage=3','Flame AVCS R14 local release complete; genuine HAL type39 V3 registered; no playback']
  out=self.filter(['[  5.100] arbitrary prefix '+i for i in msgs])
  for m in msgs:self.assertIn(m,out)
 def test_previous_boot_not_counted(self):
  out=self.filter(['[ 1.2] V18 PS[console-ramoops-0] Flame normal HAL type39 V3 step=53 ret=0 stage=3','[ 1.3] V18 PS[dmesg-ramoops-0] Kernel panic'])
  self.assertNotIn('step=53',out);self.assertNotIn('FATAL',out)
 def test_private_payload_omitted(self):
  out=self.filter(['[ 4.5] original audio.cal 0xPRIVATE','[ 5.5] Flame normal HAL postboot attempt consumed secret=PRIVATE','[ 6.5] arm-smmu translation fault PRIVATE'])
  self.assertNotIn('PRIVATE',out);self.assertIn('KERNEL_IOMMU_FAULT_OBSERVED',out)
 def test_actual_ion_metadata_only(self):
  out=self.filter(['[ 1.0] FL20DEV 6 25 13','[ 2.0] FLAME-ION: alloc failed mask=0x2000000 flags=0x0 len=4096 rc=-13','[ 2.1] FLAME-ION: alloc failed mask=0x2000000 flags=0x0 len=4096 rc=-13 addr=PRIVATE','[ 3.0] FL20DEV 6 25 0'])
  self.assertIn('FL20DEV 6 25 13',out);self.assertIn('mask=0x2000000 flags=0x0 len=4096 rc=-13',out);self.assertIn('FL20DEV 6 25 0',out);self.assertNotIn('PRIVATE',out)
 def test_endpoint_errors_no_raw_fields(self):
  public=['Flame normal cal open phase=provider ret=-13','Flame normal cal ioctl phase=credential ret=-1','Flame normal cal request op=200 type=39 size=36 extent=4096 phase=owner-adopt ret=-22','Flame normal cal request op=203 type=39 size=36 extent=4060 phase=owner-set ret=0']
  out=self.filter(public+['Flame normal cal request op=203 type=39 size=36 extent=4060 phase=owner-set ret=0 fd=PRIVATE','Flame normal cal request op=203 type=39 size=36 extent=4060 phase=unknown ret=-13'])
  for row in public:self.assertIn(row,out)
  self.assertNotIn('PRIVATE',out);self.assertNotIn('phase=unknown',out)
 def test_hal_classification_no_raw_payload(self):
  rows=['12-28 23:02:01.234 10 11 E ACDB-LOADER: ion_alloc_fd fails PRIVATE','12-28 23:02:02.345 10 11 E ACDB-LOADER: CORE_CUSTOM_TOPOLOGIES error PRIVATE','12-28 23:02:03.456 10 11 E audio_hw_primary: msm_audio_cal permission denied PRIVATE','12-28 23:02:04.567 10 11 E ACDB-LOADER: GET_AFE_COMMON_TABLE_SIZE failure PRIVATE']
  out=run_shell(here('SafeHalObserver'),data='\n'.join(rows)+'\n').stdout
  for marker in ('ACDB_ION_ALLOC_FAILURE','ACDB_CUSTOM_TOPOLOGY_FAILURE','ACDB_AUDIO_CAL_ENDPOINT_FAILURE','AUDIO_HAL_PERMISSION_DENIAL','ACDB_AFE_COMMON_TABLE_FAILURE'):
   self.assertIn(marker,out)
  self.assertNotIn('PRIVATE',out);self.assertNotIn('10 11',out)
class SafeIntegration(unittest.TestCase):
 def test_embedded_same_probe(self):
  for text in (ps,prep):self.assertIn("$PersistProbe = @'\n"+probe.rstrip('\n')+"\n'@",text)
 def test_no_unsafe_operations(self):
  self.assertEqual(probe.count('mount -t ext4'),1)
  self.assertEqual(probe.count('mount -o bind'),1)
  self.assertNotRegex(probe,r'(?m)^\s*(?:rm|rmdir|chmod|chown|setenforce|restorecon|chcon|umount|dd|cp|mv|blockdev)\s')
  self.assertNotRegex(probe,r'(?m)^\s*[^#\n]*>\s*"\$stock_cal"')
  self.assertNotRegex(probe,r'(?m)^\s*(?:cat|od|sha256sum|xxd)\s+"\$(?:source|stock)_cal"')
 def test_no_shadow_guard_before_source_mount(self):
  self.assertLess(probe.index('empty_dir "$stock_audio" || stop "stock RAM audio directory not empty;'),probe.index('mount -t ext4'))
  self.assertLess(probe.index('empty_dir "$stock_audio" || stop "stock audio directory not empty;'),probe.index('mount -o bind'))
 def test_once_order(self):
  block=ps[ps.index('function Start-NormalHalOnce'):ps.index('function Wait-NormalRegistration')]
  ordered=['R15-StorageProof','R15-CreateAttemptLock','setprop ctl.stop vendor.audio-hal','if (!$stopped)','if ((R15-State) -cne \'unarmed\')','printf \'arm\\n\'','if ((R15-State) -cne \'armed\')','setprop ctl.start vendor.audio-hal',"$state -ceq 'consumed'",'R15_NEW_NORMAL_HAL_CONFIRMED=1']
  at=-1
  for token in ordered:at=block.index(token,at+1)
  self.assertEqual(block.count('setprop ctl.stop'),1);self.assertEqual(block.count('setprop ctl.start'),1)
 def test_default_passive(self):
  self.assertIn('if ($StartNormalHal) {Start-NormalHalOnce}',ps)
  self.assertIn("('prepare=0'+[Environment]::NewLine+$PersistProbe)",ps)
  self.assertIn('if ($StartNormalHal -and !$Root)',ps)
if __name__=='__main__':unittest.main(verbosity=2)
