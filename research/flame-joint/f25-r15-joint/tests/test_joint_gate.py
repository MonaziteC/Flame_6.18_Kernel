"""Extract the actual new lease functions into an offline mocked fixture."""
from pathlib import Path
import tempfile,subprocess,sys
src=Path(sys.argv[1]).read_text()
def fn(name):
 token='int '+name+'(' if 'end' not in name and 'exit' not in name else 'void '+name+'('
 i=src.index(token);j=src.index('{',i);depth=1;k=j+1
 while depth:
  if src[k]=='{':depth+=1
  elif src[k]=='}':depth-=1
  k+=1
 return src[i:k]+'\n'
names=['flame_abc_lease_enter','flame_abc_venus_claim_once','flame_abc_venus_operation_begin','flame_abc_venus_operation_end','flame_abc_lease_exit']
header=r'''
#include <stdbool.h>
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#define SYSTEM_RUNNING 1
#define CONFIG_OF_OVERLAY 0
#define CONFIG_MODULE_FORCE_UNLOAD 0
#define IS_ENABLED(x) (x)
#define WRITE_ONCE(v,x) ((v)=(x))
static bool is_variant=true,notifier_ok=true,quarantined,venus_claimed,stopping;
static int system_state=SYSTEM_RUNNING;
static int guard,system_transition_mutex;
static bool variant(void){return is_variant;}
static bool mutex_trylock(int *x){if(*x)return false;*x=1;return true;}
static void mutex_unlock(int*x){assert(*x==1);*x=0;}
static void fresh(void){assert(!guard&&!system_transition_mutex);is_variant=notifier_ok=true;quarantined=venus_claimed=stopping=false;system_state=SYSTEM_RUNNING;}
'''
tests=r'''
int main(void){
 fresh();assert(flame_abc_venus_operation_begin()==-EBUSY);
 assert(flame_abc_lease_enter()==0);assert(flame_abc_venus_claim_once()==-EBUSY);assert(guard&&system_transition_mutex);
 flame_abc_lease_exit(false);assert(!guard&&!system_transition_mutex);
 assert(flame_abc_venus_claim_once()==0);assert(venus_claimed);
 assert(flame_abc_venus_claim_once()==-EALREADY);
 assert(flame_abc_lease_enter()==-EBUSY);
 int tok=flame_abc_venus_operation_begin();assert(tok==1&&guard&&system_transition_mutex);
 assert(flame_abc_venus_operation_begin()==-EBUSY);assert(flame_abc_lease_enter()==-EBUSY);
 flame_abc_venus_operation_end(tok);assert(!guard&&!system_transition_mutex);
 tok=flame_abc_venus_operation_begin();assert(tok==1);
 flame_abc_venus_operation_end(tok);
 fresh();assert(flame_abc_lease_enter()==0);flame_abc_lease_exit(true);
 assert(quarantined&&flame_abc_venus_claim_once()==-EBUSY&&flame_abc_lease_enter()==-EBUSY);
 fresh();system_transition_mutex=1;
 assert(flame_abc_venus_claim_once()==-EBUSY);assert(!venus_claimed);assert(flame_abc_lease_enter()==-EBUSY);system_transition_mutex=0;
 assert(flame_abc_venus_claim_once()==0);system_transition_mutex=1;
 assert(flame_abc_venus_operation_begin()==-EBUSY);assert(venus_claimed);system_transition_mutex=0;
 assert(flame_abc_lease_enter()==-EBUSY);
 fresh();stopping=true;assert(flame_abc_lease_enter()==-EBUSY);assert(flame_abc_venus_claim_once()==-EBUSY);
 fresh();system_state=0;assert(flame_abc_lease_enter()==-EOPNOTSUPP);assert(flame_abc_venus_claim_once()==-EOPNOTSUPP);
 fresh();notifier_ok=false;assert(flame_abc_venus_claim_once()==-EOPNOTSUPP);
 fresh();is_variant=false;assert(flame_abc_lease_enter()==-EOPNOTSUPP);assert(flame_abc_venus_claim_once()==0);
 assert(!venus_claimed);assert(flame_abc_venus_operation_begin()==0);flame_abc_venus_operation_end(0);
 assert(!guard&&!system_transition_mutex);
 puts("PASS actual extracted joint admission and probe PM lock functions; mocked contention, quarantine, clean restore, permanent claim, nonvariant, suspend and shutdown. Not runtime concurrency proof.");
}
'''
with tempfile.TemporaryDirectory() as d:
 p=Path(d)/'joint.c';p.write_text(header+''.join(map(fn,names))+tests)
 subprocess.run(['cc','-Wall','-Wextra','-Werror','-std=c11',str(p),'-o',str(p.with_suffix(''))],check=True)
 subprocess.run([str(p.with_suffix(''))],check=True)
