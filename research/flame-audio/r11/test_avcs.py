"""Execute real q6core request, completion and DMA lifetime logic on a mock transport."""
from pathlib import Path as P
import tempfile,subprocess
d=P('common/sound/soc/qcom/qdsp6')
c=(d/'q6core.c').read_text()
def take(s,a,b):
 i=s.index(a)
 return s[i:s.index(b,i)]
pre=r'''
#include <stdio.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <errno.h>
#include <assert.h>
#include <limits.h>
#include <stdlib.h>
typedef uint32_t u32;
typedef uint16_t u16;
typedef int64_t s64;
typedef uint64_t dma_addr_t;
#define __packed __attribute__((packed))
#define BIT(n) (1U<<(n))
#define APR_SEQ_CMD_HDR_FIELD 0x250
#define APR_BASIC_RSP_RESULT 0x110e8
#define FLAME_AVCS_REGISTER_TOPOLOGIES 0x12923
#define PAGE_SIZE 4096
#define spin_lock_irqsave(l,f) ((f)=0)
#define spin_unlock_irqrestore(l,f) ((void)f)
#define mutex_lock(l)
#define mutex_unlock(l)
#define lockdep_assert_held(l)
#define dev_err(...)
#define dev_info(...)
#define dma_wmb()
#define of_node_put(x)
#define upper_32_bits(x) ((x)>>32)
#define lower_32_bits(x) ((u32)x)
#define IS_ALIGNED(x,v) (!((x)%v))
#define of_device_is_compatible(x,y) 1
#define of_machine_is_compatible(x) 1
#define q6core_flame_is_service(x,y) 1
#define device_iommu_mapped(x) 1
#define of_parse_phandle_with_args(n,k,f,i,a) (*(a)=(struct of_phandle_args){2,{0x1801,0}},0)
#define dma_alloc_coherent(dev,size,a,flags) (*(a)=0x10000,calloc(1,size))
#define dma_free_coherent(dev,size,b,a) (freed++,free(b))
#define atomic64_inc_return(s) (++seqnum)
#define reinit_completion(x) (*(x)=0)
#define complete(x) (*(x)=1)
#define wait_for_completion_timeout(x,t) (*(x))
struct device {struct device *parent;};
struct of_phandle_args {int args_count;u32 args[2];};
struct firmware {void *data;size_t size;};
struct flame_global_blob {void *data;size_t size;};
struct apr_device {struct device dev;};
struct apr_pkt;
struct apr_hdr {u16 hdr_field,pkt_size;u32 ports[2],token,opcode;} __packed;
struct aprv2_ibasic_rsp_result_t {u32 opcode,status;};
struct apr_resp_pkt {struct apr_hdr hdr;void *payload;size_t payload_size;};
static int seqnum,freed,which,ncalls;
static int apr_send_pkt(struct apr_device*,struct apr_pkt*);
static int flame_global_topology_verify(void*p,size_t n,struct flame_global_blob*b){
 *b=(struct flame_global_blob){p,n};return 0;}
'''
pre+=take(c,'enum flame_core_topology_state {','struct q6core {')
pre+='''struct q6core {struct apr_device *adev;int topology_done,topology_state;
'''+take(c,'u32 topology_token,','bool topology_pending, topology_live;')+'bool topology_pending, topology_live;};\n'
pre+=take((d/'flame-global-topology.h').read_text(),'struct flame_avcs_topology_header {','/* Build')
pre+=take(c,'#define FL_MAP ','#endif /* CONFIG_SND_SOC_QDSP6_FLAME_RESEARCH */')
pre+=take(c,'struct fl_avcs_map {','static int q6core_flame_register_verified_blob')
post=r'''
static struct q6core core;
static int apr_send_pkt(struct apr_device *a,struct apr_pkt *pkt){
 struct apr_hdr *h=(void*)pkt;
 u32 v[2]={h->opcode,0};
 struct apr_resp_pkt r={.hdr={.opcode=APR_BASIC_RSP_RESULT,.token=h->token},.payload=v,.payload_size=8};
 assert(h->hdr_field==0x250 && h->token==core.topology_token);
 ncalls++;
 if(ncalls==1){
  struct fl_avcs_map *m=(void*)h;
  assert(h->opcode==FL_MAP && h->pkt_size==40 && m->pool==3 && m->count==1 && !m->flags && m->lo==65536 && m->hi==1 && m->size==4096);
  if(which==1)return -EBUSY;
  if(which==2)v[1]=2;
  else {
   q6core_flame_topology_reply(&core,&r);
   assert(!core.topology_done);
   r.hdr.opcode=FL_MAP_REPLY;r.payload_size=4;v[0]=55;
   if(which==3)r.hdr.token--;
   if(which==4)v[0]=0;
  }
 }else if(ncalls==2){
  struct flame_avcs_topology_header *m=(void*)h;
  assert(h->opcode==0x12923 && h->pkt_size==36 && m->mem_map_handle==55 && m->payload_size==1304 && m->payload_addr_msw==1 && m->payload_addr_lsw==65536);
  if(which==5)v[1]=1;
  if(which==6)r.payload_size=4;
  if(which==7)r.hdr.token--;
 }else{
  assert(ncalls==3 && h->opcode==FL_UNMAP && h->pkt_size==24);
  if(which==8)v[1]=2;
  if(which==9)r.hdr.token--;
 }
 q6core_flame_topology_reply(&core,&r);
 return h->pkt_size;
}
int main(void){
 struct device bus={},parent={&bus},dev={&parent};
 struct apr_device a={{&bus}};
 char blob[1304]={0};
 struct firmware f={blob,1304};
 int step,ret;
 int expect[]={0,-EBUSY,-EREMOTEIO,-ETIMEDOUT,-EPROTO,-EREMOTEIO,-EPROTO,-ETIMEDOUT,-EREMOTEIO,-ETIMEDOUT};
 for(which=0;which<10;which++){
  ncalls=freed=0;core=(struct q6core){.adev=&a,.topology_live=true};
  ret=q6core_flame_register_mapped(&core,&dev,&f,&step);
  assert(ret==expect[which]);
  assert(freed==(which==0||which==1||which==2||which==5));
  assert((core.topology_state==FLAME_CORE_TOPOLOGY_REGISTERED)==(which==0));
  assert(ncalls==(which==0||which==5||which>=8?3:which<=4?1:2));
  printf("case %d step %d ret %d freed %d OK\n",which,step,ret,freed);
 }
}
'''
with tempfile.TemporaryDirectory() as t:
 f=P(t)/'core.c';f.write_text(pre+post)
 subprocess.run(['cc','-std=gnu11','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all',str(f),'-o',t+'/test'],check=True)
 subprocess.run([t+'/test'],check=True)
