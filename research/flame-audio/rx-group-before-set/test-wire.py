#!/usr/bin/env python3
"""Check actual Flame topology encoder against an independent packed V3 layout.
Supply the integrated ACK root. APR routing and token assigned later are zero here.
"""
from pathlib import Path
import subprocess,sys,tempfile,struct
root=Path(sys.argv[1])
p=root/'sound/soc/qcom/qdsp6'
apr=(root/'include/linux/soc/qcom/apr.h').read_text()
h=(p/'flame-afe-topology.h').read_text()
c=(p/'flame-afe-topology.c').read_text()
code=r'''
#include <stdbool.h>
#include <stdint.h>
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#define __packed __attribute__((packed))
typedef uint16_t u16;
typedef uint32_t u32;
typedef int32_t s32;
#define APR_SEQ_CMD_HDR_FIELD 0x250
static bool flame_cal_topology_rate_valid(int rate){return rate==48000;}
static bool flame_afe_valid_id_path(int id,int path){return path==0&&(id==513||id==514);}
''' + apr[apr.index('struct apr_hdr {'):apr.index('struct apr_resp_pkt {')] + h[h.index('#define FLAME_AFE_RX_PORT'):h.index('/* Pure documented')] + c[c.index('#define FLAME_ACDB_VI_TX'):] + r'''
int main(void){
    struct flame_afe_topology_meta meta={0x10000ccc,513,0,48000};
    union flame_afe_topology_pkt pkt;
    for (int n=0;n<3;n++){
        if(n==1)meta.acdb_id=514;
        if(n==2){meta.path=1;meta.acdb_id=512;meta.topology=0x10001ccc;}
        assert(!flame_afe_topology_encode(n==2?0x9021:0x9020,&meta,FLAME_AFE_INSTANCE_ID_SUPPORTED,&pkt));
        fwrite(&pkt.v3,sizeof(pkt.v3),1,stdout);
    }
    assert(flame_afe_topology_encode(0x9020,&meta,FLAME_AFE_INSTANCE_ID_SUPPORTED,&pkt)==-EINVAL);
}
'''
with tempfile.TemporaryDirectory() as d:
    exe=d+'/test'
    subprocess.run(['cc','-std=gnu11','-Wall','-Werror','-x','c','-','-o',exe],input=code,text=True,check=True)
    actual=subprocess.check_output([exe])
expected=b''
for tx in (0,0,1):
    expected+=struct.pack('<HH12xI',0x250,64,0x100fa)
    expected+=struct.pack('<HHIIII',0x9020+tx,0,0,0,0,24)
    expected+=struct.pack('<IHHIIII',0x1020c,0,0,0x1025a,8,1,0x10000ccc+tx*0x1000)
assert actual==expected,(actual.hex(),expected.hex())
print('PASS 513/514/512 V3 topology bytes before APR routing, wrong-side rejection')
