/* Host-only: compile exact production pure profile/volume functions, read
 * two canonical ACDB buffers from stdin. Never invokes APR, audio or device. */
#include <stdio.h>
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include <string.h>
#include <stdlib.h>
#include <errno.h>
#include <openssl/sha.h>
typedef uint32_t u32; typedef int32_t s32; typedef uint8_t u8;
#define ARRAY_SIZE(a) (sizeof(a)/sizeof(*(a)))
static inline u32 get_unaligned_le32(const u8*p){return (u32)p[0]|(u32)p[1]<<8|(u32)p[2]<<16|(u32)p[3]<<24;}
static inline void put_unaligned_le32(u32 v,u8*p){for(int i=0;i<4;i++)p[i]=(u8)(v>>(8*i));}
static inline void sha256(const u8*p,size_t n,u8 out[32]){SHA256(p,n,out);}
#include "flame-adm-volume-proof.h"
#include "flame-media-wire.h"
int main(int argc,char **argv){
    u8 *spk=malloc(FM_SPEAKER_SIZE), *global=malloc(FM_GLOBAL_SIZE);
    if(!spk||!global)return 2;
    if(argc>1&&!strcmp(argv[1],"profile")){
       if(fread(spk,1,FM_SPEAKER_SIZE,stdin)!=FM_SPEAKER_SIZE||fread(global,1,FM_GLOBAL_SIZE,stdin)!=FM_GLOBAL_SIZE||getchar()!=EOF)return 3;
       int failed=0;
       for(unsigned mode=1;mode<=2;mode++)for(unsigned rx=513;rx<=514;rx++){
         struct fm_profile p;u8 adm[16+FM_ADM_N],asmpp[16+FM_ASM_N];
         int r=fm_load_profile_rx(&p,mode,rx,spk,FM_SPEAKER_SIZE,global,FM_GLOBAL_SIZE),a=999,s=999;
         if(!r){a=fm_pack_pp(&p,FM_ADM_SET,adm,sizeof(adm));s=fm_pack_pp(&p,FM_ASM_SET,asmpp,sizeof(asmpp));}
         printf("mode=%u acdb=%u profile=%d ADMpack=%d ASMpack=%d\n",mode,rx,r,a,s);if(r||a||s)failed++;
       }
       return !!failed;
    }
    if(argc!=3||strcmp(argv[1],"volume"))return 4;
    unsigned i=(unsigned)atoi(argv[2]);if(i>=ARRAY_SIZE(flame_volume_databases))return 5;
    const struct flame_volume_db *db=&flame_volume_databases[i];
    u8 *data=malloc(db->size); if(!data||fread(data,1,db->size,stdin)!=db->size||getchar()!=EOF)return 6;
    if(!flame_volume_asset_allowed(db->name,db->size))return 7;
    int failed=0;
    for(unsigned rx=513;rx<=514;rx++)for(unsigned app=69936;app<=69940;app+=4){
      int r=flame_volume_db_no_table(db,data,db->size,rx,app);printf("db=%u acdb=%u app=%u volume-proof=%d\n",i,rx,app,r);failed+=!!r;
    }
    return !!failed;
}
