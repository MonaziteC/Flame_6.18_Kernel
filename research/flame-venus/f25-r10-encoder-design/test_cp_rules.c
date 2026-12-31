/* SPDX-License-Identifier: GPL-2.0-only */
/* All states below are synthetic host-only policy checks, not valid SCM proofs. */
#include "cp_table_rules.h"
#include <assert.h>
#include <stdio.h>
static unsigned checks;
#define C(x) do { checks++;assert(x); } while (0)
static void start(struct cp_domain_rule*d,struct cp_table_rule*p)
{
 *d=(struct cp_domain_rule){0};*p=(struct cp_table_rule){0};
 C(cp_domain_init(d,42,7));C(cp_table_new(d,p,0x100000,4096));
 C(!cp_domain_init(d,43,8));C(!cp_table_new(d,p,0x200000,4096));
}
int main(void)
{
 struct cp_domain_rule d;struct cp_table_rule p,q={0};
 C(cp_round_page(4097)==8192);C(!cp_round_page(0));C(!cp_round_page(~0ull));
 C(cp_extent_valid(0x1000,0x1000));C(!cp_extent_valid(1,4096));C(!cp_extent_valid(~0xfffull,4096));
 C(cp_iova_range_valid(CP_IOVA_BASE,CP_PAGE));C(!cp_iova_range_valid(0,4096));
 C(cp_iova_range_valid(CP_IOVA_END-CP_PAGE,CP_PAGE));C(!cp_iova_range_valid(CP_IOVA_END-CP_PAGE,2*CP_PAGE));
 start(&d,&p);C(!cp_can_free(&d,&p));C(!cp_publish(&d,7,42,0,1,1,1));
 C(cp_share_begin(&d,&p));C(!cp_share_begin(&d,&p));C(cp_share_finish(&d,&p,0,CP_MASK_SHARED));
 C(!cp_publish(&d,8,42,1,1,1,1));C(!cp_publish(&d,7,43,1,1,1,1));
 C(!cp_publish(&d,7,42,1,0,1,1));C(!cp_publish(&d,7,42,1,1,0,1));C(!cp_publish(&d,7,42,1,1,1,0));
 C(cp_publish(&d,7,42,1,1,1,1));C(!cp_table_new(&d,&q,0x200000,4096));C(cp_request_release(&d,&p));
 C(!cp_reclaim_begin(&d,&p));C(!cp_can_free(&d,&p));C(!cp_quiesce(&d,7,42,0));C(!cp_quiesce(&d,7,41,1));
 C(cp_quiesce(&d,7,42,1));C(!cp_reclaim_begin(&d,&p));C(cp_tlb_drained(&d,1,1,1));
 C(cp_reclaim_begin(&d,&p));C(!cp_can_free(&d,&p));C(cp_reclaim_finish(&d,&p,0,CP_MASK_HLOS));C(cp_can_free(&d,&p));
 /* exact old Raphael hazard: released page after failed share MUST NOT free */
 start(&d,&p);C(cp_share_begin(&d,&p));C(!cp_share_finish(&d,&p,-5,CP_MASK_HLOS));
 C(d.phase==CP_POISONED&&p.state==CP_PAGE_UNKNOWN);C(!cp_request_release(&d,&p));
 C(!cp_quiesce(&d,7,42,1));C(!cp_can_free(&d,&p));C(!cp_reclaim_begin(&d,&p));
 C(!cp_domain_init(&d,100,8));C(!cp_table_new(&d,&p,0x200000,4096));
 start(&d,&p);C(cp_share_begin(&d,&p));C(!cp_share_finish(&d,&p,0,CP_MASK_HLOS));C(p.state==CP_PAGE_UNKNOWN);
 start(&d,&p);C(cp_share_begin(&d,&p));C(cp_share_finish(&d,&p,0,CP_MASK_SHARED));
 C(cp_publish(&d,7,42,1,1,1,1));C(cp_quiesce(&d,7,42,1));C(cp_request_release(&d,&p));
 C(!cp_tlb_drained(&d,1,0,1));C(d.phase==CP_POISONED);C(!cp_can_free(&d,&p));C(!cp_reclaim_begin(&d,&p));
 start(&d,&p);C(cp_share_begin(&d,&p));C(cp_share_finish(&d,&p,0,CP_MASK_SHARED));
 C(cp_quiesce(&d,7,42,1));C(cp_tlb_drained(&d,1,1,1));C(cp_request_release(&d,&p));C(cp_reclaim_begin(&d,&p));
 C(!cp_reclaim_finish(&d,&p,0,CP_MASK_SHARED));C(p.state==CP_PAGE_UNKNOWN&&!cp_can_free(&d,&p));
 start(&d,&p);C(cp_request_release(&d,&p));C(!cp_can_free(&d,&p));C(cp_quiesce(&d,7,42,1));
 C(cp_tlb_drained(&d,1,1,1));C(cp_can_free(&d,&p));q=p;q.generation++;C(!cp_can_free(&d,&q));
 printf("PASS %u synthetic CP table ownership/lifetime checks; no hardware operations\n",checks);
 return 0;
}
