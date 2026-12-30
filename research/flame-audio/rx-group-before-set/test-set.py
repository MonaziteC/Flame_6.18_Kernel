#!/usr/bin/env python3
"""Exercise the actual protected AFE SET helper. APR is stubbed at handoff."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys,subprocess
s=(Path(sys.argv[1])/'sound/soc/qcom/qdsp6/q6afe.c').read_text()
i=s.index('static int flame_send_set_locked(')
fn=s[i:s.index('\n}',i)+2]
prefix=r'''
#include <stdint.h>
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#include <stdio.h>
#define lockdep_assert_held(x) ((void)0)
#define usleep_range(x,y) ((void)0)
enum {TERTIARY_TDM_RX_0=8,TERTIARY_TDM_TX_0=9,FLAME_TDM_GROUP_ACKED=1,
      ADSP_EBADPARAM=2,ADSP_EBUSY=12,ADSP_ENOTREADY=10};
struct q6afe { int flame_group_state[2]; void *apr; };
struct q6afe_port { struct q6afe *afe; int token,flame_group_claimed,flame_group_iid,flame_rx_cookie,flame_rx_borrow_cookie; };
struct flame_set_progress { int stage,acked,nack,sent; };
struct apr_pkt { struct {int opcode;} hdr; };
struct q6core; struct flame_core_global_ack;
static int calls,err,transient,stale,busy;
static int q6afe_port_is_quiescent(struct q6afe_port*p){return !busy;}
static int q6core_flame_global_ack_check(void*a,void*b,const void*c){return stale?-ESTALE:0;}
static int afe_apr_send_tracked_locked(void*a,void*b,void*c,int d,void*e,bool f,int*sent,int*nack){
 calls++;*sent=1;
 if(err<0)return err;
 *nack=(calls<=transient)?ADSP_EBUSY:err;
 return *nack?-EINVAL:0;
}
'''
cases=r'''
int main(void){
 struct q6afe afe={{1,1},NULL};
 struct q6afe_port p={&afe,8,1,1,42,0};
 struct apr_pkt pkt={{0x100fa}};
 struct flame_set_progress r={0};
 #define send(stage) flame_send_set_locked(&p,NULL,NULL,&pkt,true,&r,stage)
 afe.flame_group_state[0]=0;assert(send(1)==-ESTALE);
 afe.flame_group_state[0]=2;assert(send(1)==-ESTALE);
 afe.flame_group_state[0]=1;
 p.flame_rx_cookie=0;assert(send(1)==-ESTALE);p.flame_rx_cookie=42;
 p.flame_rx_borrow_cookie=1;assert(send(1)==-ESTALE);p.flame_rx_borrow_cookie=0;
 p.flame_group_iid=0;assert(send(1)==-ESTALE);p.flame_group_iid=1;
 p.flame_group_claimed=0;assert(send(1)==-ESTALE);p.flame_group_claimed=1;
 busy=1;assert(send(1)==-EBUSY);busy=0;stale=1;assert(send(1)==-ESTALE);stale=0;
 assert(!calls&&!r.sent);
 err=ADSP_EBADPARAM;assert(send(1)==-EINVAL&&calls==1&&r.nack==2&&!r.acked);
 err=-ETIMEDOUT;calls=0;assert(send(1)==-ETIMEDOUT&&calls==1&&!r.nack&&!r.acked);
 err=ADSP_ENOTREADY;calls=0;assert(send(1)==-EINVAL&&calls==3&&!r.acked);
 err=0;calls=0;transient=1;assert(!send(1)&&calls==2&&r.acked==1);
 assert(!send(2)&&r.acked==2&&calls==3);
 p.token=9;p.flame_rx_cookie=0;afe.flame_group_state[1]=0;
 assert(send(1)==-ESTALE&&calls==3);
 afe.flame_group_state[1]=1;assert(!send(1)&&calls==4);
 puts("PASS group ownership, stale epochs, hard NACK, timeout, bounded transient retry and TX independence");
}
'''
with TemporaryDirectory() as d:
    subprocess.run(['cc','-std=c11','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all','-x','c','-','-o',d+'/test'],input=prefix+fn+cases,text=True,check=True)
    subprocess.run([d+'/test'],check=True)
