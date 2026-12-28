from pathlib import Path
import subprocess, tempfile, sys
# Compile the production callback extracted from the exact R11-derived source.
# All packets below are ordinary stack-resident mock responses; no device is opened.
if len(sys.argv)!=2: raise SystemExit("usage: test_peer_ack.py <integrated ACK q6core.c>")
src=Path(sys.argv[1]).read_text()
s=src.index('#define FL_MAP ')
e=src.index('#endif /* CONFIG_SND_SOC_QDSP6_FLAME_RESEARCH */', s)
pre=r"""
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <assert.h>
#include <errno.h>
#include <stdio.h>
typedef uint32_t u32;
#define BIT(n) (1U<<(n))
#define APR_DOMAIN_ADSP 4
#define APR_DOMAIN_APPS 5
#define APR_SVC_ADSP_CORE 3
#define APR_BASIC_RSP_RESULT 0x110e8
#define APR_RSP_ACCEPTED 0x100be
#define FLAME_AVCS_REGISTER_TOPOLOGIES 0x12923
#define spin_lock_irqsave(l,f) ((f)=0)
#define spin_unlock_irqrestore(l,f) ((void)f)
#define complete(x) (++*(x))
struct apr_hdr {uint16_t hdr_field,pkt_size; uint8_t src_svc,src_domain; uint16_t src_port; uint8_t dest_svc,dest_domain; uint16_t dest_port; uint32_t token,opcode;} __attribute__((packed));
struct apr_resp_pkt {struct apr_hdr hdr; void *payload; int payload_size;};
struct aprv2_ibasic_rsp_result_t {u32 opcode,status;};
struct q6core {bool topology_live,topology_pending; unsigned topology_done; u32 topology_token,topology_cmd,topology_handle,topology_status; int topology_error;};
"""
post=r"""
#define TOKEN 0x80000002U
static unsigned cases;
static struct q6core mk(u32 cmd) {
 return (struct q6core){.topology_live=true,.topology_pending=true,.topology_token=TOKEN,.topology_cmd=cmd};
}
static struct apr_resp_pkt packet(u32 op, u32 token, void *value, int len) {
 return (struct apr_resp_pkt){.hdr={.src_svc=APR_SVC_ADSP_CORE,.src_domain=APR_DOMAIN_ADSP,.dest_svc=APR_SVC_ADSP_CORE,.dest_domain=APR_DOMAIN_APPS,.token=token,.opcode=op},.payload=value,.payload_size=len};
}
static void blocked(struct q6core *c, struct apr_resp_pkt *p, bool handled) {
 assert(q6core_flame_topology_reply(c,p)==handled);
 assert(c->topology_done==0 && c->topology_handle==0 && c->topology_error==0 && c->topology_status==0);
 ++cases;
}
static void success(struct q6core *c, struct apr_resp_pkt *p, u32 handle, u32 status, int err) {
 assert(q6core_flame_topology_reply(c,p));
 assert(c->topology_done==1 && !c->topology_pending);
 assert(c->topology_handle==handle && c->topology_status==status && c->topology_error==err);
 ++cases;
}
int main(void) {
 struct q6core c=mk(FL_MAP);
 u32 v[2]={FL_MAP,0}, handle=55, zero=0;
 struct apr_resp_pkt p=packet(APR_BASIC_RSP_RESULT,TOKEN,v,8);
 blocked(&c,&p,true); // ordinary MAP success ACK isn't map handle
 p=packet(APR_RSP_ACCEPTED,TOKEN,v,8); blocked(&c,&p,true);
 p=packet(FL_MAP_REPLY,TOKEN-1,&handle,4); blocked(&c,&p,true);
 p=packet(FL_MAP_REPLY,0,&handle,4); blocked(&c,&p,true);
 p=packet(FL_MAP_REPLY,TOKEN,&handle,4);
 p.hdr.src_svc++; blocked(&c,&p,true); p.hdr.src_svc--;
 p.hdr.src_domain++; blocked(&c,&p,true); p.hdr.src_domain--;
 p.hdr.dest_svc++; blocked(&c,&p,true); p.hdr.dest_svc--;
 p.hdr.dest_domain++; blocked(&c,&p,true); p.hdr.dest_domain--;
 p.hdr.src_port=1; blocked(&c,&p,true);p.hdr.src_port=0;
 p.hdr.dest_port=1; blocked(&c,&p,true);p.hdr.dest_port=0;
 success(&c,&p,55,0,0);
 // First terminal wins. Duplicate success cannot overwrite handle or complete twice.
 u32 other=99; p.payload=&other;
 assert(q6core_flame_topology_reply(&c,&p));
 assert(c.topology_done==1 && c.topology_handle==55);++cases;
 v[1]=2; p=packet(APR_BASIC_RSP_RESULT,TOKEN,v,8);
 assert(q6core_flame_topology_reply(&c,&p) && c.topology_done==1 && c.topology_status==0);++cases;
 c=mk(FL_MAP);success(&c,&p,0,2,0); // definite MAP error
 c=mk(FL_MAP);p=packet(FL_MAP_REPLY,TOKEN,&zero,4);success(&c,&p,0,0,-EPROTO);
 c=mk(FL_MAP);p=packet(FL_MAP_REPLY,TOKEN,NULL,4);success(&c,&p,0,0,-EPROTO);
 c=mk(FL_MAP);p=packet(FL_MAP_REPLY,TOKEN,&handle,3);success(&c,&p,0,0,-EPROTO);
 c=mk(FL_MAP);p=packet(FL_MAP_REPLY,TOKEN,v,8);success(&c,&p,0,0,-EPROTO);
 c=mk(FL_MAP);p=packet(APR_BASIC_RSP_RESULT,TOKEN,v,7);success(&c,&p,0,0,-EPROTO);
 c=mk(FL_UNMAP);p=packet(FL_MAP_REPLY,TOKEN,&handle,4);blocked(&c,&p,true);
 p=packet(APR_BASIC_RSP_RESULT,TOKEN,v,8);blocked(&c,&p,true); // wrong command
 v[0]=FL_UNMAP;v[1]=0;success(&c,&p,0,0,0);
 c=mk(FL_UNMAP);v[1]=5;success(&c,&p,0,5,0);
 c=mk(FL_UNMAP);c.topology_live=false;blocked(&c,&p,true);
 c=mk(FL_UNMAP);c.topology_pending=false;blocked(&c,&p,true);
 c=mk(FL_UNMAP);v[0]=FL_MAP; p=packet(APR_BASIC_RSP_RESULT,0,v,8);blocked(&c,&p,true);
 v[0]=FL_UNMAP;blocked(&c,&p,true);
 v[0]=FLAME_AVCS_REGISTER_TOPOLOGIES;blocked(&c,&p,true);
 v[0]=0xa000;blocked(&c,&p,false); // ordinary legacy reply left to ordinary callback
 p.hdr.token=TOKEN-1;blocked(&c,&p,true); // private unrelated command won't leak to legacy
 p=packet(0xabcd,TOKEN,&zero,4);blocked(&c,&p,true);
 p=packet(0xabcd,0,&zero,4);blocked(&c,&p,false);
 printf("PASS %u actual callback cases\n",cases);
 return 0;
}
"""
with tempfile.TemporaryDirectory(prefix='flame-peer-ack-') as t:
    f=Path(t)/'test.c'
    f.write_text(pre+src[s:e]+post)
    subprocess.run(['cc','-std=gnu11','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all',str(f),'-o',str(Path(t)/'test')],check=True)
    subprocess.run([str(Path(t)/'test')],check=True)

