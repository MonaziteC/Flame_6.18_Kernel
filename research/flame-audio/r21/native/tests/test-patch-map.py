from pathlib import Path
import os, subprocess
s=Path('hal/audio_hw.c').read_text()
f=s[s.index('int update_patch(unsigned'):s.index('int adev_get_audio_port(')]
h=r'''
#include <errno.h>
#include <string.h>
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdlib.h>
#include <stdio.h>
enum {AUDIO_PATCH_HANDLE_NONE=0,AUDIO_IO_HANDLE_NONE=0,AUDIO_SOURCE_DEFAULT=0,AUDIO_DEVICE_NONE=0,
AUDIO_PATCH_PORTS_MAX=16,AUDIO_DEVICE_MAX_ADDRESS_LEN=32,
AUDIO_PORT_TYPE_NONE=0,AUDIO_PORT_TYPE_DEVICE=1,AUDIO_PORT_TYPE_MIX=2,AUDIO_PORT_TYPE_SESSION=3,
PATCH_NONE=0,PATCH_PLAYBACK=1,PATCH_CAPTURE=2,PATCH_DEVICE_LOOPBACK=3};
typedef int audio_patch_handle_t,audio_io_handle_t,audio_source_t,patch_type_t,audio_devices_t,mu;
struct audio_port_config{int role,type;struct {struct {char address[32];int type;} device;
 struct {int handle;struct {int source;}usecase;}mix;}ext;};
struct audio_patch{int id,num_sources,num_sinks;struct audio_port_config sources[16],sinks[16];};
struct audio_patch_info {struct audio_patch*patch;int patch_type;};
struct audio_stream{int id;};struct stream_out{int id;};struct stream_in{int id;};
struct audio_stream_info{struct audio_stream*stream;int patch_handle;};
struct audio_hw_device{int dummy;};
struct audio_device{struct audio_hw_device hw;mu lock;void *patch_map[512],*io_streams_map[512],*mixer;};
struct listnode{int n,type;};
#define ALOGD(...) ((void)0)
#define ALOGE(...) ((void)0)
#define ALOGV(...) ((void)0)
#define ALOGW(...) ((void)0)
#define AUDIO_EXT(...) ((void)0)
#define audio_extn_auto_hal_create_audio_patch(...) AUDIO_EXT()
#define audio_extn_hw_loopback_create_audio_patch(...) AUDIO_EXT()
#define audio_extn_auto_hal_release_audio_patch(...) AUDIO_EXT()
#define audio_extn_hw_loopback_release_audio_patch(...) AUDIO_EXT()
#define strlcpy(d,s,n) snprintf(d,n,"%s",s)
static mu flame_patch_lifetime;
#define pthread_mutex_lock(p) (assert(!*(p)),*(p)=1)
#define pthread_mutex_unlock(p) (assert(*(p)),*(p)=0)
#define flame_native_hw(d) ((d)->mixer!=NULL)
#define flame_native_name(n) 1
#define mixer_get_name(m) ""
#define list_init(l) (*(l)=(struct listnode){0})
#define clear_devices(l) list_init(l)
#define update_device_list(l,t,a,b) ((l)->n++, (l)->type=(t))
#define get_device_types(l) ((l)->type)
static void* hashmapGet(void**m,void*k){return m[(intptr_t)k];}
static void hashmapPut(void**m,void*k,void*v){m[(intptr_t)k]=v;}
static struct audio_patch_info*fetch_patch_info_l(struct audio_device*d,int h){return hashmapGet(d->patch_map,(void*)(intptr_t)h);}
static int live_allocs, fail_on=-1;
static void *counted_calloc(size_t n,size_t z) { if(fail_on==0)return NULL;if(fail_on>0)fail_on--;void*p=calloc(n,z);if(p)live_allocs++;return p;}
static void counted_free(void*p){if(p){assert(live_allocs>0);live_allocs--;}free(p);}
#define calloc counted_calloc
#define free counted_free
static void patch_map_remove_l(struct audio_device*d,int h){struct audio_patch_info*p=d->patch_map[h];assert(p);free(p->patch);free(p);d->patch_map[h]=0;}
static int lastdev;
static int route_output_stream(struct stream_out*s,struct listnode*d){assert(flame_patch_lifetime&&s);lastdev=d->type==2?2:0;return d->n&&lastdev==0?-EOPNOTSUPP:0;}
static int route_input_stream(struct stream_in*s,struct listnode*d,int i){abort();}
'''
t=r'''
int main(void) {
 struct audio_device d={.mixer=(void*)1};struct audio_stream st={77};struct audio_stream_info si={.stream=&st};
 struct audio_port_config src={.type=AUDIO_PORT_TYPE_MIX,.ext.mix.handle=77},sink={.type=AUDIO_PORT_TYPE_DEVICE,.ext.device.type=2};
 d.io_streams_map[77]=&si;
 int h=0,old; struct audio_patch_info*p;
 #define CREATE(x) adev_create_audio_patch(&d.hw,1,&src,1,&sink,&(x))
 fail_on=0;assert(CREATE(h)==-ENOMEM&&!h&&!live_allocs);fail_on=1;assert(CREATE(h)==-ENOMEM&&!h&&!live_allocs);fail_on=-1;
 sink.ext.device.type=6;assert(CREATE(h)==-EOPNOTSUPP&&h==0&&si.patch_handle==0&&!lastdev);
 sink.ext.device.type=2;assert(CREATE(h)==0&&si.patch_handle==h&&lastdev==2&&h>0);
 old=h;p=d.patch_map[h];
 sink.ext.device.type=6;assert(CREATE(h)==-EOPNOTSUPP&&h==old&&si.patch_handle==old&&!lastdev);
 assert(d.patch_map[h]==p&&p->patch->sinks[0].ext.device.type==2);
 int h2=0;assert(CREATE(h2)==-EBUSY&&h2==0);
 sink.ext.device.type=2;assert(CREATE(h)==0&&lastdev==2&&d.patch_map[h]==p);
 assert(adev_release_audio_patch(&d.hw,h)==0&&!lastdev&&!si.patch_handle&&!d.patch_map[h]);
 assert(adev_release_audio_patch(&d.hw,h)==-EINVAL&&!lastdev);
 assert(!d.lock&&!flame_patch_lifetime&&!live_allocs);
 puts("PASS actual create/update/detach bookkeeping: new reject, new create, existing reject, repeated create, retry, release, duplicate release");
}
'''
Path('host-patch-map.c').write_text(h+f+t)
subprocess.run(['cc','-std=c11','-g','-fsanitize=address,undefined','-o','host-patch-map','host-patch-map.c'],check=True)
subprocess.run(['./host-patch-map'],check=True,env={**os.environ,'ASAN_OPTIONS':'detect_leaks=0'}) # allocation balance verified explicitly
