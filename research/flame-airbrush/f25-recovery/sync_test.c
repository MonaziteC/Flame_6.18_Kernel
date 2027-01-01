/* SPDX-License-Identifier: GPL-2.0-only */
/* Run the unchanged native entry point; simulate only FD refs / AP pins. */
#include <assert.h>
#include <errno.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include "wire.h"
_Static_assert(sizeof(struct ab_sync64) == 64, "LP64 sync ABI");
_Static_assert(offsetof(struct ab_sync64, remote) == 32, "remote union");
_Static_assert(offsetof(struct ab_sync64, bytes) == 48, "transfer size");
_Static_assert(_IOW('U', 2, struct ab_sync64) == 0x40405502, "stock command");
/* Minimal kernel backends; remote.inc, sync.inc and wire.h unchanged. */
#include <limits.h>
#include <fcntl.h>
struct device { int refs; };
struct pci_dev { struct device dev; };
struct kref { unsigned int n; };
#define kref_init(k) ((k)->n=1)
#define kref_get(k) (assert((k)->n), ++(k)->n)
#define kref_put(k,fn) do { assert((k)->n); if (!--(k)->n) fn(k); } while (0)
#define get_device(d) (++(d)->refs, (d))
#define put_device(d) (--(d)->refs)
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define IS_ERR_OR_NULL(p) (!(p) || (uintptr_t)(p) > UINTPTR_MAX-4095)
#define IS_ERR(p) ((uintptr_t)(p) > UINTPTR_MAX-4095)
#define PTR_ERR(p) ((intptr_t)(p))
#define PAGE_SHIFT 12
#define PAGE_ALIGNED(x) (!((x)&4095))
#define GFP_KERNEL 0
#define kzalloc(n, gfp) calloc(1,n)
#define kfree(p) free(p)
struct gen_pool { unsigned long base; size_t n; int alloc; };
static int pools, exporterr;
static struct gen_pool *gen_pool_create(int o,int node) {
	(void)o; (void)node; ++pools; return calloc(1,sizeof(struct gen_pool)); }
static int gen_pool_add(struct gen_pool *p,unsigned long b,size_t n,int node) {
	(void)node;p->base=b;p->n=n;return 0; }
static unsigned long gen_pool_alloc(struct gen_pool *p,size_t n) {
	if(n>p->n || p->alloc) return 0;
	p->alloc=1;return p->base; }
static void gen_pool_free(struct gen_pool *p,unsigned long a,size_t n) {
	assert(p->alloc && p->base==a && n<=p->n);p->alloc=0; }
static void gen_pool_destroy(struct gen_pool *p) { assert(!p->alloc);--pools;free(p); }
enum dma_data_direction {unused};
struct dma_buf;struct dma_buf_attachment;struct sg_table;
struct dma_buf_ops {
	int (*attach)(struct dma_buf *,struct dma_buf_attachment *);
	struct sg_table *(*map_dma_buf)(struct dma_buf_attachment *,enum dma_data_direction);
	void (*unmap_dma_buf)(struct dma_buf_attachment *,struct sg_table *,enum dma_data_direction);
	void (*release)(struct dma_buf *);
};
struct dma_buf_export_info { const struct dma_buf_ops *ops; size_t size; int flags; void *priv; };
#define DEFINE_DMA_BUF_EXPORT_INFO(name) struct dma_buf_export_info name={0}
struct dma_buf { const struct dma_buf_ops *ops; int refs; void *priv; };
static struct dma_buf *held;
static struct dma_buf *dma_buf_export(struct dma_buf_export_info *i)
{
	if(exporterr) return ERR_PTR(-ENOMEM);
	struct dma_buf *b=calloc(1,sizeof(*b));b->ops=i->ops;b->refs=1;b->priv=i->priv;
	return b;
}
static struct dma_buf *dma_buf_get(int fd)
{
	if(fd!=37 || !held) return ERR_PTR(-EBADF);
	++held->refs; return held;
}
static void dma_buf_put(struct dma_buf *b) {
	assert(b->refs); if(!--b->refs){b->ops->release(b); free(b);}
}
#include "remote.inc"
struct ab_map { void *pages; struct dma_buf *remote_buf; int busy; unsigned long long remote; };
static int pinerr, pins;
static int ab_pin_ap(struct ab_map *m, struct pci_dev *p, unsigned long long addr,
		     unsigned long long len, int dir)
{
	(void)p; (void)addr; (void)len; (void)dir;
	if(pinerr) return -ENOMEM;
	++pins; m->pages=&pins;
	return 0;
}
#include "sync.inc"
int main(void)
{
	struct pci_dev p={{1}}, p2={{2}};
	struct ab_dram *d=flame_ab_dram_new(&p.dev, 0x24000000,8192);
	struct ab_dram *d2=flame_ab_dram_new(&p.dev, 0x24000000,8192);
	struct ab_map m={0};
	struct ab_sync64 req={.local=0xff002000, .remote_type=1, .remote.fd=37,
		.remote_off=4096, .bytes=4096, .direction=1};
	unsigned long long addr=11;
	assert(!IS_ERR(d) && !IS_ERR(d2) && pools==2 && p.dev.refs==3);
	exporterr=1;
	assert(PTR_ERR(flame_ab_remote_alloc(d,8192))==-ENOMEM && !d->pool->alloc && d->refs.n==1);
	exporterr=0;held=flame_ab_remote_alloc(d,8192);
	assert(!IS_ERR(held) && held->refs==1 && d->refs.n==2);
	assert(PTR_ERR(flame_ab_remote_alloc(d,1))==-ENOSPC);
	assert(held->ops->attach(held,NULL)==-EOPNOTSUPP);
	assert(flame_ab_prepare_sync(&m,d,&p2,&req)==-EINVAL);
	assert(flame_ab_prepare_sync(&m,d2,&p,&req)==-EXDEV);
	const struct dma_buf_ops *saved=held->ops; held->ops=NULL;
	assert(flame_ab_prepare_sync(&m,d,&p,&req)==-EXDEV);
	held->ops=saved;
	req.remote.fd=99; assert(flame_ab_prepare_sync(&m,d,&p,&req)==-EBADF);
	req.remote.fd=-1; assert(flame_ab_prepare_sync(&m,d,&p,&req)==-EBADF);
	req.remote.fd=37;
	req.local_type=1; assert(flame_ab_prepare_sync(&m,d,&p,&req)==-EOPNOTSUPP);
	req.local_type=0; req.remote_type=0;
	assert(flame_ab_prepare_sync(&m,d,&p,&req)==-EOPNOTSUPP);
	req.remote_type=1; req.local_off=1;
	assert(flame_ab_prepare_sync(&m,d,&p,&req)==-EOPNOTSUPP);
	req.local_off=0; req.remote_off=4097;
	assert(flame_ab_prepare_sync(&m,d,&p,&req)==-ERANGE);
	req.remote_off=~0ULL; assert(flame_ab_prepare_sync(&m,d,&p,&req)==-ERANGE);
	req.remote_off=4096; req.local=~0ULL;
	assert(flame_ab_prepare_sync(&m,d,&p,&req)==-EFAULT);
	req.local=9; req.direction=0; assert(flame_ab_prepare_sync(&m,d,&p,&req)==-EINVAL);
	req.direction=2; req.bytes=0; assert(flame_ab_prepare_sync(&m,d,&p,&req)==-EINVAL);
	req.bytes=4096; pinerr=1;
	assert(flame_ab_prepare_sync(&m,d,&p,&req)==-ENOMEM);
	assert(!pins && held->refs==1 && !m.remote_buf && !m.pages);
	assert(ab_remote_window(~0ULL-1, 8, 0, 3, &addr)==-ERANGE && addr==11);
	pinerr=0; assert(!flame_ab_prepare_sync(&m,d,&p,&req));
	assert(pins==1 && held->refs==2 && m.remote==0x24001000 && m.remote_buf==held);
	assert(flame_ab_prepare_sync(&m,d,&p,&req)==-EINVAL && held->refs==2 && pins==1);
	dma_buf_put(held); held=NULL; /* caller closed the fd; in-flight mapping still owns allocation */
	flame_ab_dram_put(d); flame_ab_dram_put(d2);
	assert(pools==1 && p.dev.refs==2 && m.remote_buf->refs==1);
	dma_buf_put(m.remote_buf); assert(!pools && p.dev.refs==1);
	puts("PASS native sync layout, real prepare entry point and owned-window error paths");
}
