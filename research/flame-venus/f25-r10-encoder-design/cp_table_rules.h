/* SPDX-License-Identifier: GPL-2.0-only
 * Source-only state rules for a possible exclusive Flame CP_NON_PIXEL
 * encoder page-table provider. No SCM, map, MMIO or kernel registration.
 * Every "proof" argument must be obtained by the future real provider:
 * it is not proof to set a boolean or to evaluate these host fixtures.
 * All operations serialized by an exclusive provider; fresh zeroed objects only.
 */
#ifndef FLAME_CP_TABLE_RULES_H
#define FLAME_CP_TABLE_RULES_H
#define CP_PAGE 4096ull
#define CP_VMID_HLOS 3u
#define CP_VMID_NON_PIXEL 11u
#define CP_MASK_HLOS (1ull << CP_VMID_HLOS)
#define CP_MASK_NON_PIXEL (1ull << CP_VMID_NON_PIXEL)
#define CP_MASK_SHARED (CP_MASK_HLOS|CP_MASK_NON_PIXEL)
#define CP_IOVA_BASE 0x01000000ull
#define CP_IOVA_END  0x25800000ull
/* Retired HOST pages are still not reusable until a proven full teardown. */
enum cp_page_state {
 CP_PAGE_UNUSED=0, CP_PAGE_HOST, CP_PAGE_SHARING, CP_PAGE_SHARED, CP_PAGE_RECLAIMING,
 CP_PAGE_RETIRED, CP_PAGE_UNKNOWN
};
enum cp_phase {
 CP_NEW=0, CP_PREPARING, CP_PUBLISHED, CP_QUIESCED, CP_TLB_DRAINED, CP_POISONED
};
struct cp_domain_rule {
 enum cp_phase phase;
 unsigned long long generation;
 unsigned int session_id;
};
struct cp_table_rule {
 enum cp_page_state state;
 unsigned long long pa,bytes,generation;
 int release_requested;
};
static inline int cp_extent_valid(unsigned long long pa,unsigned long long n)
{
 return pa && n && !(pa&(CP_PAGE-1)) && !(n&(CP_PAGE-1)) &&
        n<=~0ull-pa;
}
static inline unsigned long long cp_round_page(unsigned long long n)
{
 if(!n||n>~0ull-(CP_PAGE-1))return 0;
 return (n+CP_PAGE-1)&~(CP_PAGE-1);
}
static inline int cp_iova_range_valid(unsigned long long iova,unsigned long long bytes)
{
 return iova>=CP_IOVA_BASE&&iova<CP_IOVA_END&&bytes&&
        bytes<=CP_IOVA_END-iova&&!(iova&(CP_PAGE-1))&&!(bytes&(CP_PAGE-1));
}
static inline int cp_domain_init(struct cp_domain_rule*d,unsigned long long generation,
 unsigned int session_id)
{
 if(!d||d->phase!=CP_NEW||d->generation||!generation||!session_id)return 0;
 *d=(struct cp_domain_rule){.phase=CP_PREPARING,.generation=generation,.session_id=session_id};
 return 1;
}
static inline int cp_table_new(const struct cp_domain_rule*d,struct cp_table_rule*p,
 unsigned long long pa,unsigned long long actual_allocation)
{
 if(!d||!p||p->state!=CP_PAGE_UNUSED||p->generation||d->phase!=CP_PREPARING||!cp_extent_valid(pa,actual_allocation))return 0;
 *p=(struct cp_table_rule){.state=CP_PAGE_HOST,.pa=pa,.bytes=actual_allocation,.generation=d->generation};
 return 1;
}
static inline int cp_same(const struct cp_domain_rule*d,const struct cp_table_rule*p)
{
 return d&&p&&d->generation&&p->generation==d->generation&&
        cp_extent_valid(p->pa,p->bytes);
}
static inline int cp_share_begin(struct cp_domain_rule*d,struct cp_table_rule*p)
{
 if(!cp_same(d,p)||d->phase!=CP_PREPARING||p->state!=CP_PAGE_HOST||p->release_requested)return 0;
 p->state=CP_PAGE_SHARING;return 1;
}
/* Any failed/ambiguous SCM result is UNKNOWN, not HOST. In particular an
 * ownership failure can NOT fall through a released && !assigned free path. */
static inline int cp_share_finish(struct cp_domain_rule*d,struct cp_table_rule*p,
 int result,unsigned long long returned_src)
{
 if(!cp_same(d,p)||d->phase!=CP_PREPARING||p->state!=CP_PAGE_SHARING)return 0;
 if(result||returned_src!=CP_MASK_SHARED){p->state=CP_PAGE_UNKNOWN;d->phase=CP_POISONED;return 0;}
 p->state=CP_PAGE_SHARED;return 1;
}
/* io-pgtable free callback records the request, never frees physical memory.
 * A REL_PENDING table is not proof firmware stopped or TLB invalidated. */
static inline int cp_request_release(const struct cp_domain_rule*d,struct cp_table_rule*p)
{
 if(!cp_same(d,p)||p->state==CP_PAGE_UNKNOWN)return 0;
 p->release_requested=1;return 1;
}
static inline int cp_publish(struct cp_domain_rule*d,unsigned int session_id,
 unsigned long long generation,int all_active_page_tables_shared,int map_ledger_complete,
 int payload_cp_owned,int standard_pas_cp_verified)
{
 if(!d||d->phase!=CP_PREPARING||!d->generation||generation!=d->generation||
    session_id!=d->session_id||!all_active_page_tables_shared||!map_ledger_complete||
    !payload_cp_owned||!standard_pas_cp_verified)return 0;
 d->phase=CP_PUBLISHED;return 1;
}
/* Only exact session/epoch firmware release or definitive signed PAS stop is
 * accepted. Never count a timer expiration, failed send or reset property. */
static inline int cp_quiesce(struct cp_domain_rule*d,unsigned int session_id,
 unsigned long long generation,int exact_release_ack_or_pas_stop)
{
 if(!d||(d->phase!=CP_PREPARING&&d->phase!=CP_PUBLISHED)||
    session_id!=d->session_id||generation!=d->generation||!exact_release_ack_or_pas_stop)return 0;
 d->phase=CP_QUIESCED;return 1;
}
/* All IOVA removals checked by byte count, synchronous context TLB inactive,
 * and secure stream blocked/detached from this table before reclaim. */
static inline int cp_tlb_drained(struct cp_domain_rule*d,int exact_unmaps,
 int context_sync_inactive,int stream_blocked)
{
 if(!d||d->phase!=CP_QUIESCED)return 0;
 if(!exact_unmaps||!context_sync_inactive||!stream_blocked){d->phase=CP_POISONED;return 0;}
 d->phase=CP_TLB_DRAINED;return 1;
}
static inline int cp_reclaim_begin(const struct cp_domain_rule*d,struct cp_table_rule*p)
{
 if(!cp_same(d,p)||d->phase!=CP_TLB_DRAINED||p->state!=CP_PAGE_SHARED||!p->release_requested)return 0;
 p->state=CP_PAGE_RECLAIMING;return 1;
}
static inline int cp_reclaim_finish(struct cp_domain_rule*d,struct cp_table_rule*p,
 int result,unsigned long long returned_src)
{
 if(!cp_same(d,p)||d->phase!=CP_TLB_DRAINED||p->state!=CP_PAGE_RECLAIMING)return 0;
 if(result||returned_src!=CP_MASK_HLOS){p->state=CP_PAGE_UNKNOWN;d->phase=CP_POISONED;return 0;}
 p->state=CP_PAGE_RETIRED;return 1;
}
/* Even HOST table callbacks are deferred until definitive TLB drain; no
 * freeing uncertain mappings after an allocation rollback or failed share. */
static inline int cp_can_free(const struct cp_domain_rule*d,const struct cp_table_rule*p)
{
 return cp_same(d,p)&&d->phase==CP_TLB_DRAINED&&p->release_requested&&
        (p->state==CP_PAGE_HOST||p->state==CP_PAGE_RETIRED);
}
#endif
