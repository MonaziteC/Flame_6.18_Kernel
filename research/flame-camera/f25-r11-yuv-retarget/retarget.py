#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Retarget exact reviewed R10 Camera2 app to a final received R11 kernel release.
No build, SDK download, install, flash, root or device operations.
"""
from pathlib import Path
import argparse,hashlib,re,shutil
HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'f25-r10-yuv-codec-probe3'
OLD_MANIFEST_SHA='82e35d3485049c69782a09be72473ade6d4361da19159133ff3247242ae4da4f'
EXPECTED={
 'AndroidManifest.xml':'ea9544a2a822ba0900aeea21421b02ce586084c4b9f85c547697120817732174',
 'README.md':'098f91815719c783fc25b17072f5e0931e588fab18ee79e0c87cf18ab8320a18',
 'build-offline.sh':'cda29d0080e384b023f37159e972118a0410b41ec3c77063702f9f2826a9cecf',
 'src/org/flame/yuvprobe/MainActivity.java':'657a211f4c062e2e721ef93b5807026b7bb417ea76a31ceb7cba2c64fbc4d4e5',
 'src/org/flame/yuvprobe/YuvProof.java':'774026138be16be59913a6ce84f87fd77f6d4797b05214dbf6d525cc51262a84',
 'test/org/flame/yuvprobe/TestYuvProof.java':'0adce7eb2835e26cd33c0e93eb671e3332779b16a15cfa66a1d0c0ad49bfcad1',
}
p=argparse.ArgumentParser();p.add_argument('--kernel-release-file',required=True,type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args()
raw=a.kernel_release_file.read_bytes()
if not re.fullmatch(rb'6\.18\.[0-9]+[A-Za-z0-9._+-]*-f25-r11(?:-[A-Za-z0-9._+-]+)?\n?',raw) or len(raw.rstrip(b'\n'))>64:
 raise SystemExit('Refuse: exact final R11 kernel release file required; never infer/accept R10 or wildcard')
release=raw.decode('ascii').rstrip('\n')
if a.out.exists(): raise SystemExit('Refuse existing output directory')
if hashlib.sha256((OLD/'SOURCE-SHA256SUMS').read_bytes()).hexdigest()!=OLD_MANIFEST_SHA: raise SystemExit('Frozen R10 manifest mismatch')
for name,sha in EXPECTED.items():
 if hashlib.sha256((OLD/name).read_bytes()).hexdigest()!=sha: raise SystemExit('Frozen R10 source mismatch: '+name)
a.out.mkdir(parents=True)
for name in EXPECTED:
 o=a.out/name;o.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(OLD/name,o)
def once(s,before,after):
 if s.count(before)!=1: raise ValueError('Unexpected source match: '+before)
 return s.replace(before,after)
q=a.out/'AndroidManifest.xml';s=q.read_text();s=once(s,'android:versionCode="1" android:versionName="0.1-review"','android:versionCode="2" android:versionName="0.2-r11-review"');q.write_text(s)
q=a.out/'src/org/flame/yuvprobe/MainActivity.java';s=q.read_text()
s=once(s,'private static final String R10="6.18.39-4k-g3dd93d5f1d92-dirty-f25-r10-ssc-venus";','private static final String EXPECTED_KERNEL="'+release+'";')
s=once(s,'!R10.equals(Os.uname().release)','!EXPECTED_KERNEL.equals(Os.uname().release)')
s=once(s,' (exact R10 expected)',' (exact R11 expected)');q.write_text(s)
q=a.out/'README.md';s=q.read_text();s=once(s,'Flame R10 processed','Flame R11 processed');s=once(s,'only on explicitly authorized R10 boot','only on explicitly authorized R11 boot');s=once(s,'actual R10\n   kernel','actual R11\n   kernel');s=once(s,'review the exact R10 constant','review the exact EXPECTED_KERNEL constant');s+='\n\nR11 exact kernel pin: '+release+'\nGenerated with the reviewed source-only retarget procedure. No device operation.\n';q.write_text(s)
# Verify unchanged code/tests/build bytes intentionally not rewritten.
for name in ('build-offline.sh','src/org/flame/yuvprobe/YuvProof.java','test/org/flame/yuvprobe/TestYuvProof.java'):
 assert hashlib.sha256((a.out/name).read_bytes()).hexdigest()==EXPECTED[name]
manifest=''.join(hashlib.sha256((a.out/name).read_bytes()).hexdigest()+'  '+name+'\n' for name in EXPECTED)
(a.out/'SOURCE-SHA256SUMS').write_text(manifest)
print('exact kernel',release)
print('source manifest SHA256',hashlib.sha256(manifest.encode()).hexdigest())
