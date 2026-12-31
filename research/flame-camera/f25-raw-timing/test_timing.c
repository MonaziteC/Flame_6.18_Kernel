#include <assert.h>
#include <stdio.h>
#include "work/camss-flame-timing.h"

static enum camss_flame_pair_status run(struct camss_flame_pair_state *state,
		u32 sequence, struct camss_flame_ticks raw, u64 expected_sof, u64 expected_eof)
{
	u64 sof=~0ull,eof=~0ull;
	enum camss_flame_pair_status p=camss_flame_pair(&raw,state,sequence,&sof,&eof);
	assert(sof==expected_sof && eof==expected_eof);
	return p;
}
int main(void)
{
	struct camss_flame_pair_state s={};
	assert(run(&s,0,(struct camss_flame_ticks){0,0,0,0},0,0)==FLAME_PAIR_INVALID);
	assert(run(&s,0,(struct camss_flame_ticks){100,0,140,0},100,140)==FLAME_PAIR_FIRST);
	assert(run(&s,1,(struct camss_flame_ticks){200,100,240,140},200,240)==FLAME_PAIR_CONTIGUOUS_CANDIDATE);
	/* Next SOF already occurred; current EOF pairs with previous SOF. */
	assert(run(&s,2,(struct camss_flame_ticks){400,300,340,240},300,340)==FLAME_PAIR_CONTIGUOUS_CANDIDATE);
	assert(run(&s,3,(struct camss_flame_ticks){400,300,340,240},300,340)==FLAME_PAIR_STALE);
	assert(run(&s,4,(struct camss_flame_ticks){500,400,540,440},500,540)==FLAME_PAIR_GAP);
	assert(run(&s,5,(struct camss_flame_ticks){600,500,640,540},600,640)==FLAME_PAIR_CONTIGUOUS_CANDIDATE);
	assert(run(&s,6,(struct camss_flame_ticks){600,600,680,640},0,0)==FLAME_PAIR_INVALID);
	assert(run(&s,6,(struct camss_flame_ticks){800,700,720,730},0,0)==FLAME_PAIR_INVALID);
	assert(run(&s,6,(struct camss_flame_ticks){800,700,720,710},0,0)==FLAME_PAIR_INVALID);
	assert(run(&s,8,(struct camss_flame_ticks){900,800,940,840},900,940)==FLAME_PAIR_GAP);
	/* Sequence wraps only when the raw EOF chain is continuous. */
	s=(struct camss_flame_pair_state){.last_eof=940,.last_sequence=0xffffffffu};
	assert(run(&s,0,(struct camss_flame_ticks){1000,900,1040,940},1000,1040)==FLAME_PAIR_CONTIGUOUS_CANDIDATE);
	/* Counter/reset backward: no continuous match. */
	assert(run(&s,1,(struct camss_flame_ticks){100,50,140,80},100,140)==FLAME_PAIR_GAP);
	/* Stress boundary values, no arithmetic overflow in pairing. */
	s=(struct camss_flame_pair_state){};
	assert(run(&s,0,(struct camss_flame_ticks){~0ull-1,~0ull-3,~0ull,~0ull-2},~0ull-1,~0ull)==FLAME_PAIR_FIRST);
	puts("PASS 14 timing states: zero, first, contiguous, next-SOF, stale, skipped, invalid-latch ordering, sequence wrap/reset, max-u64; candidate is not SOE");
	return 0;
}
