from pathlib import Path
import subprocess,tempfile,difflib
import sys
new=Path(sys.argv[1]).resolve()
s=(new/'hal/msm8974/platform.c').read_text(); c=s[s.index('static unsigned flame_native_observe_ready_state('):s.index('void platform_deinit(void *platform)')]
assert 'if (state==FL_NATIVE_WAIT && !atomic_exchange(&pd->native_cal_wake_pending,true))\n        sem_post(&pd->native_cal_wake);' in c and 'return state==FL_NATIVE_READY;' in c
hw=(new/'hal/audio_hw.c').read_text(); assert 'ret=out->standby?-EAGAIN:-EIO;\n        goto exit;' in hw; assert 'if (!native_readiness_refused || stop_ret)' in hw
assert hw.index('reason=pcm-profile') < hw.index('config->format=fmt;\n            return -EINVAL;')
C=r'''
#include <stdbool.h>
#include <stdatomic.h>
#include <stdio.h>
#include <errno.h>
#include <assert.h>
#include <string.h>
enum flame_native_cal_state{FL_NATIVE_COLD,FL_NATIVE_WAIT,FL_NATIVE_CLAIMING,FL_NATIVE_READY,FL_NATIVE_FAILED,FL_NATIVE_STOPPED};
struct platform_data{bool native_physical_card;atomic_uint native_cal_state,native_last_write_gate_state;atomic_bool native_cal_wake_pending;int native_cal_wake;};
static int logs,wakes;
#define ALOGE(...) do{++logs;}while(0)
static int sem_post(int*p){assert(p);++wakes;return 0;}
'''+c+r'''
int main(void){struct platform_data p={0};p.native_physical_card=true;atomic_init(&p.native_last_write_gate_state,(unsigned)-1);atomic_init(&p.native_cal_state,FL_NATIVE_COLD);atomic_init(&p.native_cal_wake_pending,false);
for(unsigned state=FL_NATIVE_COLD;state<=FL_NATIVE_STOPPED;state++){
 atomic_store(&p.native_cal_state,state);atomic_store(&p.native_cal_wake_pending,false);
 int oldlogs=logs,oldwakes=wakes;
 for(int i=0;i<100;i++)assert(platform_flame_normal_ready_for_write(&p,13,i%2)==(state==FL_NATIVE_READY));
 assert(logs-oldlogs==(state==FL_NATIVE_READY?0:1));assert(wakes-oldwakes==(state==FL_NATIVE_WAIT?1:0));
 assert(platform_flame_normal_ready(&p)==(state==FL_NATIVE_READY));
}
assert(!platform_flame_normal_ready_for_write(NULL,13,true));assert(!platform_flame_normal_ready(NULL));
p.native_physical_card=false;assert(!platform_flame_normal_ready_for_write(&p,13,true));assert(!platform_flame_normal_ready(&p));
puts("600 actual readiness gate calls PASS; original READY result + WAIT wake preserved, exactly one refusal log per observed phase, no READY/error spam.");return 0;}
'''
with tempfile.TemporaryDirectory() as d:
 src=Path(d)/'observe.c';src.write_text(C);exe=src.with_suffix('');subprocess.run(['cc','-std=gnu11','-O2',str(src),'-o',str(exe)],check=True);subprocess.run([str(exe)],check=True)
