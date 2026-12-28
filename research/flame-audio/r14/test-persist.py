#!/usr/bin/env python3
"""Execute production shell logic against private metadata-only fixtures.
All block checks/mount commands are stubbed in fixtures. No real device or data.
"""
import unittest, tempfile, subprocess, re
from pathlib import Path
p=Path(__file__).parent
ps=(p/'Prepare-PersistReadOnly.ps1').read_text()
probe=re.search(r"(?ms)^\$PersistProbe = @'\n(.*?)\n'@$",ps).group(1)
class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=p); self.r=Path(self.tmp.name)
        def w(f,v):
            q=self.r/f;q.parent.mkdir(parents=True,exist_ok=True);q.write_text(v)
        self.w=w
        w('dev/block/sda13','mock block metadata')
        for alias in ('dev/block/platform/soc/1d84000.ufshc/by-name/persist','dev/block/bootdevice/by-name/persist'):
            q=self.r/alias;q.parent.mkdir(parents=True,exist_ok=True);q.symlink_to(self.r/'dev/block/sda13')
        w('sys/class/block/sda13/uevent','PARTNAME=persist\n')
        w('sys/class/block/sda13/ro','1\n')
        w('sys/class/block/sda13/dev','8:13\n')
        (self.r/'mnt/vendor/persist').mkdir(parents=True)
        (self.r/'persist').symlink_to(self.r/'mnt/vendor/persist')
        self.base='1 0 0:1 / / rw - rootfs rootfs rw\n'
        self.files=['proc/self/mountinfo','proc/1/mountinfo','proc/123/mountinfo']
        for f in self.files:w(f,self.base)
        for d in ('self','1','123'):
            q=self.r/f'proc/{d}/ns/mnt';q.parent.mkdir(parents=True,exist_ok=True);q.symlink_to('mnt:[100]')
        w('proc/123/attr/current','u:r:hal_audio_default:s0\n')
        self.valid=f'22 1 8:13 / {self.r}/mnt/vendor/persist ro,nosuid,nodev,noexec,noatime shared:4 - ext4 {self.r}/dev/block/sda13 ro,noload\n'
        self.w('mount-valid',self.base+self.valid)
        self.label='u:object_r:persist_audio_file:s0'
        self.denied=False; self.hal=True
    def tearDown(self):self.tmp.cleanup()
    def existing(self,line=None,bytes_n=24,all_ns=True):
        for i,f in enumerate(self.files):
            if all_ns or i!=2:self.w(f,self.base+(line or self.valid))
        q=self.r/'mnt/vendor/persist/audio/audio.cal'
        q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(b'X'*bytes_n)
    def run_probe(self,prepare=0):
        s=probe
        # Rewrite all fixture paths in exact original shell source. Do not
        # replace /persist as substring of by-name/persist or target path.
        for old in ('/dev/block','/sys/class/block','/proc/','/mnt/vendor/persist'):
            s=s.replace(old,str(self.r)+old)
        s=s.replace('[ -L /persist ]','[ -L '+str(self.r)+'/persist ]')
        s=s.replace('readlink -f /persist','readlink -f '+str(self.r)+'/persist')
        s=s.replace('is_block() { [ -b "$1" ]; }','is_block() { [ -f "$1" ]; }')
        s=s.replace('get_label() { ls -ldZ "$1"; }',f'get_label() {{ printf "%s\\n" "{self.label}"; }}')
        # Mock only external environment-specific permissions and mount
        # implementation; production condition/order remains identical.
        prefix=f"""
prepare={prepare}
getenforce() {{ printf 'Enforcing\\n'; }}
pidof() {{ if [ "$1" = android.hardware.audio.service ] && [ {1 if self.hal else 0} = 1 ]; then printf '123\\n'; else return 1; fi; }}
mount() {{
    printf '%s\\n' "$*" >> "{self.r}/mount-called"
    if [ {1 if self.denied else 0} = 1 ]; then printf 'mount: Permission denied\\n' >&2; return 1; fi
    for f in self 1 123; do cp "{self.r}/mount-valid" "{self.r}/proc/$f/mountinfo"; done
    mkdir -p "{self.r}/mnt/vendor/persist/audio"
    printf 'XXXXXXXXXXXXXXXXXXXXXXXX' > "{self.r}/mnt/vendor/persist/audio/audio.cal"
}}
"""
        return subprocess.run(['/bin/sh','-c',prefix+s],capture_output=True,text=True,timeout=8)
    def no_mount(self): self.assertFalse((self.r/'mount-called').exists())
    def test_default_missing(self):
        q=self.run_probe();self.assertEqual(q.returncode,2,q.stdout+q.stderr);self.no_mount()
    def test_existing_valid(self):
        self.existing();q=self.run_probe();self.assertEqual(q.returncode,0,q.stdout+q.stderr);self.no_mount()
        self.assertIn('PERSIST_READONLY_SOURCE_METADATA_OK=1',q.stdout)
        self.assertNotIn('XXXXXXXXXXXXXXXXXXXXXXXX',q.stdout)
    def test_prepare_exact_once(self):
        q=self.run_probe(1);self.assertEqual(q.returncode,0,q.stdout+q.stderr)
        calls=(self.r/'mount-called').read_text().splitlines();self.assertEqual(len(calls),1)
        self.assertIn('-t ext4 -o ro,noload,nosuid,nodev,noexec,noatime ',calls[0])
    def test_mount_denied(self):
        self.denied=True;q=self.run_probe(1);self.assertEqual(q.returncode,4,q.stdout+q.stderr)
        self.assertEqual(len((self.r/'mount-called').read_text().splitlines()),1)
        self.assertIn('Permission denied',q.stderr)
    def test_wrong_partname(self):
        self.w('sys/class/block/sda13/uevent','PARTNAME=userdata\n');self.assertNotEqual(self.run_probe(1).returncode,0);self.no_mount()
    def test_not_ro(self):
        self.w('sys/class/block/sda13/ro','0\n');self.assertNotEqual(self.run_probe(1).returncode,0);self.no_mount()
    def test_alias_disagree(self):
        q=self.r/'dev/block/bootdevice/by-name/persist';q.unlink();self.w('dev/block/sda14','mock');q.symlink_to(self.r/'dev/block/sda14')
        self.assertNotEqual(self.run_probe(1).returncode,0);self.no_mount()
    def test_wrong_namespace(self):
        q=self.r/'proc/123/ns/mnt';q.unlink();q.symlink_to('mnt:[101]');self.assertNotEqual(self.run_probe(1).returncode,0);self.no_mount()
    def test_wrong_mount_flags(self):
        self.existing(self.valid.replace('noexec,',''));self.assertNotEqual(self.run_probe(1).returncode,0);self.no_mount()
    def test_wrong_super_ro(self):
        self.existing(self.valid.replace('ro,noload','rw,noload'));self.assertNotEqual(self.run_probe(1).returncode,0);self.no_mount()
    def test_wrong_mount_device(self):
        self.existing(self.valid.replace('8:13','8:14'));self.assertNotEqual(self.run_probe(1).returncode,0);self.no_mount()
    def test_partial_visibility(self):
        self.existing(all_ns=False);self.assertNotEqual(self.run_probe(1).returncode,0);self.no_mount()
    def test_existing_other_mount(self):
        self.w('proc/1/mountinfo',self.base+self.valid.replace('/mnt/vendor/persist','/mnt/vendor/other'))
        self.assertNotEqual(self.run_probe(1).returncode,0);self.no_mount()
    def test_wrong_size(self):
        self.existing(bytes_n=23);self.assertNotEqual(self.run_probe(1).returncode,0);self.no_mount()
    def test_wrong_label(self):
        self.existing();self.label='u:object_r:system_file:s0';self.assertNotEqual(self.run_probe(1).returncode,0);self.no_mount()
    def test_nonempty_target(self):
        self.w('mnt/vendor/persist/keep','x');self.assertNotEqual(self.run_probe(1).returncode,0);self.no_mount()
    def test_no_hal(self):
        self.hal=False;self.assertNotEqual(self.run_probe(1).returncode,0);self.no_mount()
    def test_wrong_symlink(self):
        q=self.r/'persist';q.unlink();q.symlink_to(self.r/'mnt/vendor');self.assertNotEqual(self.run_probe(1).returncode,0);self.no_mount()
    def test_cal_symlink(self):
        self.existing();q=self.r/'mnt/vendor/persist/audio/audio.cal';q.unlink();q.symlink_to(self.r/'outside')
        self.w('outside','X'*24);self.assertNotEqual(self.run_probe(1).returncode,0);self.no_mount()

class Contract(unittest.TestCase):
    def test_one_ordinary_mount_command(self):
        self.assertEqual(len(re.findall(r'(?m)^\s*mount -t ext4 -o ro,noload,nosuid,nodev,noexec,noatime ',probe)),1)
        self.assertNotRegex(probe,r'(?m)^\s*(?:setenforce|nsenter|unshare|blockdev|dd|e2fsck|fsck|chmod|chown|chcon|umount|remount|debugfs)\b')
        self.assertIn('[ "$prepare" = 1 ]',probe)
    def test_cal_metadata_only(self):
        self.assertNotRegex(probe,r'(?:cat|dd|sha256sum|cp|read|od|xxd|hexdump)\s+"\$cal"')
        self.assertIn('stat -c %s "$cal"',probe)
        self.assertIn('get_label "$cal"',probe)
        self.assertNotRegex(ps,r'(?i)(?:pull|push)\s+.*audio[.]cal')
if __name__=='__main__':unittest.main(verbosity=2)
