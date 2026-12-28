#!/usr/bin/env python3
"""Host-only fault tests using exact provider probe/get/live/remove functions."""
from pathlib import Path
import subprocess,tempfile,sys
assert len(sys.argv)==2
root=Path(sys.argv[1])/'sound/soc/qcom/qdsp6'
src=(root/'flame-core-cal-dma-provider.c').read_text()
consts='\n'.join(x for x in (root/'flame-core-cal-dma-provider.h').read_text().splitlines() if x.startswith('#define FLAME_CAL_'))+'\n'
body=src[src.index('struct flame_core_cal_supplier {'):]
for forbidden in ('iommu_attach_device(', 'iommu_map(', 'iommu_iova_to_phys(', 'apr_send_pkt(', 'dma_buf_attach(', 'dma_alloc_coherent('):
 assert forbidden not in body,forbidden
pre=r'''
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include <stddef.h>
#include <errno.h>
#include <assert.h>
typedef uint32_t u32;typedef uint64_t u64;
#define PAGE_SIZE 4096ULL
#define min(a,b) ((a)<(b)?(a):(b))
#define max(a,b) ((a)>(b)?(a):(b))
#define min_not_zero(a,b) ((a)?min(a,b):(b))
#define ALIGN(a,b) (((a)+(b)-1)&~((b)-1))
struct kernel_param {int unused;};
struct kernel_param_ops {int (*get)(char *,const struct kernel_param *);};
#define module_param_cb(n,op,p,perm) static const struct kernel_param_ops *n __attribute__((used))=op
#define APR_SVC_ADSP_CORE 3
#define APR_DOMAIN_ADSP 4
#define EPROBE_DEFER 517
#define GFP_KERNEL 0
#define DL_FLAG_AUTOREMOVE_CONSUMER 1
#define READ_ONCE(x) (x)
#define ERR_PTR(e) ((void*)(intptr_t)(e))
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p)>=(uintptr_t)-4095)
#define container_of(p,t,m) ((t*)((char*)(p)-offsetof(t,m)))
#define THIS_MODULE NULL
#define dev_info(dev,fmt,...) do {if(0)printf(fmt,##__VA_ARGS__);}while(0)
#define MODULE_DEVICE_TABLE(t,n)
#define module_platform_driver(x)
#define MODULE_DESCRIPTION(x)
#define MODULE_LICENSE(x)
#define MODULE_IMPORT_NS(x)
struct mutex {int unused;};
struct kref {int refs;};
struct bus_type {int unused;};
static const struct bus_type aprbus;
struct of_device_id { const char*compatible; };
struct device_driver {const char*name;const struct of_device_id*of_match_table;};
struct iommu_domain {bool dma;struct {bool force_aperture;u64 aperture_start,aperture_end;}geometry;};
struct device;
struct iommu_group {struct device *member;int count,refs,id;};
struct device_node {
 const char *compatible; bool available,root;
 struct device_node *parent,*smmu,*core;
 int nph, nargs, coreph, refs;
 u32 sid,mask,reg,domain;
};
struct of_phandle_args {struct device_node *np;int args_count;u32 args[2];};
struct device {
 u64 *dma_mask,coherent_dma_mask,bus_dma_limit;
 struct device *parent;struct device_node *of_node;const struct bus_type *bus;
 const struct device_driver *driver;void *drvdata;struct iommu_group *group;struct iommu_domain *domain;
 bool bound, registered;int refs;
};
struct device_link {struct device *consumer,*supplier;};
struct platform_device{struct device dev;};
struct platform_driver{int(*probe)(struct platform_device*);void(*remove)(struct platform_device*);struct device_driver driver;};
struct apr_device {struct device dev;int domain_id,svc_id;struct{int id;void*pr;}svc;};
struct q6core {int refs;};
static struct device_node rootnode,calnode,smmunode,corenode,routernode;
static struct device router,consumer,baddev;
static struct apr_device coredev;
static struct platform_device pdev;
static struct iommu_domain dom;static u64 dmask;static int mask_calls;
static struct iommu_group group;
static struct q6core core, wrongcore;
static struct device_link dl;
static int fault,module_refs,machine,linkok,alloc_count,free_count;
static void *kzalloc(size_t n,int flags){if(fault==99)return NULL;alloc_count++;return calloc(1,n);}
static void kfree(void*p){free_count++;free(p);}
static void kref_init(struct kref*r){r->refs=1;}
static void kref_get(struct kref*r){assert(r->refs>0);r->refs++;}
static void kref_put(struct kref*r,void(*fn)(struct kref*)){assert(r->refs>0);if(!--r->refs)fn(r);}
static void mutex_init(struct mutex*m){}
static void mutex_lock(struct mutex*m){}
static void mutex_unlock(struct mutex*m){}
static struct device *get_device(struct device*d){if(d)d->refs++;return d;}
static void put_device(struct device*d){if(d){assert(d->refs>0);d->refs--;}}
static struct iommu_group *iommu_group_get(struct device*d){if(d->group)d->group->refs++;return d->group;}
static void iommu_group_put(struct iommu_group*g){assert(g->refs>0);g->refs--;}
static int iommu_group_id(struct iommu_group*g){return g->id;}
static int iommu_group_for_each_dev(struct iommu_group*g,void*data,int(*cb)(struct device*,void*)){
 if(!g->count)return 0;
 int ret=cb(g->member,data);if(ret||g->count==1)return ret;
 return cb(&baddev,data);
}
static struct iommu_domain *iommu_get_domain_for_dev(struct device*d){return d->domain;}
static bool iommu_is_dma_domain(struct iommu_domain*d){return d->dma;}
static bool of_machine_is_compatible(const char*s){return machine;}
static bool of_device_is_compatible(struct device_node*n,const char*s){return n&&n->compatible&&!strcmp(n->compatible,s);}
static bool of_device_is_available(struct device_node*n){return n&&n->available;}
static struct device_node *of_get_parent(struct device_node*n){if(n&&n->parent){n->parent->refs++;return n->parent;}return NULL;}
static bool of_node_is_root(struct device_node*n){return n&&n->root;}
static void of_node_put(struct device_node*n){if(n){assert(n->refs>0);n->refs--;}}
static int of_count_phandle_with_args(struct device_node*n,const char*p,const char*f){return n->nph;}
static int of_parse_phandle_with_args(struct device_node*n,const char*p,const char*f,int i,struct of_phandle_args*a){
 if(fault==40||!n->smmu)return -EINVAL;n->smmu->refs++;
 *a=(struct of_phandle_args){n->smmu,n->nargs,{n->sid,n->mask}};return 0;
}
static int of_property_count_u32_elems(struct device_node*n,const char*p){return n->coreph;}
static struct device_node *of_parse_phandle(struct device_node*n,const char*p,int idx){if(n->core)n->core->refs++;return n->core;}
static int of_property_read_u32(struct device_node*n,const char*p,u32*v){if(!strcmp(p,"reg"))*v=n->reg;else if(!strcmp(p,"qcom,domain"))*v=n->domain;else return -EINVAL;return 0;}
static struct device *bus_find_device_by_of_node(const struct bus_type*b,struct device_node*n){
 if(fault==41||n!=coredev.dev.of_node)return NULL;return get_device(&coredev.dev);
}
static struct apr_device *to_apr_device(struct device*d){return (void*)d;}
static struct device_link *device_link_add(struct device*c,struct device*s,int flags){assert(flags==1);dl=(struct device_link){c,s};return &dl;}
static bool device_is_bound(struct device*d){return d->bound;}
static bool flame_provider_link_bound(struct device*c,struct device*s,const struct device_link*l){return linkok&&l&&l->consumer==c&&l->supplier==s&&s->bound;}
static struct q6core *q6core_flame_provider_get(struct device*c,struct device*s,const struct device_link*l){if(fault==42)return ERR_PTR(-ENODEV);core.refs++;return &core;}
static void q6core_flame_provider_put(struct q6core*c){assert(c==&core&&c->refs>0);c->refs--;}
static int dma_set_mask_and_coherent(struct device*d,u64 mask){assert(d==&pdev.dev);mask_calls++;if(fault==100)return -EIO;assert(d->dma_mask&&mask==0x1fffffff&&*d->dma_mask>=mask&&d->coherent_dma_mask>=mask);*d->dma_mask=mask;d->coherent_dma_mask=fault==101?mask-1:mask;return 0;}
static bool device_iommu_mapped(struct device*d){return d->group!=NULL;}
static void platform_set_drvdata(struct platform_device*p,void*d){p->dev.drvdata=d;}
static void *platform_get_drvdata(struct platform_device*p){return p->dev.drvdata;}
static void *dev_get_drvdata(struct device*d){return d->drvdata;}
static bool try_module_get(void*m){module_refs++;return true;}
static void module_put(void*m){assert(module_refs>0);module_refs--;}
'''
post=r'''
static void setup(void){
 fault=module_refs=alloc_count=free_count=0;machine=linkok=1;core.refs=0;
 rootnode=(struct device_node){.root=true};
 smmunode=(struct device_node){.compatible="qcom,sm8150-smmu-500"};
 routernode=(struct device_node){.compatible="qcom,apr-v2",.domain=4};
 corenode=(struct device_node){.compatible="qcom,q6core",.parent=&routernode,.reg=3};
 calnode=(struct device_node){.compatible="google,flame-audio-calibration",.available=true,.parent=&rootnode,.smmu=&smmunode,.core=&corenode,.nph=1,.nargs=2,.coreph=1,.sid=0x1b21};
 router=(struct device){.of_node=&routernode};
 coredev=(struct apr_device){.dev={.parent=&router,.of_node=&corenode,.bus=&aprbus,.bound=true,.registered=true},.domain_id=4,.svc_id=3,.svc={3,&router}};
 dom=(struct iommu_domain){.dma=true};dmask=UINT32_MAX;mask_calls=0;
 group=(struct iommu_group){.member=&pdev.dev,.count=1,.id=45};
 pdev=(struct platform_device){.dev={.of_node=&calnode,.driver=&fl_core_cal_supplier_driver.driver,.group=&group,.domain=&dom,.registered=true,.dma_mask=&dmask,.coherent_dma_mask=UINT32_MAX}};
}
static void balanced(void){
 assert(!rootnode.refs&&!smmunode.refs&&!calnode.refs&&!corenode.refs&&!routernode.refs&&!pdev.dev.refs&&!coredev.dev.refs&&!core.refs&&!group.refs&&!module_refs&&alloc_count==free_count);
}
int main(void){
 for(int i=0;i<38;i++){
  setup();int expected=-ENODEV;
  switch(i){
   case 0: expected=0;break;
   case 1: machine=0;break;
   case 2: calnode.available=false;break;
   case 3: calnode.compatible="qcom,q6asm-dais";break;
   case 4: calnode.parent=&routernode;expected=-EXDEV;break;
   case 5: calnode.nph=2;expected=-ENXIO;break;
   case 6: calnode.nargs=1;expected=-EXDEV;break;
   case 7: calnode.sid=0x1801;expected=-EXDEV;break;
   case 8: calnode.mask=1;expected=-EXDEV;break;
   case 9: smmunode.compatible="wrong";expected=-EXDEV;break;
   case 10:pdev.dev.group=NULL;expected=-EPROBE_DEFER;break;
   case 11:group.count=2;expected=-EXDEV;break;
   case 12:dom.dma=false;expected=-ENXIO;break;
   case 13:calnode.coreph=2;expected=-EINVAL;break;
   case 14:calnode.core=NULL;break;
   case 15:corenode.reg=4;expected=-EXDEV;break;
   case 16:routernode.domain=5;expected=-EXDEV;break;
   case 17:fault=41;expected=-EPROBE_DEFER;break;
   case 18:coredev.dev.bus=NULL;expected=-EXDEV;break;
   case 19:coredev.svc_id=7;expected=-EXDEV;break;
   case 20:linkok=0;expected=-EPROBE_DEFER;break;
   case 21:fault=42;break;
   case 22:fault=99;expected=-ENOMEM;break;
   case 23:pdev.dev.bus_dma_limit=0x1fffdfff;expected=0;break;
   case 24:pdev.dev.bus_dma_limit=UINT32_MAX;expected=0;break;
   case 25:pdev.dev.bus_dma_limit=0x10000ffe;expected=-ERANGE;break;
   case 26:dmask=0x0fffffff;expected=-ERANGE;break;
   case 27:pdev.dev.coherent_dma_mask=0x0fffffff;expected=-ERANGE;break;
   case 28:pdev.dev.dma_mask=NULL;expected=-ERANGE;break;
   case 29:fault=100;expected=-EIO;break;
   case 30:fault=101;expected=-ERANGE;break;
   case 31:dom.geometry.force_aperture=true;dom.geometry.aperture_end=0x0fffffff;expected=-ERANGE;break;
   case 32:dom.geometry.force_aperture=true;dom.geometry.aperture_start=0x20000000;dom.geometry.aperture_end=0x30000000;expected=-ERANGE;break;
   case 33:dom.geometry.force_aperture=true;dom.geometry.aperture_start=0x10000001;dom.geometry.aperture_end=0x10001ffe;expected=-ERANGE;break;
   case 34:dom.geometry.force_aperture=true;dom.geometry.aperture_start=0x10001000;dom.geometry.aperture_end=0x10001fff;expected=0;break;
   case 35:pdev.dev.bus_dma_limit=0x10000fff;expected=0;break;
   case 36:dmask=0x1fffffff;pdev.dev.coherent_dma_mask=dmask;expected=0;break;
   case 37:dom.geometry.force_aperture=true;dom.geometry.aperture_start=UINT64_MAX-1;dom.geometry.aperture_end=UINT64_MAX;expected=-ERANGE;break;
  }
  u64 old=pdev.dev.bus_dma_limit;struct iommu_domain before=dom;
  int ret=fl_cal_supplier_probe(&pdev); assert(ret==expected);
  assert(!memcmp(&before,&dom,sizeof(dom)));
  if(i==11||i==12||i==25||i==26||i==27||i==28||i==31||i==32||i==33||i==37) assert(mask_calls==0);
  assert(!consumer.bus_dma_limit&&!router.bus_dma_limit&&!coredev.dev.bus_dma_limit);
  if(!ret) {assert(mask_calls==1&&dmask==FLAME_CAL_DMA_MASK&&pdev.dev.coherent_dma_mask==FLAME_CAL_DMA_MASK);assert(pdev.dev.bus_dma_limit==min_not_zero(old,FLAME_CAL_IOVA_END));}
  if(ret&&i>=25&&i<=33) assert(pdev.dev.bus_dma_limit==old);
  if(!ret){
   pdev.dev.bound=true;dl=(struct device_link){&consumer,&pdev.dev};
   struct flame_core_cal_supplier *p=flame_core_cal_supplier_get(&consumer,&pdev.dev,&dl);
   assert(!IS_ERR(p)&&module_refs==1&&core.refs==1&&flame_core_cal_supplier_live(p,&core)==0);
   assert(flame_core_cal_supplier_live(p,&wrongcore)==-ESTALE);
   u64 cap=pdev.dev.bus_dma_limit; pdev.dev.bus_dma_limit=cap+1; assert(flame_core_cal_supplier_live(p,&core)==-ESTALE);pdev.dev.bus_dma_limit=cap;
   dmask=UINT32_MAX;assert(flame_core_cal_supplier_live(p,&core)==-ESTALE);dmask=FLAME_CAL_DMA_MASK;
   pdev.dev.coherent_dma_mask=UINT32_MAX;assert(flame_core_cal_supplier_live(p,&core)==-ESTALE);pdev.dev.coherent_dma_mask=FLAME_CAL_DMA_MASK;
   assert(flame_core_cal_supplier_live(p,&core)==0);
   group.count=2; assert(flame_core_cal_supplier_live(p,&core)==-EXDEV);group.count=1;
   fl_cal_supplier_remove(&pdev);
   assert(flame_core_cal_supplier_live(p,&core)==-ESTALE&&core.refs&&group.refs);
   flame_core_cal_supplier_put(p);
  }
  balanced();printf("provider case=%d ret=%d refs balanced PASS\n",i,ret);
 }
 puts("PASS 38 probe paths incl exact mask/cap/geometry and no broadening, repeated live checks; + typed live/removal/reference safety; no DMA or DSP");
}
'''
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp)/'test.c'; p.write_text(pre+consts+body+post)
 subprocess.run(['cc','-std=gnu11','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-Wno-misleading-indentation','-fsanitize=undefined','-fno-sanitize-recover=all',str(p),'-o',str(Path(tmp)/'test')],check=True)
 subprocess.run([str(Path(tmp)/'test')],check=True)

