# SPDX-License-Identifier: GPL-2.0-only
"""Run the patched ACK parser and request builder with synthetic HFI packets."""
from pathlib import Path
import sys,subprocess,tempfile,os,shlex
d=Path(sys.argv[1])/'drivers/media/platform/qcom/iris'
h=(d/'iris_hfi_gen1_defines.h').read_text()
b=(d/'iris_buffer.h').read_text()
def block(s,k):
 i=s.index(k+' {');return s[i:s.index('};',i)+2]+'\n'
src=r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <stdint.h>
#include <stdbool.h>
typedef uint32_t u32;
typedef uint64_t u64;
#define BIT(i) (1U<<(i))
#define SZ_128M (128u<<20)
#define SZ_512M (512u<<20)
#define SZ_4K 4096U
#define IFACEQ_CORE_PKT_SIZE 4096U
#define is_power_of_2(x) (!((x)&((x)-1U)))
#define ALIGN(x,a) (((x)+(a)-1)&~((a)-1))
#define max(a,b) ((a)>(b)?(a):(b))
'''
src+='\n'.join(x for x in h.splitlines() if x.startswith(('#define HFI_BUFFER_','#define HFI_PROPERTY_CONFIG_BUFFER_REQUIREMENTS')))+'\n'
for n in ('hfi_pkt_hdr','hfi_session_hdr_pkt','hfi_buffer_requirements'):src+=block(h,'struct '+n)
src+=block(b,'enum iris_buffer_type')
src+=r'''
#include "iris_gen1_requirements.h"
struct frame {struct iris_req_packet p;struct hfi_buffer_requirements r[6];};
static struct iris_req_snapshot result;
static int run(struct frame *p,size_t len,bool split){
 struct iris_req_snapshot old=result;
 int rc=iris_req_decode(p,len,42,split,&result);
 if(rc)assert(!memcmp(&old,&result,sizeof(old)));
 return rc;
}
int main(void){
 struct frame f={.p=iris_req_build(42)};
 const u32 expected[]={20,0x211009,42,1,0x202001};
 assert(sizeof(f.p)==20 && sizeof(f.r[0])==32);
 assert(!memcmp(&f.p,expected,20));
 f.p.shdr.hdr.pkt_type=0x221009;
 f.p.shdr.hdr.size=sizeof(f);
 const u32 ids[]={1,2,3,5,6,7};
 for(unsigned i=0;i<6;i++)f.r[i]=(struct hfi_buffer_requirements){
  .type=ids[i],.size=(i+1)*4096,.count_min=9,.hold_count=2,.count_actual=4,.alignment=4096};
 assert(!run(&f,sizeof(f),true));
 assert(result.size[BUF_OUTPUT]==12288 && result.size[BUF_DPB]==8192 && result.minimum[BUF_BIN]==2);
 assert(!run(&f,sizeof(f),false));
 assert(result.size[BUF_OUTPUT]==8192);
 for(size_t i=0;i<sizeof(f);i++)assert(run(&f,i,true)<0);
#define BAD(field,val) do{struct frame x=f;x.field=val;assert(run(&x,sizeof(x),true)<0);}while(0)
 BAD(p.shdr.session_id,41);BAD(p.shdr.hdr.pkt_type,1);BAD(p.property,0);BAD(p.count,2);
 BAD(r[1].type,1);BAD(r[3].type,99);BAD(r[2].size,0);BAD(r[3].alignment,1280);
 BAD(r[5].hold_count,33);BAD(r[2].count_actual,1);BAD(r[0].size,0xffffffff);
 BAD(r[3].size,SZ_128M);
 puts("PASS request, split/linear, 212 short frames, 12 invalid cases, failure atomicity");
}
'''
with tempfile.TemporaryDirectory() as td:
 p=Path(td)/'test.c';p.write_text(src)
 subprocess.run(shlex.split(os.getenv('CC','cc -fsanitize=address,undefined -no-pie'))+['-Wall','-Werror','-I'+str(d),str(p),'-o',td+'/test'],check=True)
 subprocess.run(shlex.split(os.getenv('RUNNER',''))+[td+'/test'],check=True)
