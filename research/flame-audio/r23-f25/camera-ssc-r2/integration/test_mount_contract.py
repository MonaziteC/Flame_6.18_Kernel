#!/usr/bin/env python3
"""Offline replay of the real F15 verifier's mount logic using historical F6 source and host fixtures.
F15 changed only the clock floor in this verifier ELF; below replays that one condition at source level.
Not hardware evidence. No mounts, access to devices, HAL calls, or calibration data.
"""
from pathlib import Path as P
import tempfile, shutil, subprocess as sp, hashlib, json, sys
r=P(sys.argv[1]).resolve(); data=(r/'r23-f6/tests/full-cold-observer.c').read_text(); manifest=json.loads((r/'r23-f6/source-manifest.json').read_text())
def one(s,a,b):
 if s.count(a)!=1:raise ValueError('unexpected host fixture: '+a[:80])
 return s.replace(a,b,1)
def run(cmd,**kw):return sp.run(cmd,check=True,**kw)
with tempfile.TemporaryDirectory() as d:
 d=P(d); (d/'empty').mkdir()
 shutil.copy(r/'r23-f4/source/flame_audio_persist_check.c',d)
 for patch in [r/'r23-f5/source/f5-boot-review.patch',r/'r23-f6/source/observer-only.patch']:
  run(['git','apply','--no-index','--exclude=android.hardware.audio.service.rc','--exclude=init.flame-audio-persist.rc',str(patch)],cwd=d)
 for n,_,h in manifest['boot_files_before_after']:
  if hashlib.sha256((d/n).read_bytes()).hexdigest()!=h:raise ValueError('F6 source mismatch '+n)
 p=d/'flame_audio_persist_check.c'
 p.write_text(one(p.read_text(),'ts.tv_sec>=120','ts.tv_sec>=0'))
 # Instrument host only; retain PRE -> MOUNT/BIND -> VERIFIED transitions.
 data=one(data,'static int fake_lstat(', 'static int fixture;\nstatic int fake_lstat(')
 data=one(data,'if(!mounted){errno=ENOENT;return -1;}setstat(s,S_IFDIR|0755,makedev(8,2),12);','if(!mounted){if(fixture==2||fixture==5){setstat(s,S_IFDIR|(fixture==5?0777:0755),2,12);return 0;}errno=ENOENT;return -1;}setstat(s,S_IFDIR|0755,makedev(8,2),12);')
 data=one(data,'if(bound)strcat(inventory_data,','if(fixture==3)strcat(inventory_data,"13 1 8:2 / /mnt/vendor/flame-persist-ro ro,nosuid,nodev,noexec,noatime - ext4 /dev/block/sda2 ro,norecovery\\n");\n  if(fixture==4)strcat(inventory_data,"13 1 8:2 / /mnt/vendor/ssc-private ro,nosuid,nodev,noexec,noatime - ext4 /dev/block/sda2 ro,norecovery\\n");\n  if(bound)strcat(inventory_data,')
 data=one(data,'int main(void) {', '''static void scenario(int f,int mode,bool mnt,bool bnd,bool expect_ok,const char *want){
 fixture=f;mode_=mode;ms=187000;stopms=startms=-1;stop_count=start_count=ready_count=trace_count=0;
 mounted=mnt;bound=bnd;abort_=finish_=proc_card=source_broken=false;phase[0]=0;
 int ret=callback("pre");
 assert((ret==0)==expect_ok && !strcmp(phase,want));
 printf("PASS canonical contract fixture=%d expected=%s terminal=%s\\n",f,expect_ok?"accepted":"refused",*phase?phase:"no action");
 }
 int main(void) {
 scenario(1,DIRECT_OK,true,false,true,"bind");
 scenario(1,DIRECT_OK,true,true,true,"verify");
 scenario(2,DIRECT_OK,false,false,true,"mount");
 scenario(0,DIRECT_OK,false,false,true,"mount");
 scenario(3,DIRECT_OK,true,false,false,"");
 scenario(4,DIRECT_OK,true,false,false,"");
 scenario(5,DIRECT_OK,false,false,false,"");
 scenario(1,MOUNT_INVALID,true,false,false,"");
 fixture=0;
 ''')
 p=d/'test.c';p.write_text(data)
 run(['cc','-std=gnu11','-O2','-I',str(d),str(p),'-o',str(d/'check')])
 run([str(d/'check')],cwd=d)
