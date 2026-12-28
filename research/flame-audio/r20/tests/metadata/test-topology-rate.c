#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <limits.h>
#include <linux/errno.h>
#include "flame-audio-cal-uapi.h"
#include "flame-afe-topology.h"
static unsigned cases;
static void mk(s32 *v,int type,int len,int slot,int extent,int fd){
 memset(v,0,52);v[0]=len;v[2]=type;v[3]=len-16;v[5]=slot;v[6]=extent;v[7]=fd;
}
static int call(s32 *v,unsigned len,struct flame_audio_cal_request *r){
 cases++;
 memset(r,0xff,sizeof(*r));return flame_audio_cal_decode_request(FLAME_CAL_SET,v,len,r);
}
static void bad(s32 *v,unsigned len,struct flame_audio_cal_request *r){
 struct flame_audio_cal_request zero={0};assert(call(v,len,r)<0&&!memcmp(r,&zero,sizeof(zero)));
}
int main(void){
 s32 v[13],save;struct flame_audio_cal_request r;
 const s32 rates[]={0,48000,-1,1,44100,96000,22050,INT_MIN,INT_MAX};
 union flame_afe_topology_pkt zero={0},got,expected;
 struct flame_afe_topology_meta m;
 for(int path=0;path<2;path++){
   for(size_t i=0;i<sizeof(rates)/sizeof(rates[0]);i++){
      int rate=rates[i];mk(v,23,48,0,0,0);v[8]=path?0x10001ccc:0x10000ccc;v[9]=path?512:513;v[10]=path;v[11]=rate;
      if(i<2){assert(!call(v,48,&r)&&r.afe.type==23&&r.afe.kind==FLAME_CAL_TOPOLOGY_METADATA&&r.afe.sample_rate==rate&&r.afe.path==path&&r.afe.dma_buf_fd==-1&&r.fd==-1&&!r.extent);
        for(int j=8;j<=10;j++){save=v[j];v[j]^=2;bad(v,48,&r);v[j]=save;}bad(v,44,&r);
      }else bad(v,48,&r);
      /* Mapped common calibration must still carry actual 48 kHz. */
      mk(v,path?17:16,44,0,32,9);v[8]=path?512:513;v[9]=path;v[10]=rate;
      if(i==1){assert(!call(v,44,&r)&&r.afe.kind==FLAME_CAL_MAPPED_DATA&&r.afe.sample_rate==48000&&r.afe.dma_buf_fd==9&&r.fd==9&&r.extent==32);}
      else bad(v,44,&r);
      m=(struct flame_afe_topology_meta){.topology=path?0x10001ccc:0x10000ccc,.acdb_id=path?512:513,.path=path,.sample_rate=rate};
      for(int mode=FLAME_AFE_INSTANCE_ID_UNSUPPORTED;mode<=FLAME_AFE_INSTANCE_ID_SUPPORTED;mode++){
         u16 port=path?FLAME_AFE_TX_PORT:FLAME_AFE_RX_PORT;
         if(i<2){assert(!flame_afe_topology_encode(port,&m,mode,&got));cases++;
            m.sample_rate=48000;assert(!flame_afe_topology_encode(port,&m,mode,&expected)&&!memcmp(&got,&expected,sizeof(got)));cases++;m.sample_rate=rate;
            assert(flame_afe_topology_encode(path?FLAME_AFE_RX_PORT:FLAME_AFE_TX_PORT,&m,mode,&got)<0&&!memcmp(&got,&zero,sizeof(got)));cases++;
         }else{memset(&got,0xff,sizeof(got));assert(flame_afe_topology_encode(port,&m,mode,&got)<0&&!memcmp(&got,&zero,sizeof(got)));cases++;}
      }
   }
 }
 for(int mode=0;mode<2;mode++){
    int app=mode?69940:69936;
    for(size_t i=0;i<sizeof(rates)/sizeof(rates[0]);i++){
      int rate=rates[i];mk(v,9,52,0,0,0);v[8]=0x10000aaa;v[9]=513;v[10]=0;v[11]=app;v[12]=rate;
      if(i<2){assert(!call(v,52,&r)&&r.media.type==9&&r.media.kind==FLAME_MEDIA_CAL_TOPOLOGY_METADATA&&r.media.app_type==app&&r.media.sample_rate==rate&&!r.media.epoch&&r.media.dma_buf_fd==-1&&r.fd==-1);
         for(int j=5;j<=11;j++){save=v[j];v[j]^=1;bad(v,52,&r);v[j]=save;}bad(v,48,&r);
      }else bad(v,52,&r);
      mk(v,11,48,mode,4164,9);v[8]=513;v[9]=0;v[10]=app;v[11]=rate;
      if(i==1){assert(!call(v,48,&r)&&r.media.kind==FLAME_MEDIA_CAL_BUFFER_METADATA&&r.media.sample_rate==48000&&r.media.payload_bytes==4164&&r.media.slot==mode&&r.fd==9&&!r.media.epoch);}
      else bad(v,48,&r);
    }
    mk(v,13,40,0,0,0);v[8]=0x1000ffff;v[9]=app;assert(!call(v,40,&r)&&r.media.type==13&&r.media.sample_rate==48000&&r.fd==-1); 
    mk(v,15,36,0,536,9);v[8]=app;assert(!call(v,36,&r)&&r.media.type==15&&r.media.sample_rate==48000&&r.media.payload_bytes==536&&r.fd==9);
 }
 printf("PASS %u real production descriptor/encoder cases, OEM raw topology rate 0/48000 only, independent mapped common/data 48000, no real transport or fake readiness\n",cases);
 return 0;
}
