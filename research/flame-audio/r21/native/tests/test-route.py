import pathlib, subprocess
src=pathlib.Path('hal/audio_hw.c').read_text()
route=src.split('static int flame_native_route_output(',1)[1].split('int route_output_stream',1)[0]
h=r'''
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#include <stdio.h>
typedef struct {int held;} mu;
struct listnode{int n,device;}; struct audio_device{mu lock;};
struct stream_out {struct{int common;} stream;struct audio_device *dev; mu lock; struct listnode device_list; int standby,usecase,flame_route_error,handle; bool flame_first_write,flame_first_submit,flame_start_seen;};
enum{AUDIO_DEVICE_OUT_SPEAKER=2, SPEAKER_SAFE=4194304};
static int f_assign,f_select,c_select,c_stop;
#define ALOGI(...) ((void)0)
#define list_empty(x) (!(x)->n)
#define is_single_device_type_equal(x,d) ((x)->n==1 && (x)->device==(d))
#define clear_devices(x) (void)(*(x)=(struct listnode){0,0})
static void lk(mu*m){assert(!m->held);m->held=1;}
static void ul(mu*m){assert(m->held);m->held=0;}
#define pthread_mutex_lock(m) lk(m)
#define pthread_mutex_unlock(m) ul(m)
static void lock_output_stream(struct stream_out*o){lk(&o->lock);}
static int assign_devices(struct listnode*a,const struct listnode*b){*a=*b;return f_assign;}
static int select_devices(struct audio_device*d,int uc){assert(d->lock.held);c_select++;return f_select;}
static int out_standby_locked_by_stream(int* stream){struct stream_out*o=(void*)stream;
 assert(o->lock.held&&!o->dev->lock.held);if(!o->standby)c_stop++;o->standby=1;return 0;}
'''
tests=r'''
int main(void) {
 struct audio_device dev={0}; struct stream_out out={.dev=&dev,.standby=1},*o=&out;
 struct listnode sp={1,2}, safe={1,SPEAKER_SAFE}, mix={2,2},none={0};
 assert(flame_native_route_output(o,&sp)==0&&!o->flame_route_error&&!c_select);
 o->standby=0; assert(flame_native_route_output(o,&safe)==-EOPNOTSUPP);
 assert(o->flame_route_error==-EOPNOTSUPP&&o->standby&&!o->device_list.n&&c_stop==1&&!c_select);
 assert(flame_native_route_output(o,&mix)==-EOPNOTSUPP&&c_stop==1);
 assert(flame_native_route_output(o,&none)==0&&o->flame_route_error==-ENODEV);
 assert(flame_native_route_output(o,&sp)==0&&!o->flame_route_error);
 o->standby=0; f_select=-EBADMSG; assert(flame_native_route_output(o,&sp)==-EBADMSG);
 assert(o->standby && c_select==1&&c_stop==2&&o->flame_route_error==-EBADMSG);
 f_select=0;f_assign=-ENOMEM;assert(flame_native_route_output(o,&sp)==-ENOMEM&&o->flame_route_error==-ENOMEM);
 f_assign=0;assert(flame_native_route_output(o,&sp)==0&&!o->flame_route_error);
 o->standby=0;assert(flame_native_route_output(o,&sp)==0 && !o->standby && c_select==2);
 assert(!dev.lock.held&&!o->lock.held);puts("PASS native route, SAFE/combined/detach fail-closed, unqualified write fence, recovery, real selection error, alloc failure, locks");
}
'''
c=pathlib.Path('host-route-test.c');c.write_text(h+'\nstatic int flame_native_route_output('+route+tests)
subprocess.run(['cc','-Wall','-std=c11','-fsanitize=undefined','-o','host-route-test',str(c)],check=True)
subprocess.run(['./host-route-test'],check=True)
assert src.index('return err;',src.index('if (native_output && bytes && out->flame_route_error)'))<src.index('ret = start_output_stream(out);',src.index('static ssize_t out_write(struct'))
assert 'first-pcm-submit' in src
