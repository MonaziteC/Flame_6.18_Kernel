#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Differential host-only orchestration fixture for real R10 vs R11 function.
OS-facing operations mocked; no QRTR socket, device state or physical result."""
from pathlib import Path
import tempfile,subprocess
H=Path(__file__).resolve().parent
B=H.parent/'f25-r10-sensor-stability3'
old=(B/'inventory_probe.c').read_text()
new=(H/'inventory_probe.c').read_text()
oldat=old.index('static int inventory(')
newat=new.index('const char *flame_inventory_stage_name(')
assert old[:oldat]==new[:newat], 'wire/DB/epoch/transport implementation changed!'
def body(s,start):
 return s[s.index(start):s.index('int flame_inventory_ready(uint32_t epoch',s.index(start))]
oldfunc=body(old,'static int inventory(').replace('static int inventory(','static int original_inventory(')
newfunc=body(new,'const char *flame_inventory_stage_name(')
fixture=r'''
#define SQ_FIXTURE
#include "inventory_contract.h"
#include "inventory_probe.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
static unsigned failcase, calls[64],ncall,epoch_n,lookup_n,db_n,clock_n;
static const int64_t DEADLINE=54321;
static void called(unsigned stage){assert(ncall<64);calls[ncall++]=stage;}
static bool epoch_matches(uint32_t epoch){
 assert(epoch==12);unsigned stage=epoch_n++?FLAME_INV_EPOCH_END:FLAME_INV_EPOCH_START;
 called(stage);return failcase!=stage;
}
static int64_t now_ms(void){clock_n++;return 1;}
static int read_db(struct ri_db*d){
 unsigned stage=db_n++?FLAME_INV_DB_RECHECK:FLAME_INV_RAM_DB;called(stage);
 if(failcase==stage){errno=EACCES;return -1;}
 d->n=1;strcpy(d->names[0],(stage==FLAME_INV_DB_RECHECK&&failcase==FLAME_INV_DB_COMPARE)?"gyro":"accel");return 0;
}
static int lookup(uint32_t service,bool exact,struct sockaddr_qrtr*ep,int64_t deadline){
 static const unsigned st[]={FLAME_INV_SSC_LOOKUP,FLAME_INV_VSC_LOOKUP,FLAME_INV_SSC_ENDPOINT_RECHECK,FLAME_INV_VSC_ENDPOINT_RECHECK};
 assert(deadline==DEADLINE&&lookup_n<4);unsigned stage=st[lookup_n++];called(stage);
 assert((service==400)==exact);assert(service==400||service==364);
 if(failcase==stage){errno=ENOENT;return -1;}
 *ep=(struct sockaddr_qrtr){AF_QIPCRTR,service==400?2u:3u,42};
 if(stage==FLAME_INV_VSC_ENDPOINT_RECHECK&&failcase==FLAME_INV_ENDPOINT_COMPARE)ep->sq_port++;
 return 0;
}
static int ssc_round(const struct sockaddr_qrtr*ep,const struct ri_db*db,struct ri_set*out,unsigned round,int64_t deadline){
 assert(ep->sq_node==2&&db->n==1&&deadline==DEADLINE);unsigned stage=round==1?FLAME_INV_SSC_ROUND1:FLAME_INV_SSC_ROUND2;called(stage);
 if(failcase==stage){errno=EIO;return -1;}
 out->count=1;out->uid[0]=(struct sq_uid){1,(round==2&&failcase==FLAME_INV_SSC_SET_COMPARE)?3u:2u};return 0;
}
static int vsc_round(const struct sockaddr_qrtr*ep,struct ri_vsc*out,unsigned round,int64_t deadline){
 assert(ep->sq_node==3&&deadline==DEADLINE);unsigned stage=round==1?FLAME_INV_VSC_ROUND1:FLAME_INV_VSC_ROUND2;called(stage);
 if(failcase==stage){errno=EIO;return -1;}
 out->count=1;out->row[0].handle=(round==2&&failcase==FLAME_INV_VSC_LIST_COMPARE)?2u:1u;return 0;
}
static bool same_ep(struct sockaddr_qrtr a,struct sockaddr_qrtr b){return a.sq_family==b.sq_family&&a.sq_node==b.sq_node&&a.sq_port==b.sq_port;}
'''
main=r'''
struct notice {unsigned stage,event;int observed;};
static struct notice notices[64];static unsigned nn;
static void observer(void*opaque,enum flame_inventory_stage stage,enum flame_inventory_event event,int observed){
 assert(opaque==(void*)0x1234&&nn<64);
 notices[nn++]=(struct notice){stage,event,observed};
 errno=EINTR; // verify noninterference even if reporter touches errno
}
static void reset(unsigned f){failcase=f;ncall=epoch_n=lookup_n=db_n=clock_n=nn=0;errno=0;}
int main(void){
 for(unsigned f=0;f<FLAME_INV_STAGE_COUNT;f++){
  reset(f);int a=original_inventory(true,12,DEADLINE);int ea=errno;
  unsigned saved[64],savedn=ncall,savedclock=clock_n;memcpy(saved,calls,sizeof saved);
  reset(f);int b=inventory(true,12,DEADLINE,observer,(void*)0x1234);
  assert(a==b&&ea==errno&&savedn==ncall&&savedclock==clock_n&&!memcmp(saved,calls,ncall*sizeof *calls));
  assert(nn==f+2-(f==FLAME_INV_READY?1:0));
  for(unsigned i=0;i+1<nn;i++)assert(notices[i].event==FLAME_INV_ENTER&&notices[i].stage==i&&notices[i].observed==0);
  assert(notices[nn-1].stage==f&&notices[nn-1].event==(f==FLAME_INV_READY?FLAME_INV_SUCCESS:FLAME_INV_FAILURE));
  if(f==FLAME_INV_READY)assert(a==1&&notices[nn-1].observed==0);
  else {assert(a==0&&notices[nn-1].observed!=EINTR);
   if(f==FLAME_INV_DB_RECHECK)assert(notices[nn-1].observed==EACCES&&ea==EPROTO);
   if(f==FLAME_INV_SSC_ENDPOINT_RECHECK||f==FLAME_INV_VSC_ENDPOINT_RECHECK)assert(notices[nn-1].observed==ENOENT&&ea==EPROTO);
  }
  // Null observer wrapper has exactly same invoked operations and result.
  reset(f);int z=inventory(true,12,DEADLINE,NULL,NULL);
  assert(z==a&&ea==errno&&ncall==savedn&&!memcmp(saved,calls,ncall*sizeof *calls)&&nn==0);
  assert(strcmp(flame_inventory_stage_name((enum flame_inventory_stage)f),"UNKNOWN"));
 }
 assert(!strcmp(flame_inventory_stage_name((enum flame_inventory_stage)-1),"UNKNOWN"));
 assert(!strcmp(flame_inventory_stage_name(FLAME_INV_STAGE_COUNT),"UNKNOWN"));
 puts("PASS 17 differential orchestration outcomes + null wrapper + observer errno isolation (synthetic OS boundary only)");
}
'''
with tempfile.TemporaryDirectory(prefix='flame-inventory-diag-') as td:
 p=Path(td);(p/'fixture.c').write_text(fixture+oldfunc+newfunc+main)
 subprocess.run(['cc','-std=c11','-O1','-g','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-no-pie','-I'+str(H),'-I'+str(B),str(p/'fixture.c'),'-o',str(p/'fixture')],check=True)
 import os
 r=subprocess.run([str(p/'fixture')],env={**os.environ,'ASAN_OPTIONS':'detect_leaks=0'},capture_output=True,text=True)
 assert r.returncode==0,(r.returncode,r.stdout[-2000:],r.stderr)
 print(r.stdout.splitlines()[-1])
