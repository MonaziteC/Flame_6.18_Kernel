#!/usr/bin/env python3
"""Compile real disconnected candidate against deterministic mock Linux APIs.
No hardware, no APR/DSP, no altered production owner-attestation path.
Lifecycle tests construct private objects directly inside the test TU only.
"""
from pathlib import Path
import subprocess,tempfile,sys
import sys
assert len(sys.argv)==2, 'usage: test_lifecycle.py <integrated R13 ACK tree>'
root=Path(sys.argv[1])
src=(root/'sound/soc/qcom/qdsp6/flame-core-cal-dma.c').read_text()
body=src[src.index('enum flame_core_cal_dma_state {'):]
assert 'flame_core_cal_supplier_get(consumer, supplier, link)' in body
assert 'flame_core_cal_supplier_live(m->provider, v.core)' in body
for forbidden in ('apr_send_pkt(', 'iommu_attach_device(', 'iommu_map(', 'iommu_iova_to_phys(', 'dma_buf_fd(', 'phys_to_virt('):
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
#include <fcntl.h>
typedef uint8_t u8; typedef uint64_t u64; typedef uint32_t u32;
#define PAGE_SIZE 4096
#define FLAME_ACDB_TOPOLOGY_V3_BYTES 4060U
#define FLAME_ACDB_GLOBAL_BYTES 39588U
#define FLAME_TOPOLOGY_ADM 1U
#define FLAME_TOPOLOGY_ASM 2U
#define FLAME_TOPOLOGY_AFE_RX 4U
#define FLAME_TOPOLOGY_AFE_TX 8U
#define FLAME_TOPOLOGY_INSTANCE_V3 1
#define GFP_KERNEL 0
#define READ_ONCE(x) (x)
#define ERR_PTR(e) ((void*)(intptr_t)(e))
#define ERR_CAST(p) ((void*)(p))
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p)>=(uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p)||IS_ERR(p))
#define EPROBE_DEFER 517
#define IS_ALIGNED(v,a) (!((v)&((a)-1)))
#define check_add_overflow(a,b,c) __builtin_add_overflow(a,b,c)
#define lockdep_assert_held(x) ((void)(x))
#define mutex_lock(x) ((void)(x))
#define mutex_unlock(x) ((void)(x))
enum dma_data_direction { DMA_TO_DEVICE=1, DMA_FROM_DEVICE=2 };
struct mutex {int unused;};
struct device_driver {int unused;};
struct iommu_domain {int dma;};
struct device;
struct iommu_group {struct device *member;int n,refs;};
struct device {const char *of_node; const struct device_driver *driver;struct iommu_group *group;struct iommu_domain *domain;u64 mask;bool bound,registered;int refs;};
struct device_link {int dummy;};
struct q6core {int unused;};
struct flame_core_cal_supplier {bool live;int refs;struct q6core *core;};
struct flame_audio_provider_pair {struct mutex lock; bool live; u64 epoch;int refs;};
struct flame_audio_provider_view {u64 binding_epoch;struct q6core *core;};
struct dma_buf {u8 bytes[4096];size_t size;bool genuine;int refs;bool private;};
struct dma_buf_attachment {struct dma_buf *buf;struct device *dev;};
struct scatterlist {u64 addr;size_t len;};
struct sg_table {struct scatterlist *sgl;int nents;};
struct dma_heap {int unused;};
struct iosys_map {void *vaddr;bool is_iomem;};
struct flame_global_blob {const u8 *data;size_t size;};
struct firmware {const u8 *data;size_t size;};
struct flame_fixed_global_lease {struct mutex *lock;struct dma_buf *buffer;const void *owner;u64 epoch;};
struct flame_audio_cal_registration {struct dma_buf *object;};
static struct device_driver drv;
static struct iommu_domain dom;
static struct iommu_group group;
static struct device dev, consumer;
static struct device_link link;
static struct flame_audio_provider_pair pair;
static struct q6core core;
static struct flame_core_cal_supplier provider;
static bool provider_available;
static struct dma_buf original, private_buf;
static struct dma_buf_attachment attach;
static struct scatterlist sg;
static struct sg_table table;
static struct dma_heap heap;
static struct flame_fixed_global_lease source;
static struct flame_audio_cal_registration reg;
static u8 full_file[39588];static struct firmware fw;
static int fault, begins, ends, vmaps, vunmaps, allocs, dbputs, heaps, heap_puts, attaches, detaches,maps,unmaps, cpuactive,vactive,attachactive,mapactive, private_refs,livecalls,machine,linkbound;
static void *kzalloc(size_t n,int flags){return calloc(1,n);}
static void *kmemdup(const void*d,size_t n,int flags){void*p=malloc(n);if(p)memcpy(p,d,n);return p;}
static void kfree(void*p){free(p);}
static void kfree_sensitive(void*p){free(p);}
static bool of_machine_is_compatible(const char*s){return machine;}
static bool flame_provider_link_bound(struct device*c,struct device*s,const struct device_link*l){return linkbound;}
static struct mutex *flame_audio_provider_pair_lock(struct flame_audio_provider_pair*p){return &p->lock;}
static int flame_audio_provider_pair_view_locked(struct flame_audio_provider_pair*p,struct flame_audio_provider_view*v){
 livecalls++;
 if(!p->live)return -ENODEV;
 if((fault==19&&livecalls==2)||(fault==20&&livecalls==3)||(fault==21&&livecalls==4))return -ESTALE;
 v->binding_epoch=p->epoch;v->core=&core;return 0;
}
static struct flame_core_cal_supplier *flame_core_cal_supplier_get(struct device*c,struct device*s,const struct device_link*l){
 if(strcmp(s->of_node,"google,flame-audio-calibration"))return ERR_PTR(-ENODEV);
 if(!provider_available)return ERR_PTR(-EOPNOTSUPP);provider.refs++;return &provider;
}
static int flame_core_cal_supplier_live(struct flame_core_cal_supplier*p,struct q6core*c){return p&&p->live&&p->core==c?0:-ESTALE;}
static void flame_core_cal_supplier_put(struct flame_core_cal_supplier*p){assert(p->refs>0);p->refs--;}
static int flame_audio_provider_pair_get_locked(struct flame_audio_provider_pair*p){p->refs++;return 0;}
static void flame_audio_provider_pair_put(struct flame_audio_provider_pair*p){assert(p->refs>0);p->refs--;}
static bool device_is_registered(struct device*d){return d->registered;}
static bool device_is_bound(struct device*d){return d->bound;}
static struct device *get_device(struct device*d){d->refs++;return d;}
static void put_device(struct device*d){assert(d->refs>0);d->refs--;}
static struct iommu_group *iommu_group_get(struct device*d){if(d->group)d->group->refs++;return d->group;}
static void iommu_group_put(struct iommu_group*g){assert(g->refs>0);g->refs--;}
static int iommu_group_for_each_dev(struct iommu_group*g,void*data,int(*cb)(struct device*,void*)){
 if(!g->n)return 0;
 int ret=cb(g->member,data);if(ret || g->n==1)return ret;
 return cb(&consumer,data);
}
static struct iommu_domain *iommu_get_domain_for_dev(struct device*d){return d->domain;}
static bool iommu_is_dma_domain(struct iommu_domain*d){return d->dma;}
static u64 dma_get_mask(struct device*d){return d->mask;}
static bool flame_audio_system_uncached_buffer(const struct dma_buf*b,size_t*n){if(!b || !b->genuine)return false;*n=b->size;return true;}
static int flame_fixed_global_revalidate(struct flame_fixed_global_lease*l,const void*o,u64 e,const struct flame_audio_cal_registration*r){
 if(fault==1||l->owner!=o||l->epoch!=e||l->buffer!=r->object)return -EACCES;
 return 0;
}
static int flame_global_topology_select(const u8*d,size_t n,int variant,struct flame_global_blob*b,u32*coverage){
 assert(variant==FLAME_TOPOLOGY_INSTANCE_V3);
 if(fault==6||n!=39588)return -EBADMSG;
 for(size_t i=0;i<n;i++){
  u8 exp=(i>=128&&i<4188)?(u8)((i-128)^0x5a):0xaa;
  if(d[i]!=exp)return -EBADMSG;
 }
 *b=(struct flame_global_blob){d+128,(fault==24?1304:4060)};
 *coverage=(fault==23?7:15);return 0;
}
static int dma_buf_begin_cpu_access(struct dma_buf*b,enum dma_data_direction dir){
 begins++;assert(!cpuactive);
 if((!b->private&&fault==3)||(b->private&&fault==10))return -EIO;
 assert(dir==(b->private?DMA_TO_DEVICE:DMA_FROM_DEVICE));cpuactive=1;return 0;
}
static int dma_buf_end_cpu_access(struct dma_buf*b,enum dma_data_direction dir){
 ends++;assert(cpuactive&&!vactive);cpuactive=0;
 if((!b->private&&fault==5)||(b->private&&fault==12))return -EIO;return 0;
}
static int dma_buf_vmap_unlocked(struct dma_buf*b,struct iosys_map*m){
 vmaps++;assert(cpuactive&&!vactive);if((!b->private&&fault==4)||(b->private&&fault==11))return -ENOMEM;*m=(struct iosys_map){b->bytes,false};vactive=1;return 0;
}
static bool iosys_map_is_null(struct iosys_map*m){return !m->vaddr;}
static void dma_buf_vunmap_unlocked(struct dma_buf*b,struct iosys_map*m){assert(vactive);vactive=0;vunmaps++;}
static void iosys_map_memset(struct iosys_map*m,size_t off,int v,size_t len){memset((u8*)m->vaddr+off,v,len);}
static void iosys_map_memcpy_to(struct iosys_map*m,size_t off,const void*p,size_t len){memcpy((u8*)m->vaddr+off,p,len);}
static void iosys_map_memcpy_from(void*p,const struct iosys_map*m,size_t off,size_t len){memcpy(p,(u8*)m->vaddr+off,len);}
static struct dma_heap *dma_heap_find(const char*name){assert(!strcmp(name,"system-uncached"));if(fault==7)return NULL;heaps++;return &heap;}
static void dma_heap_put(struct dma_heap*h){assert(h==&heap);heap_puts++;}
static struct dma_buf *dma_heap_buffer_alloc(struct dma_heap*h,size_t n,int flags,u64 hf){
 assert(h==&heap&&n==4096&&hf==0&&!private_refs);if(fault==8)return ERR_PTR(-ENOMEM);
 private_buf=(struct dma_buf){.size=n,.genuine=(fault!=9),.refs=1,.private=true};
 memset(private_buf.bytes,0x77,sizeof(private_buf.bytes));private_refs=1;allocs++;return &private_buf;
}
static void dma_buf_put(struct dma_buf*b){assert(b==&private_buf&&private_refs&&!attachactive&&!mapactive);private_refs=0;dbputs++;}
static struct dma_buf_attachment *dma_buf_attach(struct dma_buf*b,struct device*d){
 assert(b==&private_buf&&private_refs&&!attachactive&&d==&dev);
 if(fault==13)return ERR_PTR(-EIO);
 attach=(struct dma_buf_attachment){b,d};attaches++;attachactive=1;return &attach;
}
static void dma_buf_detach(struct dma_buf*b,struct dma_buf_attachment*a){assert(attachactive&&!mapactive&&a==&attach&&a->buf==b);attachactive=0;detaches++;}
static struct sg_table *dma_buf_map_attachment_unlocked(struct dma_buf_attachment*a,enum dma_data_direction d){
 assert(a==&attach&&attachactive&&!mapactive&&d==DMA_TO_DEVICE);
 if(fault==14)return ERR_PTR(-EIO);
 sg=(struct scatterlist){.addr=(fault==17?0x10001:0x10000),.len=(fault==16?4095:4096)};
 table=(struct sg_table){.sgl=&sg,.nents=(fault==15?2:1)};
 mapactive=1;maps++;return &table;
}
static void dma_buf_unmap_attachment_unlocked(struct dma_buf_attachment*a,struct sg_table*t,enum dma_data_direction d){assert(a==&attach&&t==&table&&mapactive&&d==DMA_TO_DEVICE);mapactive=0;unmaps++;}
#define sg_dma_address(s) ((s)->addr)
#define sg_dma_len(s) ((s)->len)
'''
post=r'''
static void setup(void){
 fault=begins=ends=vmaps=vunmaps=allocs=dbputs=heaps=heap_puts=attaches=detaches=maps=unmaps=cpuactive=vactive=attachactive=mapactive=private_refs=livecalls=0; machine=linkbound=1;
 dom=(struct iommu_domain){1};group=(struct iommu_group){.member=&dev,.n=1};
 dev=(struct device){.of_node="google,flame-audio-calibration",.driver=&drv,.group=&group,.domain=&dom,.mask=0xffffffff,.registered=true,.bound=true};
 pair=(struct flame_audio_provider_pair){.epoch=44,.live=true};provider=(struct flame_core_cal_supplier){.live=true,.core=&core};provider_available=false;
 original=(struct dma_buf){.genuine=true,.size=4096,.refs=1};
 memset(full_file,0xaa,sizeof(full_file));for(int i=0;i<4060;i++)full_file[128+i]=original.bytes[i]=(u8)(i^0x5a);fw=(struct firmware){full_file,sizeof(full_file)};
 source=(struct flame_fixed_global_lease){.lock=&pair.lock,.owner=&source,.buffer=&original,.epoch=9};
 reg=(struct flame_audio_cal_registration){.object=&original};
}
static struct flame_core_cal_dma fixture(void) {
 /* Test only: construct in translation unit to validate unreachable backend,
  * not via production attestation and never an actual DMA/IOMMU domain. */
 return (struct flame_core_cal_dma){.pair=&pair,.provider=&provider,.lock=&pair.lock,.consumer=&consumer,.supplier=&dev,.driver=&drv,.group=&group,.domain=&dom,.binding_epoch=44};
}
int main(void) {
 setup();struct flame_core_cal_dma *p=flame_core_cal_dma_bind(&pair,&consumer,&dev,&link);
 assert(IS_ERR(p)&&PTR_ERR(p)==-EOPNOTSUPP&&!allocs&&!maps&&!attaches&&!group.refs);
 dev.of_node="qcom,q6asm-dais";p=flame_core_cal_dma_bind(&pair,&consumer,&dev,&link);
 assert(IS_ERR(p)&&PTR_ERR(p)==-ENODEV&&!allocs&&!maps);
 setup();linkbound=0;p=flame_core_cal_dma_bind(&pair,&consumer,&dev,&link);
 assert(IS_ERR(p)&&PTR_ERR(p)==-EPROBE_DEFER&&!allocs);
 setup();provider_available=true;p=flame_core_cal_dma_bind(&pair,&consumer,&dev,&link);
 assert(!IS_ERR(p)&&provider.refs==1&&pair.refs==1&&!allocs&&!maps);
 assert(!flame_core_cal_dma_destroy(&p)&&!p&&!provider.refs&&!pair.refs&&!group.refs&&!consumer.refs&&!dev.refs);
 puts("PASS bind requires actual typed supplier; typed mock success retains and balances all refs, no map");
 for(int i=0;i<=25;i++){
  setup();struct flame_core_cal_dma m=fixture();fault=i;
  if(i==2)original.genuine=false;
  if(i==18)dev.mask=0xffff;
  if(i==22)original.bytes[4059]^=1;
  if(i==25)full_file[39587]^=1;
  int ret=flame_core_cal_dma_prepare_locked(&m,&source,&source,9,&reg,&fw);
  assert(!cpuactive&&!vactive&&!group.refs&&heaps==heap_puts);
  if(!i){
   assert(!ret&&m.state==FL_CORE_DMA_LOCAL_ONLY&&m.snapshot==&private_buf&&maps==1);
   for(int j=0;j<4060;j++)assert(private_buf.bytes[j]==(u8)(j^0x5a));
   for(int j=4060;j<4096;j++)assert(private_buf.bytes[j]==0);
   original.bytes[0]=0;assert(private_buf.bytes[0]==0x5a);
   assert(flame_core_cal_dma_prepare_locked(&m,&source,&source,9,&reg,&fw)==-EBUSY);
   ret=flame_core_cal_dma_release_locked(&m);
   assert(!ret&&m.state==FL_CORE_DMA_EMPTY&&maps==1&&unmaps==1&&attaches==detaches&&allocs==dbputs);
  } else if(i==20||i==21){
   assert(ret==-ESTALE&&private_refs&&attachactive&&m.state==FL_CORE_DMA_QUARANTINED&&!detaches&&!unmaps&&!dbputs);
   assert((i==21)==mapactive);
   fault=0;assert(flame_core_cal_dma_release_locked(&m)==-ESTALE&&!detaches&&!unmaps&&!dbputs);
  } else {
   assert(ret<0&&m.state==FL_CORE_DMA_EMPTY&&!private_refs&&!attachactive&&!mapactive&&allocs==dbputs&&attaches==detaches&&maps==unmaps);
  }
  printf("case=%d ret=%d map=%d unmap=%d retained=%d PASS\n",i,ret,maps,unmaps,m.state==FL_CORE_DMA_QUARANTINED);
 }
 setup();struct flame_core_cal_dma m=fixture();
 assert(!flame_core_cal_dma_prepare_locked(&m,&source,&source,9,&reg,&fw));
 pair.live=false;assert(flame_core_cal_dma_release_locked(&m)==-ENODEV);
 assert(m.state==FL_CORE_DMA_QUARANTINED&&mapactive&&attachactive&&private_refs&&!dbputs&&!unmaps);
 pair.live=true;assert(flame_core_cal_dma_release_locked(&m)==-ESTALE);
 puts("PASS removal loss retains all local refs; no rebind cleanup");
 setup();m=fixture();dev.bound=false;assert(flame_core_cal_dma_prepare_locked(&m,&source,&source,9,&reg,&fw)==-ESTALE&&!allocs);
 setup();m=fixture();group.n=2;assert(flame_core_cal_dma_prepare_locked(&m,&source,&source,9,&reg,&fw)==-EXDEV&&!allocs);
 setup();m=fixture();dom.dma=0;assert(flame_core_cal_dma_prepare_locked(&m,&source,&source,9,&reg,&fw)==-ENXIO&&!allocs);
 puts("PASS invalid live supplier/domain/multi-member group fails before allocation");
 setup();m=fixture();source.buffer=NULL;original.bytes[0]^=1;
 assert(!flame_core_cal_dma_check_local_locked(&m,&fw));
 assert(m.state==FL_CORE_DMA_EMPTY&&begins==1&&ends==1&&maps==1&&unmaps==1&&attaches==detaches&&allocs==dbputs&&!private_refs);
 for(int j=0;j<4060;j++)assert(private_buf.bytes[j]==(u8)(j^0x5a));
 for(int j=4060;j<4096;j++)assert(private_buf.bytes[j]==0);
 puts("PASS actual local factory API creates exact private 4060B+zero36, independent of user source, maps/releases local only");
 setup();m=fixture();full_file[39587]^=1;
 assert(flame_core_cal_dma_check_local_locked(&m,&fw)==-EBADMSG&&!allocs&&!maps);
 setup();m=fixture();fault=23;
 assert(flame_core_cal_dma_check_local_locked(&m,&fw)==-EKEYREJECTED&&!allocs&&!maps);
 setup();m=fixture();fault=24;
 assert(flame_core_cal_dma_check_local_locked(&m,&fw)==-EKEYREJECTED&&!allocs&&!maps);
 setup();m=fixture();pair.live=false;
 assert(flame_core_cal_dma_check_local_locked(&m,&fw)==-ENODEV&&!allocs&&!maps);
 setup();m=fixture();fault=21;
 assert(flame_core_cal_dma_check_local_locked(&m,&fw)==-ESTALE&&m.state==FL_CORE_DMA_QUARANTINED&&maps==1&&!unmaps);
 setup();m=fixture();reg.object=NULL;
 assert(flame_core_cal_dma_prepare_locked(&m,&source,&source,9,&reg,&fw)==-EINVAL&&!allocs&&!maps);
 puts("PASS local factory digest/coverage/size/owner loss fail closed; typed NULL rejected");

}
'''
with tempfile.TemporaryDirectory(dir=str(root)) as tmp:
 p=Path(tmp)/"test.c"; p.write_text(pre+body+post)
 subprocess.run(["cc","-std=gnu11","-Wall","-Wextra","-Werror","-Wno-unused-parameter","-Wno-misleading-indentation","-fsanitize=undefined","-fno-sanitize-recover=all",str(p),"-o",str(Path(tmp)/"test")],check=True)
 subprocess.run([str(Path(tmp)/"test")],check=True)

