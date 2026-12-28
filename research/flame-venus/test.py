"""Compile actual patched parser and boot polling routine against mock MMIO."""
from pathlib import Path
import os, shlex, subprocess, sys, tempfile
src = Path(sys.argv[1])
def extract(file, start, end):
    text = (src / file).read_text()
    i = text.index(start)
    return text[i:text.index(end, i) + len(end)]
c = r"""
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint32_t u32;
typedef uint8_t u8;
#define HFI_ERR_NONE 0
#define HFI_ERR_SESSION_INVALID_PARAMETER 1
#define SZ_256M (1U<<28)
#define max3(a,b,c) ((a)>(b)?((a)>(c)?(a):(c)):((b)>(c)?(b):(c)))
#define swap(a,b) do { u32 tmp_=(a);(a)=(b);(b)=tmp_; } while (0)
#define is_power_of_2(x) (!((x)&((x)-1)))
#define __iomem
#define BIT(x) (1U << (x))
#define GENMASK(a,b) ((BIT((a)+1)-1)&~(BIT(b)-1))
#define IS_SM8150(x) 1
#define IS_IRIS2(x) 0
#define IS_IRIS2_1(x) 0
#define IS_AR50_LITE(x) 0
#define IS_V1(x) 0
#define dev_err(d,...) ((void)(d))
#define dev_err_probe(d,e,...) ((void)(d),(e))
#define usleep_range(a,b) ((void)0)
struct device;
struct core { struct device *dev; void *cpu_cs_base,*wrapper_base; };
struct venus_hfi_device {struct core *core;};
static u32 mmio[4096], status, polls, ready_at;
static u32 readl(void *addr) {
    if(addr==(char*)mmio+CPU_CS_SCIACMDARG0)
        return ++polls>=ready_at ? status : BIT(30);
    return *(u32*)addr;
}
static void writel(u32 v,void *addr) { *(u32*)addr=v; }
"""
defs = [line for name in ['hfi_venus_io.h','hfi_helper.h'] for line in
        (src/name).read_text().splitlines() if line.startswith('#define ') and
        len(line.split())==3
        and line.split()[1].startswith(('CPU_CS_', 'VIDC_CTRL_', 'WRAPPER_INTR_', 'HFI_BUFFER_TYPE_MAX'))]
c = c.replace('static u32 mmio','\n'.join(defs)+'\nstatic u32 mmio')
for name in ['hfi_pkt_hdr','hfi_session_hdr_pkt','hfi_buffer_requirements','hfi_msg_session_property_info_pkt']:
    c += extract('hfi_msgs.h' if name.startswith('hfi_msg') else 'hfi_helper.h','struct '+name+' {','\n};')+'\n'
c += extract('hfi_msgs.c','static unsigned int sm8150_bufreq(', '\n}')
c += extract('hfi_venus.c','static int venus_boot_core(', '\n}')
c += r"""
#define IS_ENABLED(x) 1
#define EPROBE_DEFER 517
#define VENUS_PAS_ID 9
typedef unsigned long phys_addr_t;
struct device { void *of_node; };
struct venus_resources {
    const char *fwname;
    u32 cp_start,cp_size,cp_nonpixel_start,cp_nonpixel_size;
};
struct venus_core {
    struct device *dev;
    const struct venus_resources *res;
    int use_tz;
    struct {size_t mem_size;phys_addr_t mem_phys;} fw;
};
static int fail, calls;
static int qcom_scm_is_available(void) { return fail!=1; }
#define of_property_read_string_index(a,b,c,d) (-1)
static int venus_load_fw(struct venus_core *x,const char *p,phys_addr_t *a,size_t *b) {
    assert(!strcmp(p,"venus.mdt"));calls++;*a=0x99000000;*b=5U<<20;
    return fail==2 ? -ENOENT:0;
}
static int qcom_scm_pas_auth_and_reset(int id) {
    assert(calls==1);calls++;return fail==3 ? -EACCES:0;
}
#define venus_boot_no_tz(a,b,c) (-99)
static int qcom_scm_mem_protect_video_var(u32 a,u32 b,u32 c,u32 d) {
    assert(calls==2 && !a && b==0x25800000 && c==0x01000000 && d==0x24800000);
    calls++;return fail==4 ? -EIO:0;
}
static int qcom_scm_pas_shutdown(int id) { assert(calls==3);calls++;return 0; }
"""
c += extract('firmware.c','int venus_boot(', '\n}')
c += r"""
static void test_fw(void) {
    const struct venus_resources res={"venus.mdt",0,0x25800000,0x01000000,0x24800000};
    struct device dev={0};
    struct venus_core v={&dev,&res,1,{0}};
    const int err[]={0,-EPROBE_DEFER,-ENOENT,-EACCES,-EIO}, expected[]={3,0,1,2,4};
    for(fail=0;fail<5;fail++) {
        calls=0;
        assert(venus_boot(&v)==err[fail] && calls==expected[fail]);
    }
    puts("PASS mocked firmware success, defer, load, authentication and protection rollback");
}
"""
c += r"""
int main(void) {
    test_fw();
    struct core core={NULL,mmio,mmio};
    struct venus_hfi_device h={&core};
    mmio[WRAPPER_INTR_MASK/4]=~0U;
    status=1;ready_at=100;
    assert(venus_boot_core(&h)==0 && polls==100);
    assert(mmio[WRAPPER_INTR_MASK/4]==~(BIT(2)|BIT(4)));
    polls=0;ready_at=101;
    assert(venus_boot_core(&h)==-ETIMEDOUT && polls==100);
    for(unsigned i=1;i<8;i++) {
        ready_at=1;status=BIT(i)|1;polls=0;
        assert(venus_boot_core(&h)==-EIO && polls==1);
    }
    struct hfi_buffer_requirements b[12]={0}, out[11]={0}, old[11];
    u32 words[128]={0};
    struct hfi_msg_session_property_info_pkt *p=(void*)words;
    assert(sizeof(*b)==32 && sizeof(*p)==20 && HFI_BUFFER_TYPE_MAX==11);
    for(int i=0;i<12;i++) b[i].type=i+1;
    b[0].hold_count=4;b[0].count_min=1;b[1].count_min=18;b[2].count_actual=9;
    p->num_properties=1;
    memcpy(p->data,b,sizeof b);
    for(unsigned n=0;n<=sizeof(*p)+sizeof b;n++){
        p->shdr.hdr.size=n;
        int valid=n>20 && n<=372 && (n-20)%32==0;
        assert((sm8150_bufreq(p,out)==0)==valid);
    }
    assert(out[0].count_min==4 && out[0].hold_count==1 && out[0].count_actual==4);
    assert(out[1].count_actual==18 && out[2].count_actual==9);
    memcpy(old,out,sizeof old);
    p->shdr.hdr.size=372;
#define BAD(field,val) do { u32 orig=b[10].field;b[10].field=val;memcpy(p->data,b,sizeof b); \
    assert(sm8150_bufreq(p,out)!=0 && !memcmp(old,out,sizeof old)); b[10].field=orig; } while(0)
    BAD(type,0); BAD(type,1); BAD(alignment,3); BAD(count_min,33); BAD(size,~0U);
    BAD(region_size,~0U); BAD(count_actual,33); BAD(hold_count,33);
    memcpy(p->data,b,sizeof b);p->num_properties=2;assert(sm8150_bufreq(p,out)!=0);
    puts("PASS VPU5 boot polling, mask, 405 packet lengths and invalid requirements");
}
"""
with tempfile.TemporaryDirectory() as d:
    exe = d+'/test'
    subprocess.run(shlex.split(os.getenv('CC','cc')) + ['-Wall','-Werror','-fno-strict-aliasing','-x','c','-','-o',exe],input=c,text=True,check=True)
    subprocess.run(shlex.split(os.getenv('RUNNER',''))+[exe],check=True)
