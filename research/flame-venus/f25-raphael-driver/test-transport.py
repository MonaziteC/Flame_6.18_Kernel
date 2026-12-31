#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host tests extracting the exact candidate C functions, mocking MMIO only.
A PASS does not establish hardware decode or secure firmware behavior.
Derived from Flame research/venus-sm8150/ns-trial/test-transport.py (GPL-2.0).
"""
import os, re, subprocess, sys
from pathlib import Path

root=Path(sys.argv[1])
dst=Path(sys.argv[2] if len(sys.argv)>2 else ".")
dst.mkdir(parents=True,exist_ok=True)
v=(root/'hfi_venus.c').read_text()
m=(root/'hfi_msgs.c').read_text()
defs='\n'.join((root/n).read_text() for n in ('hfi_helper.h','hfi_cmds.h','hfi_msgs.h'))
def cut(s,a,b):
    start=s.index(a)
    return s[start:s.index(b,start)]
def func(s,name):
    return cut(s,name,'\n}')+'\n}\n'
def struct(s,name):
    return cut(s,'struct '+name+' {','\n};')+'\n};\n'
code=r'''
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64, dma_addr_t;
#define BIT(x) (1u<<(x))
#define IS_ALIGNED(n,a) (!((n)%(a)))
#define SZ_4K 4096u
#define SZ_1M 1048576u
#define ALIGN(x,n) (((x)+(n)-1)&~((n)-1))
#define __iomem
#define READ_ONCE(v) (v)
#define WRITE_ONCE(v,x) ((v)=(x))
#define BUILD_BUG_ON(v) _Static_assert(!(v),"size")
#define wmb() ((void)0)
#define rmb() ((void)0)
#define strscpy(d,s,n) snprintf(d,n,"%s",s)
#define venus_dump_packet(h,p) ((void)0)
#define IS_IRIS1(c) ((c)->flame)
#define IS_IRIS2(c) 0
#define IS_IRIS2_1(c) 0
#define IS_V1(c) 0
#define IS_AR50_LITE(c) 0
#define test_bit(n,p) (!!(*(p)&BIT(n)))
static unsigned elapsed;
#define usleep_range(a,b) (elapsed+=(a))
#define dev_info(...) ((void)0)
#define dev_err(...) ((void)0)
#define dev_err_probe(d,e,...) (e)
struct device {int dummy;};
struct venus_core {
 struct device *dev;
 void *cpu_cs_base,*wrapper_base;
 unsigned long sys_error;
 u32 flame,flame_qtbl_bytes;
};
'''
for k in ('HFI_PROPERTY_PARAM_CODEC_SUPPORTED HFI_PROPERTY_PARAM_PROPERTIES_SUPPORTED HFI_PROPERTY_PARAM_MAX_SESSIONS_SUPPORTED HFI_ERR_NONE HFI_ERR_SESSION_INVALID_PARAMETER HFI_VIDEO_CODEC_H264 HFI_BUFFER_TYPE_MAX').split():
    code+=re.search(r'^#define\s+'+k+r'\s+[^\n]+',defs,re.M)[0]+'\n'
# Only macros/structs used by production excerpt.
code+=(root/'hfi_venus_io.h').read_text()
code+=cut(v,'#define HFI_HOST_TO_CTRL_CMD_Q','enum venus_state')
for name in ['hfi_pkt_hdr','hfi_session_hdr_pkt','hfi_msg_session_property_info_pkt','hfi_buffer_requirements']:
    code+=struct(defs,name)
code+=r'''
struct venus_hfi_device {struct venus_core *core; struct mem_desc ifaceq_table;};
static u32 cs[256], wr[256], polls, seq[2256];
static u32 readl(void *p) {
 if(p==&cs[0x4c/4]) {assert(polls<2256); return seq[polls++];}
 return *(u32*)p;
}
#define writel(x,p) (*(u32*)(p)=(x))
static struct hfi_queue_header *pending;
static void mb(void) {
 if(pending && pending->rx_req) {pending->write_idx=7;pending=NULL;}
}
'''
for name in ('static unsigned int venus_qtbl_header_bytes(', 'static unsigned int venus_qtbl_size(', 'static struct hfi_queue_header *venus_qhdr_at(', 'static void venus_qtbl_header_init(', 'static void venus_set_qhdr_defaults(', 'static int venus_boot_core(', 'static int venus_write_queue(', 'static int venus_read_queue('):
    code+=func(v,name)
for name in ('static int flame_sm8150_dec_mask(', 'static unsigned int flame_sm8150_bufreq('):
    code+=func(m,name)
code+=r'''
int main(void) {
 struct venus_core c={.cpu_cs_base=cs,.wrapper_base=wr,.flame=1};
 struct venus_hfi_device h={.core=&c};
 for (unsigned profile=192;profile<=456;profile+=264) {
  c.flame_qtbl_bytes=profile;
  h.ifaceq_table.kva=calloc(1,SHARED_QSIZE);
  h.ifaceq_table.da=0x26000000;
  h.ifaceq_table.size=SHARED_QSIZE;
  assert(h.ifaceq_table.kva);
  venus_qtbl_header_init(&h);
  struct hfi_queue_table_header *t=h.ifaceq_table.kva;
  assert(t->size==profile && t->qhdr0_offset==profile-168);
  assert(t->qhdr_size==56 && t->num_q==3);
  if(profile==456) {
   struct coral_queue_table_header *ct=h.ifaceq_table.kva;
   assert(ct->device_addr==0 && !strcmp(ct->name,"msm_v4l2_vidc"));
  }
  for(unsigned i=0;i<3;i++) {
   struct hfi_queue_header *q=venus_qhdr_at(&h,i);
   assert((char*)q-(char*)h.ifaceq_table.kva==profile-168+i*56);
   venus_set_qhdr_defaults(q);
   q->start_addr=h.ifaceq_table.da+profile+i*IFACEQ_QUEUE_SIZE;
   assert(q->q_size==204800);
  }
  struct hfi_queue_header *q=venus_qhdr_at(&h,1);
  q->type|=HFI_CTRL_TO_HOST_MSG_Q;
  struct iface_queue ring={q,{.kva=h.ifaceq_table.kva+profile+IFACEQ_QUEUE_SIZE,.size=IFACEQ_QUEUE_SIZE}};
  u32 msg[]={28,0x20001,0,1,HFI_PROPERTY_PARAM_CODEC_SUPPORTED,2,0};
  u32 flag,out[3072],*data=ring.qmem.kva;
  memcpy(data,msg,28);
  q->rx_req=0;pending=q;
  assert(!venus_read_queue(&h,&ring,out,&flag)&&!pending&&q->read_idx==7);
  assert(!memcmp(out,msg,28));
  for(u32 split=1;split<7;split++) {
   q->read_idx=q->q_size-split; q->write_idx=7-split;
   memcpy(data+q->read_idx,msg,split*4); memcpy(data,msg+split,(7-split)*4);
   assert(!venus_read_queue(&h,&ring,out,&flag)&&!memcmp(out,msg,28));
  }
  q->read_idx=0;q->write_idx=6;data[0]=28;
  assert(venus_read_queue(&h,&ring,out,&flag)==-EBADMSG);
  data[0]=9;assert(venus_read_queue(&h,&ring,out,&flag)==-EBADMSG);
  q->write_idx=q->q_size;assert(venus_read_queue(&h,&ring,out,&flag)==-EINVAL);
  q->write_idx=q->read_idx=0;q->q_size=0;
  assert(venus_read_queue(&h,&ring,out,&flag)==-EINVAL);
  assert(venus_write_queue(&h,&ring,msg,&flag)==-EINVAL);
  q->q_size=IFACEQ_QUEUE_SIZE/4;q->rx_req=1;
  assert(!venus_write_queue(&h,&ring,msg,&flag)&&flag);
  assert(q->write_idx==7&&!memcmp(data,msg,28));
  free(h.ifaceq_table.kva);
  printf("PASS profile=%u queue layout, wrap, wake, short packet, bounds\n",profile);
 }
 memset(wr,0,sizeof(wr));wr[4]=0xff;
 memset(seq,0,sizeof(seq));polls=0;
 assert(venus_boot_core(&h)==-ETIMEDOUT&&polls==2256);
 assert(cs[0x48/4]==1&&wr[4]==0xeb);
 polls=0;seq[0]=0x100;seq[1]=0x40000000;seq[2]=1;
 assert(!venus_boot_core(&h)&&polls==3);
 polls=0;seq[0]=5;assert(venus_boot_core(&h)==-EIO&&polls==1);
 polls=0;memset(seq,0,sizeof(seq));seq[2255]=1;
 assert(!venus_boot_core(&h)&&polls==2256);
 polls=0;wr[0xc/4]=0x10;assert(venus_boot_core(&h)==-EIO&&polls==0);
 wr[0xc/4]=0;c.sys_error=1;assert(venus_boot_core(&h)==-EIO);
 puts("PASS CTRL_INIT timeout, strict ready/error bits, watchdog, late ready");
 u32 mask=0;
 assert(!flame_sm8150_dec_mask((u32[]){HFI_PROPERTY_PARAM_CODEC_SUPPORTED,2,0},3,1,&mask)&&mask==2);
 assert(flame_sm8150_dec_mask((u32[]){0xdead,2,0},3,1,&mask)==-ENODATA);
 assert(flame_sm8150_dec_mask((u32[]){HFI_PROPERTY_PARAM_CODEC_SUPPORTED,2},2,1,&mask)==-EINVAL);
 unsigned char storage[sizeof(struct hfi_msg_session_property_info_pkt)+12*sizeof(struct hfi_buffer_requirements)] __attribute__((aligned(8)))={0};
 struct hfi_msg_session_property_info_pkt *p=(void*)storage;
 p->num_properties=1;p->shdr.hdr.size=sizeof(storage);
 struct hfi_buffer_requirements *req=(void*)p->data,outreq[HFI_BUFFER_TYPE_MAX]={0};
 for(unsigned i=0;i<12;i++){req[i].type=i+1; req[i].hold_count=100+i;req[i].count_min=200+i;}
 assert(flame_sm8150_bufreq(p,outreq)==HFI_ERR_NONE);
 assert(outreq[8].type==10&&outreq[8].hold_count==109&&outreq[8].count_min==209);
 req[11].type=10;assert(flame_sm8150_bufreq(p,outreq)==HFI_ERR_SESSION_INVALID_PARAMETER);
 req[11].type=12;p->shdr.hdr.size--;assert(flame_sm8150_bufreq(p,outreq)==HFI_ERR_SESSION_INVALID_PARAMETER);
 puts("PASS codec-mask and 12-entry Coral HFI4 property, RECON omitted, no count swap");
 return 0;
}
'''
cp=dst/'transport_fixture.c';exe=dst/'transport_fixture'
cp.write_text(code)
subprocess.run(['cc','-std=gnu11','-O1','-fno-strict-aliasing','-fsanitize=address,undefined','-fno-sanitize-recover=all','-no-pie',str(cp),'-o',str(exe)],check=True)
subprocess.run([str(exe.resolve())],env={**os.environ,'ASAN_OPTIONS':'detect_leaks=0'},check=True)
