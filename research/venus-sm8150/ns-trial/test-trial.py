"""Build the actual trial functions from a patched Venus source directory.
Host-only, no kernel access. Requires Python 3 and a host C compiler.
"""
from pathlib import Path
import subprocess
import sys
import tempfile

src = Path(sys.argv[1])
hfi = (src / "hfi_venus.c").read_text()
core = (src / "core.c").read_text()
guard = core[core.index("static int sm8150_only_member"):core.index("static int venus_probe(")]
dma = hfi[hfi.index("static int sm8150_check_pages"):hfi.index("/* Called after PAS")]
probe = core[core.index("\tif (IS_SM8150(core) && sm8150_trial)"):
             core.index("\tret = venus_firmware_cfg(core);", core.index("static int venus_probe("))]
setup = hfi[hfi.index("int venus_hfi_sm8150_init_queues("):hfi.index("static int venus_interface_queues_init(")]
assert setup.index("venus_alloc(hdev, &hdev->dsp_queue") < setup.index("sm8150_validate_dma(hdev)") < setup.index("sm8150_init_table(mem)")
mock = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <errno.h>
#include <string.h>
#define PAGE_SIZE 4096u
#define SZ_4K PAGE_SIZE
#define SZ_1M (1u << 20)
#define SHARED_QSIZE (3 * SZ_1M)
#define ALIGNED_SFR_SIZE SZ_4K
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define IS_ALIGNED(x,n) (!((x) % (n)))
#define IS_SM8150(x) true
#define dev_err(d,...) ((void)0)
#define dev_info(d,...) ((void)0)
typedef uint64_t phys_addr_t;
struct device { int dummy; };
struct iommu_domain { int dma; } mock_domain = {1};
struct venus_core { struct device *dev; int irq; bool use_tz; } v = {0,1,true};
struct mem_desc { uint64_t da; void *kva; unsigned size,attrs; };
struct venus_hfi_device {
    struct venus_core *core;
    struct mem_desc ifaceq_table,dsp_queue,sfr;
} h = {&v, {0xdfc00000,&v,SHARED_QSIZE,0}, {0xdf800000,&v,SHARED_QSIZE,0},
          {0xdfbff000,&v,4096,0}};
struct sg_table { unsigned orig_nents; };
struct sg_page_iter { unsigned i; };
#define for_each_sg_page(s,p,n,z) for ((p)->i=0;(p)->i<(n);(p)->i++)
static unsigned calls, allocated, sgerr, truncate_sg, mismatch, missing;
static uint64_t base;
static uint64_t backing(uint64_t da) { return 0x100000000ULL + (da ^ 0x55555000); }
#define sg_page_iter_page(p) backing(base+(p)->i*PAGE_SIZE)
#define page_to_phys(x) (x)
#define iommu_get_domain_for_dev(dev) (&mock_domain)
#define iommu_is_dma_domain(d) ((d)->dma)
static int dma_get_sgtable_attrs(struct device *d, struct sg_table *t, void *k,
                                uint64_t da, unsigned size, unsigned attrs) {
    if (sgerr) return -ENOMEM;
    base=da; t->orig_nents=size/PAGE_SIZE-truncate_sg; allocated++;
    return 0;
}
static void sg_free_table(struct sg_table *t) { assert(allocated); allocated--; }
static uint64_t iommu_iova_to_phys(struct iommu_domain *d, uint64_t da) {
    calls++;
    return calls==missing ? 0 : backing(da)+(calls==mismatch?PAGE_SIZE:0);
}
"""
test = r"""
static unsigned sm8150_attempt,sm8150_trial;
static int pas_err, protect_err, queue_err;
static char trace[20];
static void event(char c) { size_t n=strlen(trace); trace[n]=c; trace[n+1]=0; }
typedef unsigned u32;
struct device_node { unsigned phandle; } root_dt = {1}, smmu_dt = {43};
struct iommu_group { int unused; } grp;
struct iommu_fwspec { unsigned num_ids, ids[4]; } spec = {1,{0x602300}};
struct device target,extra;
static unsigned sm8150_stage=1, skip, second, wrong_model, no_group, ncell=3;
static unsigned live_dt[]={43,0x2300,0x60}, soc_id[]={339,0x20000};
#define dev_iommu_fwspec_get(d) (&spec)
#define dev_name(d) "aa00000.video-codec"
#define of_find_node_by_path(path) (strcmp(path,"/") ? &smmu_dt : &root_dt)
#define of_device_is_compatible(d,n) ((d)==&root_dt)
#define of_property_match_string(d,n,v) (wrong_model)
#define of_property_read_u32_array(d,k,v,n) (memcpy(v,(n)==2?soc_id:live_dt,(n)*4),0)
#define of_property_count_u32_elems(d,k) (ncell)
#define of_property_read_bool(d,k) (skip)
#define of_node_put(d) ((void)0)
#define iommu_group_get(d) (no_group?NULL:&grp)
#define iommu_group_put(g) ((void)0)
#define iommu_group_for_each_dev(g,d,fn) fn(second?&extra:&target,d)
NS_GUARD

#define atomic_xchg(p,n) __atomic_exchange_n(p,n,__ATOMIC_SEQ_CST)
#define venus_boot(c) (event('P'), pas_err)
#define enable_irq(x) event('I')
static int qcom_scm_mem_protect_video_var(unsigned a,unsigned b,unsigned c,unsigned d) {
    assert(!a && b==0x25800000 && c==0x1000000 && d==0x24800000 && c+d==b);
    event('V'); return protect_err;
}
static int venus_hfi_sm8150_init_queues(struct venus_core *c,bool audit) {
    event(audit?'A':'Q'); return queue_err;
}
static int run(unsigned trial) {
    int ret; bool sm8150_irq_enabled=false;
    struct venus_core *core=&v;
    sm8150_trial=trial; trace[0]=0;
    struct device *dev=&target;
    PROBE_BODY
    assert(sm8150_irq_enabled);
    return 0;
err_venus_shutdown:
    event('S');
err_firmware_deinit:
    return ret;
}
#define EXPECT(r,t) do { assert(run(mode)==(r)); assert(!strcmp(trace,t)); } while(0)
int main(void) {
    struct venus_hfi_device orig=h;
    assert(!sm8150_validate_dma(&h) && calls==1537 && !allocated);
    for(unsigned i=1;i<=1537;i++) {
        calls=0; mismatch=i;
        assert(sm8150_validate_dma(&h)==-EFAULT && calls==i && !allocated);
    }
    calls=0; mismatch=0; missing=1537;
    assert(sm8150_validate_dma(&h)==-EFAULT && !allocated);
    missing=0; truncate_sg=1;
    assert(sm8150_validate_dma(&h)==-EIO && !allocated);
    truncate_sg=0; sgerr=1;
    assert(sm8150_validate_dma(&h)==-ENOMEM && !allocated);
    sgerr=0; mock_domain.dma=0;
    assert(sm8150_validate_dma(&h)==-ENODEV);
    mock_domain.dma=1;
    h.sfr.da=h.dsp_queue.da+4096; assert(sm8150_validate_dma(&h)==-EINVAL);
    h=orig; h.dsp_queue.da+=4096; assert(sm8150_validate_dma(&h)==-ERANGE);
    h=orig; h.ifaceq_table.da=0xdfe00000; assert(sm8150_validate_dma(&h)==-ERANGE);
    h=orig; h.sfr.da=0x257ff000; assert(sm8150_validate_dma(&h)==-ERANGE);
    h=orig; h.sfr.da=0xdffff000; assert(!sm8150_validate_dma(&h));
    unsigned mode=0;
    EXPECT(0,"PQI");
    mode=1; EXPECT(0,"PAI"); EXPECT(-EPERM,"");
    mode=2; sm8150_attempt=0;
    spec.num_ids=4; EXPECT(-EINVAL,""); spec.num_ids=1;
    spec.ids[0]=0x602304; EXPECT(-EINVAL,""); spec.ids[0]=0x602300;
    second=1; EXPECT(-EBUSY,""); second=0;
    no_group=1; EXPECT(-ENODEV,""); no_group=0;
    skip=1; EXPECT(-ENODEV,""); skip=0;
    wrong_model=1; EXPECT(-ENODEV,""); wrong_model=0;
    ncell=12; EXPECT(-ENODEV,""); ncell=3;
    soc_id[1]=0x10000; EXPECT(-ENODEV,""); soc_id[1]=0x20000;
    live_dt[0]++; EXPECT(-ENODEV,""); live_dt[0]--;
    live_dt[1]++; EXPECT(-ENODEV,""); live_dt[1]--;
    live_dt[2]++; EXPECT(-ENODEV,""); live_dt[2]--;
    sm8150_stage=2; EXPECT(-EINVAL,""); sm8150_stage=1;
    mode=3; EXPECT(-EINVAL,""); mode=2;
    v.use_tz=false; EXPECT(-EPERM,""); v.use_tz=true;
    pas_err=-EIO; EXPECT(-EIO,"P"); pas_err=0;
    sm8150_attempt=0; protect_err=1; EXPECT(-EIO,"PVS");
    sm8150_attempt=0; protect_err=-EINVAL; EXPECT(-EINVAL,"PVS");
    sm8150_attempt=0; protect_err=0; queue_err=-EFAULT; EXPECT(-EFAULT,"PVAS");
    sm8150_attempt=0; queue_err=0; EXPECT(0,"PVAI");
    puts("PASS: 1537 page substitutions, bounds, SG failures and 22 probe paths");
}
"""
with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp) / "test"
    subprocess.run(["cc","-std=gnu11","-Wall","-Werror","-O2","-x","c","-","-o",exe],
                   input=mock+dma+test.replace("NS_GUARD",guard).replace("PROBE_BODY",probe),text=True,check=True)
    subprocess.run([exe],check=True)
