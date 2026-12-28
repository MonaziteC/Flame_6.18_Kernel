# SPDX-License-Identifier: GPL-2.0-only
"""Compile the unmodified register operations with mock readl/writel."""
from pathlib import Path
import subprocess,os,tempfile,sys,shlex
d=Path(sys.argv[1])/'drivers/media/platform/qcom/iris'
c=(d/'iris_sm8150_regs.c').read_text()
h=(d/'iris_vpu_common.h').read_text()
src=r'''
#include <stdint.h>
#include <stdbool.h>
#include <errno.h>
#include <assert.h>
#include <stdio.h>
typedef uint32_t u32;
typedef uint64_t dma_addr_t;
#define SZ_4K 4096U
#define SZ_1M 1048576U
#define IFACEQ_QUEUE_SIZE 1048576U
#define IFACEQ_NUMQ 3U
#define SFR_SIZE 4096U
#define IS_ALIGNED(a,n) (!((a)&((n)-1)))
#define ALIGN(a,n) (((a)+(n)-1)&~((n)-1))
#define BIT(i) (1U<<(i))
#define __iomem
#define lower_32_bits(x) ((u32)(x))
#define dma_wmb() ((void)0)
struct iris_hfi_queue_table_header {char raw[288];};
struct iris_core;
struct ops { int (*sys_pc_prep)(struct iris_core *); };
struct iris_core {void *reg_base;u32 intr_status;dma_addr_t iface_q_table_daddr,sfr_daddr;struct ops *hfi_ops;};
static u32 mem[0x200000/4],offsets[64],writes;
static void writel(u32 v,void *a){
 u32 o=(char*)a-(char*)mem;
 assert(!(o%4)&&o<sizeof(mem)&&writes<64);
 offsets[writes++]=o;mem[o/4]=v;
}
static u32 readl(void *a){return *(u32*)a;}
#define readl_poll_timeout(a,v,cond,d,t) ({v=readl(a);(cond)?0:-ETIMEDOUT;})
static int prep(struct iris_core*c){mem[0xd204c/4]|=256;return 0;}
'''
src+=h[h.index('struct iris_register_ops {'):h.index('extern const struct iris_register_ops')]
src+=c[c.index('#define V1_CPU_ACK'):]
src+=r'''
int main(void){
 struct ops ops={prep};
 struct iris_core c={.reg_base=mem,.hfi_ops=&ops};
 const struct iris_register_ops *v=&iris_sm8150_regs;
 mem[0xe0010/4]=~0U;v->interrupt_init(&c);assert(mem[0xe0010/4]==~0x14U);
 v->raise_interrupt(&c);assert(mem[0xdf018/4]==0x8000);
 for(int i=0;i<32;i++){
  writes=0;mem[0xe000c/4]=i;c.intr_status=0;v->clear_interrupt(&c);
  assert(writes==2 && offsets[0]==0xd201c && offsets[1]==0xe0014);
  assert(mem[0xd201c/4]==1 && mem[0xe0014/4]==i);
  assert(c.intr_status==((i&20)?i:0));
 }
 writes=0;
 c.sfr_daddr=0x31000000;
 uint64_t bad[]={0,0x257ff000,0x25800001,0x31000000,0xdffff000,0x125800000ULL};
 for(int i=0;i<6;i++){c.iface_q_table_daddr=bad[i];assert(v->boot_firmware(&c)==-ERANGE && writes==0);}
 c.iface_q_table_daddr=0x30000000;
 assert(v->boot_firmware(&c)==-ETIMEDOUT);
 mem[0xd204c/4]=4;assert(v->boot_firmware(&c)==-EIO);
 mem[0xd204c/4]=1;assert(!v->boot_firmware(&c));
 assert(mem[0xd2034/4]==0x30000000 && mem[0xd2064/4]==0x30000000);
 assert(mem[0xd203c/4]==0x400000 && mem[0xd2068/4]==0x400000);
 assert(offsets[writes-1]==0xd2048);
 assert(v->prepare_pc(&c)==-EAGAIN);
 mem[0xd204c/4]=BIT(30);mem[0xe2014/4]=1;assert(v->prepare_pc(&c)==0);
 puts("PASS IRQ mask/kick/32 ACK states, 6 rejected ranges, boot timeout/error/success, PC");
}
'''
with tempfile.TemporaryDirectory() as td:
 p=Path(td)/'regs.c';p.write_text(src)
 subprocess.run(shlex.split(os.getenv('CC','cc -fsanitize=address,undefined -no-pie'))+['-Wall','-Werror',str(p),'-o',td+'/test'],check=True)
 subprocess.run(shlex.split(os.getenv('RUNNER',''))+[td+'/test'],check=True)
