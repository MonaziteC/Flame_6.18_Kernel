#!/usr/bin/env python3
"""Host fault tests for the actual R12 read-only owner preflight (no hardware)."""
from pathlib import Path
import subprocess, tempfile, sys
if len(sys.argv)!=2: raise SystemExit("usage: test_owner.py <integrated ACK q6core.c>")
src=Path(sys.argv[1]).read_text()
body=src[src.index("struct fl_avcs_dma_check {"):src.index("static int q6core_flame_register_verified_blob(")]
for forbidden in ("dma_alloc_coherent(", "dma_free_coherent(", "fl_avcs_xfer(", "apr_send_pkt(", "iommu_map(", "iommu_attach_device(", "memcpy("):
    assert forbidden not in body, forbidden
pre=r'''
#include <stdio.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <assert.h>
#include <errno.h>
#include <stddef.h>
typedef uint32_t u32;
#define APR_SVC_ADSP_CORE 3
#define APR_SVC_ASM 7
#define PAGE_SIZE 4096
#define FLAME_CORE_TOPOLOGY_UNREGISTERED 0
#define spin_lock_irqsave(l,f) ((f)=0)
#define spin_unlock_irqrestore(l,f) ((void)(f))
#define dev_info(d,fmt,...) do { if (0) printf(fmt, ##__VA_ARGS__); } while(0)
#define dev_warn(d,fmt,...) dev_info(d,fmt,##__VA_ARGS__)
struct iommu_domain {int dma;};
struct node {
 const char *compat;
 const char *pd[2];
 int nph, narg, nstrings, parse_error;
 u32 sid, mask;
 struct node *provider;
};
struct device {
 struct device *parent;
 void *bus;
 struct node *of_node;
 const char *name;
 bool bound, platform, mapped;
 int refs;
 struct iommu_group *group;
 struct iommu_domain *domain;
};
struct apr_device {
 struct device dev;
 struct {void *pr;} svc;
 int id;
};
struct q6core {
 struct apr_device *adev;
 bool topology_live;
 int topology_state, topology_lock;
};
struct firmware {void *data; size_t size;};
struct flame_global_blob {void *data; size_t size;};
struct of_phandle_args {struct node *np;int args_count;u32 args[2];};
struct iommu_group {struct device *members[2];int count, refs,id;};
static struct iommu_group g,other_g;
static struct iommu_domain dom;
static struct device router, d, outsider;
static struct apr_device parent, core_dev;
static struct node smmu, nd, np, nc;
static struct q6core c;
static struct firmware f;
static int digest_error, machine_ok, groups_seen, replace_group;
static int of_node_refs;
static struct iommu_group *iommu_group_get(struct device *dev) {
 struct iommu_group *g=dev->group;
 if (++groups_seen==2 && replace_group) g=&other_g;
 if (g)g->refs++;
 return g;
}
static void iommu_group_put(struct iommu_group *g) {assert(g->refs>0);g->refs--;}
static int iommu_group_id(struct iommu_group *g){return g->id;}
static int iommu_group_for_each_dev(struct iommu_group*g,void*data,int(*cb)(struct device*,void*)) {
 int r=0;for(int i=0;i<g->count;i++) {r=cb(g->members[i],data);if(r)return r;} return r;}
static struct iommu_domain *iommu_get_domain_for_dev(struct device *d){return d->domain;}
static bool iommu_is_dma_domain(struct iommu_domain *d){return d->dma;}
static bool device_is_bound(struct device*d){return d->bound;}
static bool dev_is_platform(struct device*d){return d->platform;}
static const char *dev_driver_string(struct device*d){return d->name;}
static bool of_device_is_compatible(struct node*n,const char*s){return n && !strcmp(n->compat,s);}
static struct apr_device *to_apr_device(struct device*d){return (void*)d;}
static bool q6core_flame_is_service(struct apr_device *a,int id){return a&&a->id==id;}
static int of_property_count_strings(struct node*n,const char*p){return n?n->nstrings:-EINVAL;}
static int of_property_read_string_index(struct node*n,const char*p,int i,const char**s){if(!n||!n->pd[i])return -EINVAL;*s=n->pd[i];return 0;}
static bool of_machine_is_compatible(const char*s){return machine_ok;}
static bool device_iommu_mapped(struct device*d){return d->mapped;}
static int of_count_phandle_with_args(struct node*n,const char*p,const char*f){return n->nph;}
static int of_parse_phandle_with_args(struct node*n,const char*p,const char*f,int i,struct of_phandle_args*a) {
 if(n->parse_error)return n->parse_error;
 of_node_refs++;
 *a=(struct of_phandle_args){n->provider,n->narg,{n->sid,n->mask}};return 0;
}
static void of_node_put(struct node*n){assert(of_node_refs>0);of_node_refs--;}
static struct device *get_device(struct device*d){d->refs++;return d;}
static void put_device(struct device*d){assert(d->refs>0);d->refs--;}
static int flame_global_topology_verify(void*data,size_t n,struct flame_global_blob*b){*b=(struct flame_global_blob){data,n};return digest_error;}
'''
post=r'''
static void setup(void){
 dom=(struct iommu_domain){.dma=1};
 g=(struct iommu_group){.members={&d},.count=1,.id=12};
 other_g=(struct iommu_group){.members={&d},.count=1,.id=13};
 smmu=(struct node){.compat="qcom,sm8150-smmu-500"};
 nd=(struct node){.compat="qcom,q6asm-dais",.nph=1,.narg=2,.sid=0x1801,.provider=&smmu};
 np=(struct node){.compat="qcom,q6asm",.pd={"avs/audio","msm/adsp/audio_pd"},.nstrings=2};
 nc=(struct node){.compat="qcom,q6core",.pd={"avs/audio","msm/adsp/audio_pd"},.nstrings=2};
 parent=(struct apr_device){.dev={.parent=&router,.bus=&g,.of_node=&np,.bound=1},.svc={&router},.id=7};
 core_dev=(struct apr_device){.dev={.parent=&router,.bus=&g,.of_node=&nc,.bound=1},.svc={&router},.id=3};
 c=(struct q6core){.adev=&core_dev,.topology_live=1};
 d=(struct device){.parent=&parent.dev,.bus=&other_g,.of_node=&nd,.name="q6asm-dai",.bound=1,.platform=1,.mapped=1,.group=&g,.domain=&dom};
 f=(struct firmware){.data=NULL,.size=39588};
 digest_error=groups_seen=replace_group=of_node_refs=0; machine_ok=1;
}
int main(void) {
 for(int i=0;i<24;i++) {
  int expected=-EOPNOTSUPP,step=0,expected_step=34;
  setup();
  switch(i) {
   case 0: expected_step=40;break;
   case 1: digest_error=-EBADMSG;expected=-EBADMSG;expected_step=33;break;
   case 2: d.parent=NULL;expected=-ENODEV;break;
   case 3: d.name="wrong";expected=-ENODEV;break;
   case 4: parent.dev.parent=&outsider;expected=-ENODEV;break;
   case 5: parent.dev.bus=&other_g;expected=-ENODEV;break;
   case 6: parent.svc.pr=&outsider;expected=-ENODEV;break;
   case 7: parent.id=4;expected=-ENODEV;break;
   case 8: np.pd[1]="different";expected=-ENODEV;break;
   case 9: nc.nstrings=1;expected=-ENODEV;break;
   case 10: machine_ok=0;expected=-ENODEV;break;
   case 11: c.topology_live=0;expected=-ENODEV;break;
   case 12: d.mapped=0;expected=-ENXIO;break;
   case 13: nd.nph=2;expected=-ENXIO;break;
   case 14: nd.parse_error=-EINVAL;expected=-ENXIO;break;
   case 15: nd.narg=1;expected=-EXDEV;break;
   case 16: nd.sid=0x1821;expected=-EXDEV;break;
   case 17: nd.mask=1;expected=-EXDEV;break;
   case 18: smmu.compat="wrong";expected=-EXDEV;break;
   case 19: d.group=NULL;expected=-ENXIO;break;
   case 20: replace_group=1;expected=-ESTALE;break;
   case 21: g.members[1]=&outsider;g.count=2;expected=-EXDEV;break;
   case 22: d.domain=NULL;expected=-ENXIO;break;
   case 23: dom.dma=0;expected=-ENXIO;break;
  }
  int ret=q6core_flame_register_mapped(&c,&d,&f,&step);
  assert(ret==expected && step==expected_step);
  assert(!d.refs && !g.refs && !other_g.refs && !of_node_refs && !c.topology_state);
  printf("case=%d step=%d ret=%d reference balance PASS\n",i,step,ret);
 }
 puts("PASS 24 cases: no DMA or APR; even valid local owner returns EOPNOTSUPP");
}
'''
with tempfile.TemporaryDirectory(prefix="flame-owner-") as tmp:
 p=Path(tmp)/"test.c";p.write_text(pre+body+post)
 subprocess.run(["cc","-std=gnu11","-Wall","-Wextra","-Werror","-Wno-unused-parameter","-fsanitize=undefined","-fno-sanitize-recover=all",str(p),"-o",str(Path(tmp)/"test")],check=True)
 subprocess.run([str(Path(tmp)/"test")],check=True)

