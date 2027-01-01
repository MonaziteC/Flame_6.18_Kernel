// SPDX-License-Identifier: GPL-2.0-only
/* Compile the kernel engine body unchanged against a synchronous fake BAR. */
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include "span.h"
#include "irq.h"
typedef uint32_t u32;
typedef uint64_t u64;
typedef int irqreturn_t;
#define __iomem
#define IRQ_NONE 0
#define IRQ_HANDLED 1
#define DMA_TO_DEVICE 1
#define lower_32_bits(v) ((u32)(v))
#define upper_32_bits(v) ((u32)((v)>>32))
#define spin_lock_irqsave(l,f) do { (f)=0; assert(!*(l)); *(l)=1; } while (0)
#define spin_unlock_irqrestore(l,f) do { assert(!f && *(l)); *(l)=0; } while (0)
#define reinit_completion(c) (*(c)=0)
#define complete(c) (++*(c))
#define wait_for_completion_timeout(c,t) ((void)(t))
struct ab_map { int direction; bool busy; void *dev; };
struct ab_engine {
	int *dbi_lock;
	int rd_irq, wr_irq;
	void *owner_dev; int (*check_lease)(struct ab_engine *);
	void *override, *regs;
	struct ab_progress progress;
	int completion;
	struct ab_map *map;
	struct ab_chunk *chunks;
};
static u32 regs[256], dbi;
static int bells, lock, stuck, reject, noengine, nomask;
static u32 readl(void *p)
{
	assert(lock && (p==&dbi || dbi==0x87));
	return *(u32 *)p;
}
static void writel(u32 value, void *p)
{
	assert(lock);
	if (p==&dbi) {
		if (!reject) dbi=value;
		return;
	}
	assert(dbi==0x87);
	unsigned int off=(unsigned char *)p-(unsigned char *)regs;
	assert(off<sizeof(regs) && !(off&3));
	if ((noengine && (off==0xc || off==0x2c)) ||
	    (nomask && (off==0xa8 || off==0x54))) return;
	if (off==0xac || off==0x58) {
		if (!stuck) regs[(off==0xac?0xa0:0x4c)/4]&=~value;
		return;
	}
	if (off==0x30 || off==0x10) {
		assert(!value && !(regs[(off==0x30?0xa0:0x4c)/4]&0x10001));
		++bells;
	}
	regs[off/4]=value;
}
static int flame_ab_plan(struct ab_map *m, struct ab_chunk *c,
			 unsigned int n, unsigned int limit, unsigned int *count)
{
	struct ab_plan p={c,n,0,limit,5000,0x20000abcdULL,~0ULL};
	int err=ab_append(&p,0x100005678ULL,5000);
	*count=p.count;
	return err;
}
#include "engine.inc"

static int lease(struct ab_engine *e) { return 0; }
static int lost_lease(struct ab_engine *e) { return -ENOLINK; }
static void run(int read, int mode)
{
	struct ab_engine e={.dbi_lock=&lock, .override=&dbi, .regs=regs, .rd_irq=15, .wr_irq=23};
	int vector=read?15:23;
	struct ab_map m={read?1:2,false, &lock};
	struct ab_chunk c[2];
	u32 *status=regs+(read?0xa0:0x4c)/4;
	u32 *ch=regs+(read?0x300:0x200)/4;
	u32 *mask=regs+(read?0xa8:0x54)/4;

	memset(regs,0,sizeof(regs));
	dbi=0x80;
	bells=stuck=0;
	reject=mode==6; noengine=mode==7; nomask=mode==8;
	*mask=0x30003;
	*status=0x20003;
	assert(flame_ab_begin(&e,&m,c,2,4096)==-EXDEV && !bells);
	e.owner_dev=&lock;
	assert(flame_ab_begin(&e,&m,c,2,4096)==-EOPNOTSUPP && !bells);
	e.check_lease=lost_lease;
	assert(flame_ab_begin(&e,&m,c,2,4096)==-ENOLINK && !bells && !m.busy);
	e.check_lease=lease;
	assert(flame_ab_begin(&e,&m,c,1,4096)==-ENOSPC && !bells);
	int result=flame_ab_begin(&e,&m,c,2,4096);
	if (reject || noengine || nomask) {
		assert(result==(reject?-ENOLINK:-EIO) && !bells && !m.busy);
		return;
	}
	assert(!result && bells==1 && dbi==0x80 && m.busy);
	assert(*mask==0x20002 && *status==0x20002 && ch[2]==4096);
	assert(ch[3]==(read?0x5678:0xabcd) && ch[4]==(read?1:2));
	assert(ch[5]==(read?0xabcd:0x5678) && ch[6]==(read?2:1));
	assert(flame_ab_begin(&e,&m,c,2,8)==-EBUSY && c[0].bytes==4096);
	assert(flame_ab_irq(vector,&e)==IRQ_NONE && bells==1);
	if (mode!=2) {
		stuck=mode==3;
		if (mode==4) dbi=~0U;
		*status |= mode==1?0x10001:1;
		assert(flame_ab_irq(read?23:15,&e)==IRQ_NONE && bells==1 && !e.completion);
		assert(flame_ab_irq(vector,&e)==IRQ_HANDLED);
	}
	if (!mode || mode==5) {
		assert(bells==2 && ch[2]==904 && !e.completion);
		assert(ch[3]==(read?0x6678:0xbbcd) && ch[5]==(read?0xbbcd:0x6678));
		*status|=mode==5?0x10000:1;
		assert(flame_ab_irq(vector,&e)==IRQ_HANDLED);
	} else assert(bells==1);
	assert(e.completion==(mode!=2));
	assert(flame_ab_wait(&e,1)==(!mode?0:mode==2?-ETIMEDOUT:mode==4?-ENOLINK:-EIO));
	assert(flame_ab_irq(vector,&e)==IRQ_NONE);
	if (mode) {
		assert(m.busy && e.map==&m && !lock);
		assert(flame_ab_begin(&e,&m,c,2,8)==-EBUSY && c[0].bytes==4096);
		return;
	}
	assert(!m.busy && !e.map && !lock);
}
int main(void)
{
	for (int i=0;i<9;i++) { run(0,i); run(1,i); }
	puts("PASS 18 fake BAR scenarios; wrong MSI ignored and faults retain mappings");
}
