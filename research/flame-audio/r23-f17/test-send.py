"""Exercise actual SET retry code with mocked APR responses."""
import sys,tempfile,subprocess
from pathlib import Path
base=Path(sys.argv[1])/'sound/soc/qcom/qdsp6'
s=(base/'q6afe.c').read_text()
a=s.index('static int flame_send_set_locked(')
fn=s[a:s.index('\n}',a)+2]
h=(base/'flame-protected-afe.h').read_text()
p=h.index('struct flame_set_progress {')
src='''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
typedef unsigned u32;
#define ADSP_EBUSY 12
#define ADSP_ENOTREADY 10
struct q6afe { int apr; };
struct q6afe_port {struct q6afe *afe;};
struct q6core {int id;};
struct flame_core_global_ack {int id;};
struct apr_pkt {struct {int opcode;} hdr;};
#define lockdep_assert_held(p)
#define q6afe_port_is_quiescent(port) (!busy)
#define q6core_flame_global_ack_check(c,a,g) (lost?-ESTALE:0)
#define usleep_range(a,b) waits++
static unsigned busy,lost,waits,calls,top,common;
static int results[8];
static int afe_apr_send_tracked_locked(struct q6afe *afe, struct apr_pkt *pkt,
 struct q6afe_port *port,int opcode,void *handle,bool strict,bool *sent,u32 *nack){
 int n=results[calls++];
 if (opcode==1)top++;else common++;
 *sent=true;
 if(n>0&&strict)*nack=n;
 return n>0?-EINVAL:n;
}
'''+h[p:h.index('};',p)+2]+fn+'''
int main(void){
 struct q6afe a={0};struct q6afe_port port={&a};
 struct apr_pkt t={{1}},c={{2}};
 int errors[]={-ETIMEDOUT,-EPROTO,-EIO,-ENODEV,9,11,1,2,3};
 for(int i=0;i<9;i++){
  struct flame_set_progress p={0};calls=0;results[0]=errors[i];
  assert(flame_send_set_locked(&port,NULL,NULL,&t,true,&p,1)<0);
  assert(calls==1&&p.sent&&!p.acked&&!waits);
 }
 calls=top=common=0;
 struct flame_set_progress p={0};busy=1;
 assert(flame_send_set_locked(&port,NULL,NULL,&t,true,&p,1)==-EBUSY&&!p.sent);
 busy=0;lost=1;assert(flame_send_set_locked(&port,NULL,NULL,&t,true,&p,1)==-ESTALE&&!p.sent);
 lost=0;results[0]=0;results[1]=10;results[2]=12;results[3]=0;
 assert(!flame_send_set_locked(&port,NULL,NULL,&t,true,&p,1));
 assert(!flame_send_set_locked(&port,NULL,NULL,&c,true,&p,2));
 assert(top==1&&common==3&&p.acked==2&&!p.nack&&waits==2);
 calls=waits=0;results[0]=results[1]=results[2]=12;
 p=(struct flame_set_progress){0};
 assert(flame_send_set_locked(&port,NULL,NULL,&t,true,&p,1)<0);
 assert(calls==3&&waits==2&&p.nack==12&&!p.acked);
 calls=0;assert(flame_send_set_locked(&port,NULL,NULL,&t,false,&p,1)<0&&calls==1);
 puts("PASS local denial, 9 non-retry errors, partial pair, strict transient retries and upper bound");
}
'''
with tempfile.TemporaryDirectory() as d:
 exe=Path(d)/'test'
 subprocess.run(['cc','-x','c','-','-o',exe],input=src,text=True,check=True)
 subprocess.run([exe],check=True)
