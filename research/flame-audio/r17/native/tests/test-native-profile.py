"""Exercise exact compiled C selection on a synthetic filesystem boundary and
actual authorized board-wide files in private temporary memory/directory.
Never execute a vendor .so or touch a device, persist or per-unit calibration."""
from pathlib import Path
import sys,tempfile,subprocess,os,ctypes,argparse
here=Path(__file__).resolve().parents[1];sys.path.insert(0,str(here/'profiles'))
from stage_native_profile import SRC,CARD,FILES,do
ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('source_tree',type=Path);ap.add_argument('authorized_extracted_vendor_tree',type=Path);args=ap.parse_args();base=args.source_tree.resolve();original=args.authorized_extracted_vendor_tree.resolve()
if original in (Path('/'),Path('/vendor'),Path('/system/vendor'),Path('/mnt/vendor')) or not (original/'etc/acdbdata/OEM'/SRC).is_dir():raise SystemExit('explicit offline original vendor tree required')
def original_file(rel):
 p=original/rel
 if p.resolve()!=p or not p.is_file():raise ValueError('expected regular offline source file')
 return p.read_bytes()
with tempfile.TemporaryDirectory(prefix='flame-hal-realcode-') as raw:
 t=Path(raw); vendor=t/'vendor'; db=vendor/'etc/acdbdata';s=db/'OEM'/SRC;n=db/'OEM'/CARD;s.mkdir(parents=True)
 for f in FILES:
  p=db/f if f=='adsp_avs_config.acdb' else s/f;p.write_bytes(original_file(p.relative_to(vendor)))
 do(vendor,True)
 inc=t/'include';(inc/'cutils').mkdir(parents=True);(inc/'tinyalsa').mkdir();(inc/'log').mkdir()
 (inc/'log/log.h').write_text('#define ALOGI(...) ((void)0)\n')
 (vendor/'etc'/'audio_io_policy.conf').write_bytes(original_file(Path('etc/audio_io_policy.conf')))
 (inc/'cutils/properties.h').write_text('#define PROPERTY_VALUE_MAX 128\nint property_get(const char*,char*,const char*);\n')
 (inc/'tinyalsa/asoundlib.h').write_text('''
struct mixer{int empty;};struct mixer_ctl{int idx;int val;};enum{MIXER_CTL_TYPE_BOOL=4,MIXER_CTL_TYPE_ENUM=7};
const char*mixer_get_name(struct mixer*);struct mixer_ctl*mixer_get_ctl_by_name(struct mixer*,const char*);
int mixer_ctl_get_type(struct mixer_ctl*);unsigned mixer_ctl_get_num_values(struct mixer_ctl*);
unsigned mixer_ctl_get_num_enums(struct mixer_ctl*);const char*mixer_ctl_get_enum_string(struct mixer_ctl*,unsigned);
int mixer_ctl_get_value(struct mixer_ctl*,unsigned);
''')
 prod=(base/'hal/flame_native_profile.c').read_text()
 # Only test I/O boundaries differ; _entire_ real checks/enumeration/digest paths used.
 prod=prod.replace('"/vendor/etc/acdbdata"','"'+str(db)+'"').replace('"/sys/devices/soc0/hw_platform"','"'+str(t/'hw')+'"').replace('"/sys/devices/system/soc/soc0/hw_platform"','"'+str(t/'hw2')+'"').replace('fstatvfs(fd,&fs)','fixture_fstatvfs(fd,&fs)').replace('#define ACDBROOT','int fixture_fstatvfs(int,struct statvfs*);\n#define ACDBROOT')
 prod=prod.replace('"/vendor/etc/audio_io_policy.conf"','"'+str(vendor/'etc/audio_io_policy.conf')+'"')
 prod=prod.replace('"/vendor/etc/audio_platform_info_flame_native.xml"','"'+str(vendor/'etc/audio_platform_info_flame_native.xml')+'"').replace('"/vendor/etc/mixer_paths_flame_native.xml"','"'+str(vendor/'etc/mixer_paths_flame_native.xml')+'"')
 (t/'profile.c').write_text(prod)
 h='''
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/statvfs.h>
#include <tinyalsa/asoundlib.h>
#include "flame_native_profile.h"
struct mixer dev;static struct mixer_ctl ct;int bad=-1,mode=0;int ro=1,prop=0;
void set_args(int b,int m,int r,int p){bad=b;mode=m;ro=r;prop=p;}
int property_get(const char*k,char*p,const char*def){char key[64];snprintf(key,sizeof(key),"persist.vendor.audio.calfile%d",prop-1);strcpy(p,prop&&!strcmp(k,key)?"override":def);return strlen(p);}
int fixture_fstatvfs(int f,struct statvfs*s){int n=fstatvfs(f,s);if(!n)s->f_flag=ro?ST_RDONLY:0;return n;}
const char*mixer_get_name(struct mixer*m){(void)m;return mode==9?"sm8150-iaxxx-flame-snd-card":"Google-Pixel-4";}
static const char*const names[]={"AMP Enable Switch","R AMP Enable Switch","TERT_TDM_RX_0 Audio Mixer MultiMedia1","TERT_TDM_RX_0 Audio Mixer MultiMedia5","Top Speaker Switch","Bottom Speaker Switch","Cirrus SP FBPort","Cirrus SP","Cirrus SP Usecase","Cirrus SP Load Config","ASPTX1SRC","ASPTX2SRC","ASPTX3SRC","ASPTX4SRC","ASPTX5SRC","ASPTX6SRC","R ASPTX1SRC","R ASPTX2SRC","R ASPTX3SRC","R ASPTX4SRC","R ASPTX5SRC","R ASPTX6SRC"};
struct mixer_ctl*mixer_get_ctl_by_name(struct mixer*m,const char*n){(void)m;for(int i=0;i<22;i++)if(!strcmp(names[i],n)){ct.idx=i;return mode==1&&bad==i?NULL:&ct;}return NULL;}
int mixer_ctl_get_type(struct mixer_ctl*c){int wanted=c->idx<6?MIXER_CTL_TYPE_BOOL:MIXER_CTL_TYPE_ENUM;return mode==2&&bad==c->idx?123:wanted;}
unsigned mixer_ctl_get_num_values(struct mixer_ctl*c){return bad==c->idx&&mode==3?2:1;}
unsigned mixer_ctl_get_num_enums(struct mixer_ctl*c){(void)c;return 5;}
const char*mixer_ctl_get_enum_string(struct mixer_ctl*c,unsigned i){static const char*const texts[][5]={{"","","","","TERT_TDM_RX_0"},{"Config SP Disable","Config SP Enable"},{"Playback"},{"Idle","Load RX","Load TX"},{"Zero Fill","VMON","IMON"}};if(mode==4&&bad==c->idx)return "";return texts[c->idx>=10?4:c->idx-6][i];}
int mixer_ctl_get_value(struct mixer_ctl*c,unsigned i){(void)i;return bad==c->idx&&mode==5?0:1;}
int probe_mixer(void){return flame_native_mixer_abi(&dev);}
'''
 (t/'io.c').write_text(h)
 subprocess.run(['cc','-O2','-Wall','-Wextra','-Werror','-fPIC','-shared',f'-I{inc}',f'-I{base}/hal',str(t/'profile.c'),str(t/'io.c'),str(base/'hal/flame_native_sha256.c'),'-o',str(t/'libfixture.so')],check=True)
 f=ctypes.CDLL(str(t/'libfixture.so'));set_=f.set_args;mix=f.probe_mixer;files=f.flame_native_profile_files
 (t/'hw').write_text('OEM\n');set_(-1,0,1,0);assert files()==0;assert mix()==0;assert f.flame_native_config_files()==0
 x=vendor/'etc'/'mixer_paths_flame_native.xml';d=x.read_bytes();x.write_bytes(d+b' ');assert f.flame_native_config_files()<0;x.write_bytes(d)
 count=0
 for mode,num in [(1,range(22)),(2,range(22)),(3,range(22)),(4,range(6,22)),(5,(4,5)),(9,(-1,))]:
  for idx in num:set_(idx,mode,1,0);assert mix()<0,(mode,idx);count+=1
 print('PASS actual C mixer ABI positive +',count,'negative boundary cases (mock hardware only)')
 set_(-1,0,0,0);assert files()<0;set_(-1,0,1,0)
 for i in range(1,21):set_(-1,0,1,i);assert files()<0
 set_(-1,0,1,0)
 (t/'hw').write_text('MTP\n');assert files()<0;(t/'hw').unlink();assert files()<0;(t/'hw2').write_text('OEM\n');assert files()==0
 p=n/'Speaker_cal.acdb';saved=p.read_bytes();p.unlink();p.write_bytes(saved);assert files()<0;p.unlink();os.link(s/p.name,p)
 q=n/'unknown.qwsp.bak';q.touch();assert files()<0;q.unlink();q=db/'malformed.acdb.old';q.touch();assert files()<0;q.unlink()
 # Files in t are temporary copies; mutate a byte of a common artifact, not calibration output or source.
 q=db/'adsp_avs_config.acdb';a=q.read_bytes();q.write_bytes(bytes([a[0]^1])+a[1:]);assert files()<0;q.write_bytes(a);assert files()==0
 print('PASS actual C stock read/hash 9 original board files; readonly/override/wrong or absent hw_platform/copy/multiple root/additional native/tamper rejected')

 # Final native original IO policy SHA also denies tamper. No protected values.
 q=vendor/'etc'/'audio_io_policy.conf';a=q.read_bytes();q.write_bytes(a+b' ' );assert f.flame_native_config_files()<0;q.write_bytes(a);assert f.flame_native_config_files()==0
 print('PASS exact original IO policy SHA and all twenty persistent override positions denied')
