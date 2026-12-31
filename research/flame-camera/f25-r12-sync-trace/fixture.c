#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include "camss-flame-sof.h"
int main(void)
{
 struct flame_sof_ledger s={0};
 u32 seq=~0U;
 for(u32 i=0;i<2000;++i){
  u64 t=100+(u64)i*20;
  assert(flame_sof_record(&s,t,i?t-20:0,&seq)&&seq==i);
  assert(!flame_sof_record(&s,t,i?t-20:0,&seq)&&!s.fault);
  assert(flame_sof_match(&s,t,i));
 }
 assert(!flame_sof_match(&s,100+1999*20,1999)&&s.fault);
 s=(struct flame_sof_ledger){0};
 assert(flame_sof_record(&s,100,80,&seq)&&seq==0);
 assert(!flame_sof_record(&s,140,120,&seq)&&s.fault); /* lost SOF */
 s=(struct flame_sof_ledger){0};
 assert(!flame_sof_record(&s,0,0,&seq)&&s.fault);
 s=(struct flame_sof_ledger){0};
 assert(!flame_sof_record(&s,100,100,&seq)&&s.fault);
 s=(struct flame_sof_ledger){0};
 assert(flame_sof_record(&s,100,0,&seq));
 assert(!flame_sof_match(&s,101,0)&&s.fault); /* wrong real tick */
 s=(struct flame_sof_ledger){0};
 assert(flame_sof_record(&s,100,0,&seq));
 assert(!flame_sof_match(&s,100,1)&&s.fault); /* wrong VFE sequence */
 s=(struct flame_sof_ledger){0};
 for(u32 i=0;i<FLAME_SOF_DEPTH+1;i++)
  assert(flame_sof_record(&s,100+i*20,i?80+i*20:0,&seq));
 assert(!flame_sof_match(&s,100,0)&&s.fault); /* overwritten ring */
 s=(struct flame_sof_ledger){0};s.next=~0U;
 assert(!flame_sof_record(&s,100,0,&seq)&&s.fault);
 puts("PASS 2000 exact real-latch ledger pairs + duplicate/gap/invalid/mismatched/overwrite/overflow negatives (host fixture only)");
}
