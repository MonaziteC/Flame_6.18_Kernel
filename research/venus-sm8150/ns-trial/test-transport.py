"""Compile production C excerpts against deterministic register and ring fixtures."""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

src = Path(sys.argv[1])
def read(name):
    return (src / name).read_text()
def block(s, a, b):
    start = s.index(a)
    return s[start:s.index(b, start)]
def fn(s, a):
    return block(s, a, '\n}') + '\n}\n'
def struct(s, a):
    return block(s, 'struct ' + a + ' {', '\n};') + '\n};\n'

v = read('hfi_venus.c')
m = read('hfi_msgs.c')
defs = read('hfi_helper.h') + read('hfi_cmds.h') + read('hfi_msgs.h')
names = ('HFI_PROPERTY_PARAM_CODEC_SUPPORTED HFI_PROPERTY_PARAM_PROPERTIES_SUPPORTED '
         'HFI_PROPERTY_PARAM_MAX_SESSIONS_SUPPORTED HFI_CMD_SYS_INIT HFI_MSG_SYS_INIT '
         'HFI_VIDEO_ARCH_OX HFI_CMD_SYS_GET_PROPERTY HFI_PROPERTY_SYS_IMAGE_VERSION '
         'HFI_ERR_NONE HFI_ERR_SYS_INVALID_PARAMETER HFI_ERR_SYS_INSUFFICIENT_RESOURCES '
         'HFI_VIDEO_CODEC_H264').split()
code = r"""
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
typedef uint32_t u32;
typedef uint64_t u64, dma_addr_t;
#define BIT(x) (1u<<(x))
#define IS_ALIGNED(n,a) (!((n)%(a)))
#define SZ_4K 4096u
#define SZ_1M 1048576u
#define ALIGN(x,n) (((x)+(n)-1)&~((n)-1))
#define __iomem
#define READ_ONCE(v) (*(volatile u32 *)&(v))
#define WRITE_ONCE(v,x) ((v)=(x))
#define wmb() ((void)0)
#define rmb() ((void)0)
#define strscpy(d,s,n) snprintf(d,n,"%s",s)
#define venus_dump_packet(h,p) ((void)0)
#define IS_SM8150(c) ((c)->flame)
#define test_bit(n,p) ((*(p) >> (n)) & 1u)
#define IS_IRIS2(c) 0
#define IS_IRIS2_1(c) 0
#define IS_V1(c) 0
#define IS_AR50_LITE(c) 0
static unsigned elapsed;
#define usleep_range(a,b) (elapsed+=(a))
#define dev_info(...) ((void)0)
#define dev_err(...) ((void)0)
#define dev_err_probe(d,e,...) (e)
#define complete(p) (++*(p))
#define kBps_to_icc(x) (x)
#define kbps_to_icc(x) ((x)/8)
struct device {int dummy;};
struct venus_inst {int dummy;};
struct resources {int min_fw;};
struct venus_core {
    struct device *dev;
    struct resources *res;
    void *cpu_cs_base, *wrapper_base;
    u32 done, error, dec_codecs, enc_codecs, flame, sys_error;
};
static int hfi_parser(struct venus_core *c,struct venus_inst *i,u32 *p,int n) {
    c->dec_codecs=~0u; c->enc_codecs=~0u; return 0;
}
"""
for k in names:
    code += re.search(r'^#define\s+'+k+r'\s+[^\n]+', defs, re.M)[0]+'\n'
code += read('hfi_venus_io.h')
code += block(v, '#define HFI_HOST_TO_CTRL_CMD_Q','enum venus_state')
for name in ['hfi_pkt_hdr','hfi_sys_init_pkt','hfi_sys_get_property_pkt','hfi_msg_sys_init_done_pkt']:
    code += struct(defs,name)
code += r"""
struct venus_hfi_device {struct venus_core *core; struct mem_desc dsp_queue;};
static u32 cs[256],wr[256],polls,seq[2256],snap,pulse;
static u32 readl(void *p) {
    if(p==&cs[0x4c/4]) {assert(polls<2256); if(pulse){polls++;return elapsed>=100 && elapsed<500;} return seq[polls++];}
    return *(u32*)p;
}
#define writel(x,p) (*(u32 *)(p)=(x))
#define sm8150_boot_timeout_snapshot(h) (snap++)
static struct hfi_queue_header *pending;
static void mb(void) {
    if(pending && pending->rx_req) {pending->write_idx=7;pending=NULL;}
}
"""
for key in ['static void venus_set_qhdr_defaults(', 'static void sm8150_init_table(',
            'static int venus_boot_core(', 'static int venus_write_queue(',
            'static int venus_read_queue(']:
    code += fn(v,key)
for key in ['void pkt_sys_init(', 'void pkt_sys_image_version(']:
    code += fn(read('hfi_cmds.c'),key)
code += fn(read('core.c'),'static u32 venus_cfg_vote(')
code += fn(m,'static int sm8150_dec_mask(')+fn(m,'static void hfi_sys_init_done(')
code += r"""
int main(void) {
    struct resources res={0};
    struct venus_core c={.res=&res,.cpu_cs_base=cs,.wrapper_base=wr,.flame=1};
    struct venus_hfi_device h={.core=&c,.dsp_queue={.kva=&c,.size=SHARED_QSIZE}};
    assert(venus_cfg_vote(&c)==1000); c.flame=0; assert(venus_cfg_vote(&c)==125); c.flame=1;
    c.sys_error=1; assert(venus_boot_core(&h)==-EIO && polls==0); c.sys_error=0;
    wr[4]=0xff;
    assert(venus_boot_core(&h)==-ETIMEDOUT && polls==2256 && snap==1);
    assert(cs[0x48/4]==3 && wr[4]==0xeb);
    polls=0; seq[0]=0x100; seq[1]=0x40000000; seq[2]=1;
    assert(!venus_boot_core(&h) && polls==3);
    polls=0; seq[0]=5; assert(venus_boot_core(&h)==-EIO && polls==1);
    polls=0; memset(seq,0,sizeof(seq)); seq[2255]=1;
    assert(!venus_boot_core(&h) && polls==2256);
    struct mem_desc mem={.kva=calloc(1,SHARED_QSIZE),.da=0xdfc00000,.size=SHARED_QSIZE};
    assert(mem.kva); sm8150_init_table(&mem);
    struct sm8150_queue_table *t=mem.kva;
    struct hfi_queue_header *q=(void *)(t+1);
    assert(t->header.size==456 && t->header.qhdr0_offset==288 && t->header.qhdr_size==56);
    for(int i=0;i<3;i++) {
        assert(q[i].start_addr==mem.da+456+819200*i && q[i].q_size==204800);
        assert(q[i].rx_req==(i!=2) && q[i].type==0x01010000u+i);
    }
    struct iface_queue ring={q,{.kva=mem.kva+456,.size=819200}};
    struct hfi_sys_init_pkt init;
    struct hfi_sys_get_property_pkt image;
    u32 flag, out[3072], *data=ring.qmem.kva;
    pkt_sys_init(&init,HFI_VIDEO_ARCH_OX); pkt_sys_image_version(&image);
    assert(!venus_write_queue(&h,&ring,&init,&flag) && flag);
    assert(!venus_write_queue(&h,&ring,&image,&flag));
    assert(!memcmp(data,(u32[]){12,0x10001,1,16,0x10006,1,6},28));
    assert(q->write_idx==7);
    ring.qhdr=++q; ring.qmem.kva=mem.kva+456+819200; data=ring.qmem.kva;
    u32 msg[]={28,0x20001,0,1,0x1009,2,0};
    memcpy(data,msg,28); q->rx_req=0; pending=q;
    assert(!venus_read_queue(&h,&ring,out,&flag) && !pending && q->read_idx==7);
    assert(!memcmp(out,msg,28));
    hfi_sys_init_done(&c,NULL,out);
    assert(c.done==1 && !c.error && c.dec_codecs==2 && !c.enc_codecs);
    out[5]=0; hfi_sys_init_done(&c,NULL,out); assert(!c.error && !c.dec_codecs);
    out[0]=24; hfi_sys_init_done(&c,NULL,out); assert(c.error==2);
    out[0]=28;out[2]=9; hfi_sys_init_done(&c,NULL,out); assert(c.error==9);
    u32 mask=0;
    assert(!sm8150_dec_mask((u32[]){0x1008,1,0x1009,0x1010,8,0x1009,2,0},8,3,&mask) && mask==2);
    assert(sm8150_dec_mask((u32[]){0xdead,0x1009,2,0},4,2,&mask)==-ENODATA);
    assert(sm8150_dec_mask((u32[]){0x1008,~0U},2,1,&mask)==-EINVAL);
    for(u32 split=1;split<7;split++) {
        q->read_idx=q->q_size-split; q->write_idx=7-split;
        memcpy(data+q->read_idx,msg,split*4);memcpy(data,msg+split,(7-split)*4);
        assert(!venus_read_queue(&h,&ring,out,&flag) && !memcmp(out,msg,28));
    }
    q->read_idx=0;q->write_idx=6;data[0]=28;
    assert(venus_read_queue(&h,&ring,out,&flag)==-EBADMSG && !q->read_idx);
    data[0]=9;assert(venus_read_queue(&h,&ring,out,&flag)==-EBADMSG);
    q->write_idx=q->q_size;assert(venus_read_queue(&h,&ring,out,&flag)==-EINVAL);
    free(mem.kva);
    puts("PASS: ICC, CTRL_INIT, timeouts, HFI command bytes, response race, 6 wraps, mask and error paths");
}
"""
if len(sys.argv) == 3:
    old = Path(sys.argv[2])
    prior = (old/'hfi_venus.c').read_text()
    prior_msgs = (old/'hfi_msgs.c').read_text()
    code, main = code.split("int main(void)", 1)
    for name in ['static int venus_boot_core(', 'static int venus_read_queue(']:
        code += fn(prior,name).replace('venus_boot_core(', 'old_boot(').replace('venus_read_queue(', 'old_read(')
    code += fn(prior_msgs,'static void hfi_sys_init_done(').replace('hfi_sys_init_done(', 'old_done(')
    code += "int main(void)" + main
    code = code.replace('int main(void) {','int main(void) {\n    compare();')
    code = code.replace('#define wmb() ((void)0)', '#define wmb() mb()')
    code = code.replace('int main(void)', r"""
static void compare(void) {
    struct resources res={0};
    struct venus_core c={.res=&res,.cpu_cs_base=cs,.wrapper_base=wr,.flame=1};
    struct venus_hfi_device h={.core=&c,.dsp_queue={.kva=&c,.size=SHARED_QSIZE}};
    seq[0]=0x100;seq[1]=0x40000000;seq[2]=1;
    assert(old_boot(&h)==-ETIMEDOUT && polls==1);
    polls=0;assert(!venus_boot_core(&h) && polls==3);
    memset(seq,0,sizeof(seq)); polls=snap=0;
    assert(old_boot(&h)==-ETIMEDOUT && polls==2000);
    polls=snap=0;
    elapsed=0;pulse=1;
    assert(old_boot(&h)==-ETIMEDOUT && polls==2000);
    elapsed=polls=snap=0;
    assert(!venus_boot_core(&h) && polls==3);
    pulse=elapsed=polls=0;
    u32 data[16]={28,0x20001,0,1,0x1009,0,0},out[16],flag;
    struct hfi_queue_header q={.type=1,.q_size=16};
    struct iface_queue r={&q,{.kva=data,.size=64}};
    pending=&q;
    assert(old_read(&h,&r,out,&flag)==-ENODATA && !pending && q.write_idx==7);
    q.write_idx=q.rx_req=0;pending=&q;
    assert(!venus_read_queue(&h,&r,out,&flag) && !pending);
    old_done(&c,NULL,data);assert(c.dec_codecs&2);
    hfi_sys_init_done(&c,NULL,data);assert(!c.dec_codecs);
    q.write_idx=6;q.read_idx=0;
    assert(!old_read(&h,&r,out,&flag));
    q.read_idx=0;
    assert(venus_read_queue(&h,&r,out,&flag)==-EBADMSG);
    puts("A/B: both time out on zeros. Caught synthetic short ready pulse. Fixed early exit, missed wake, short publish and static codec override.");
}
int main(void)""")
with tempfile.TemporaryDirectory() as tmp:
    exe=Path(tmp)/'sim'
    subprocess.run(['cc','-std=gnu11','-O1','-fno-strict-aliasing','-fsanitize=address,undefined',
                    '-fno-sanitize-recover=all','-no-pie','-x','c','-','-o',exe],input=code,text=True,check=True)
    subprocess.run([exe],check=True)
