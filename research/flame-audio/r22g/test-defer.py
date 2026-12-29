"""Exercise the actual probe decision with simulated prepare results."""
from pathlib import Path
import sys,subprocess,tempfile
s=Path(sys.argv[1]).read_text()
a=s.index('ret = flame_machine_binding_prepare_normal(card')
b=s.index('if (!ret) {',a)
helper='static bool sm8250_flame_wait_for_suppliers'
code="""
#include <stdbool.h>
#include <assert.h>
#define EPROBE_DEFER 517
#define flame_machine_binding_prepare_normal(c,d,out) (*(out)=bound,rc)
#define flame_stage_set(c,s,r) ((void)0)
#define dev_err_probe(d,r,m) (r)
"""
if helper in s:
    i=s.index(helper)
    code+=s[i:s.index('\n}',i)+2]
code+="""
static int probe(int rc,bool bound){
 int ret; bool child_bound;
"""+s[a:b]+"""
 (void)child_bound;
 return ret==0 ? 1 : 0;
}
int main(void){
 assert(probe(-517,false)==-517);
 assert(probe(0,true)==1);
 assert(probe(-517,true)==0);
 assert(probe(-19,false)==0);
 assert(probe(-22,true)==0);
}
"""
with tempfile.TemporaryDirectory() as t:
    exe=t+'/probe'
    subprocess.run(['cc','-Wall','-Werror','-std=c11','-x','c','-','-o',exe],input=code,text=True,check=True)
    sys.exit(subprocess.run([exe]).returncode)
