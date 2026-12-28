/* Test the production read-only selector against authorized static original bytes.
 * Reads the fixed Global_cal asset from stdin; no dump, no device access. */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <assert.h>
#include <string.h>
#include <linux/errno.h>
#include "flame-global-topology.h"
static void wr32(u8 *p,u32 v){for(unsigned i=0;i<4;i++)p[i]=(u8)(v>>(8*i));}
static u32 rd32(const u8 *p){u32 v=0;for(unsigned i=0;i<4;i++)v|=(u32)p[i]<<(8*i);return v;}
int main(void){
 u8 raw[FLAME_ACDB_GLOBAL_BYTES],copy[FLAME_ACDB_TOPOLOGY_V3_BYTES];
 struct flame_global_blob src,out,view;
 u32 flags;unsigned cases=0;
 assert(fread(raw,1,sizeof(raw),stdin)==sizeof(raw)&&fgetc(stdin)==EOF);
 for(int v=FLAME_TOPOLOGY_LEGACY;v<=FLAME_TOPOLOGY_INSTANCE_V3;v++){
  const size_t stride=v?8:4,expected=v?4060:1304;
  u32 mask=v?15:11;
  assert(flame_global_topology_select(raw,sizeof raw,v,&src,&flags)==0&&src.size==expected&&flags==mask);cases++;
  printf("real stock asset v%d: %zu bytes, %u records, calibration topology coverage=%#x PASS\n",v,src.size,rd32(src.data),flags);
  assert(src.data>=raw&&src.data+src.size<=raw+sizeof raw);
  memcpy(copy,src.data,src.size);view=(struct flame_global_blob){copy,src.size};
  for(size_t j=0;j<src.size;j++){view.size=j;assert(flame_global_topology_records_audit(&view,v,&flags)==-EINVAL&&!flags);cases++;}view.size=src.size;
  /* Every record header mutation fails closed, not a fabricated ACK. */
  size_t pos=4;u32 count=rd32(copy);
  for(u32 i=0;i<count;i++){
    u32 n=rd32(copy+pos+12),orig;
    const size_t fields[]={0,4,8,12};const u32 invalid[]={99,0,0xffffffff,0xffffffff};
    for(unsigned k=0;k<4;k++){orig=rd32(copy+pos+fields[k]);wr32(copy+pos+fields[k],invalid[k]);assert(flame_global_topology_records_audit(&view,v,&flags)==-EINVAL&&!flags);wr32(copy+pos+fields[k],orig);cases++;}
    if(i){orig=rd32(copy+pos+4);wr32(copy+pos+4,rd32(copy+8));assert(flame_global_topology_records_audit(&view,v,&flags)==-EINVAL&&!flags);wr32(copy+pos+4,orig);cases++;}
    if(n){orig=rd32(copy+pos+16);wr32(copy+pos+16,0);assert(flame_global_topology_records_audit(&view,v,&flags)==-EINVAL&&!flags);wr32(copy+pos+16,orig);cases++;}
    /* Presence of the required module has to remain a real record match. */
    if(rd32(copy+pos+4)==0x10000aaa){orig=rd32(copy+pos+16);wr32(copy+pos+16,0xdeadbeef);assert(flame_global_topology_records_audit(&view,v,&flags)==0&&!(flags&1));wr32(copy+pos+16,orig);cases++;}
    pos+=16+(size_t)n*stride;
  }
  assert(pos==src.size);cases++;
  assert(flame_global_topology_records_audit(&view,v,&flags)==0&&flags==mask);cases++;
  raw[0]^=1;assert(flame_global_topology_select(raw,sizeof raw,v,&out,&flags)==-EKEYREJECTED&&!out.data&&!flags);raw[0]^=1;cases++;
  assert(flame_global_topology_select(raw,sizeof raw-1,v,&out,&flags)==-EINVAL&&!out.data&&!flags);cases++;
 }
 assert(flame_global_topology_select(raw,sizeof raw,2,&out,&flags)==-EINVAL&&!out.data&&!flags);cases++;
 printf("PASS %u cases; exact original asset and strict negative parser tests, no device or transport\n",cases);
 return 0;
}
