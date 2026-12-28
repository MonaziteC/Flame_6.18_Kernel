from pathlib import Path
import os,subprocess,hashlib,xml.etree.ElementTree as ET
d=Path.cwd(); base=Path(__file__).resolve().parent
g=(d/'hal/flame_native_safe_gate.h').read_text().replace('#include <tinyalsa/asoundlib.h>','')
s=(base/'test-route.py').read_text()
s=s.replace('struct audio_device{mu lock;};','struct audio_device{mu lock; struct mixer *mixer;};').replace('SPEAKER_SAFE=4194304','SPEAKER_SAFE=4194304,AUDIO_DEVICE_OUT_SPEAKER_SAFE=SPEAKER_SAFE')
s=s.replace("tests=r'''", """h += r'''
#define MIXER_CTL_TYPE_BOOL 0
struct mixer{int slot;};struct mixer_ctl{int dummy;};static struct mixer_ctl ctl;
static int kind,nvals,value,missing;static struct mixer mm;
static struct mixer_ctl *mixer_get_ctl_by_name(struct mixer*m,const char*n){return missing?0:&ctl;}
static int mixer_ctl_get_type(struct mixer_ctl*c){return kind;}
static int mixer_ctl_get_num_values(struct mixer_ctl*c){return nvals;}
static int mixer_ctl_get_value(struct mixer_ctl*c,int i){return value;}
static int compare_devices(const struct listnode*a,const struct listnode*b){return a->n==b->n&&a->device==b->device;}
'''
h += """+repr(g)+"""
tests=r'''""")
s=s.replace('struct audio_device dev={0};','struct audio_device dev={.mixer=&mm};')
s=s.replace('assert(!dev.lock.held', '''assert(flame_safe_speaker_abi(0)==-ENODEV);missing=1;assert(flame_safe_speaker_abi(&mm)==-EOPNOTSUPP);missing=0;
 kind=2;nvals=1;value=1;assert(flame_safe_speaker_abi(&mm)==-EOPNOTSUPP);kind=0;nvals=2;assert(flame_safe_speaker_abi(&mm)==-EOPNOTSUPP);
 nvals=1;value=0;assert(flame_safe_speaker_abi(&mm)==-EAGAIN);value=-EPERM;assert(flame_safe_speaker_abi(&mm)==-EPERM);
 value=1;assert(flame_native_route_output(o,&safe)==0);assert(o->standby&&o->device_list.device==SPEAKER_SAFE&&c_stop==3);
 o->standby=0;assert(flame_native_route_output(o,&safe)==0&&!o->standby&&c_select==3);
 assert(flame_native_route_output(o,&sp)==0&&o->standby&&c_stop==4&&o->device_list.device==2);
 o->standby=0;value=0;assert(flame_native_route_output(o,&safe)==-EAGAIN&&o->standby&&c_stop==5&&!o->device_list.n&&o->flame_route_error==-EAGAIN);
 assert(!dev.lock.held''')
exec(compile(s,'injected actual route fixture','exec'),{})
subprocess.run(['python3',str(base/'test-patch-map.py')],check=True)
nodes=ET.parse('profiles/mixer_paths_flame_native.xml').getroot()
p=nodes.find("path[@name='speaker-safe']"); assert [(n.attrib['name'],n.attrib['value']) for n in p]==[('AMP Enable Switch','0'),('R AMP Enable Switch','1')]
f=ET.parse('profiles/audio_platform_info_flame_native.xml').getroot(); declared={n.attrib['name']:int(n.attrib['acdb_id']) for n in f.find('acdb_ids')};assert declared=={'SND_DEVICE_OUT_SPEAKER_PROTECTED':513,'SND_DEVICE_IN_CAPTURE_VI_FEEDBACK':512,'SND_DEVICE_OUT_SPEAKER_SAFE':514}
print('PASS actual singleton C gate type/arity/errors/val and route, SAFE/normal switch tears down, wrong capability fences active route, xml distinct IDs and exact R-only output request.')
