#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Diagnostic-only instrumentation of exact previously reviewed R10 inventory.
No target compilation, deployment or protocol change."""
from pathlib import Path
import hashlib, difflib
H=Path(__file__).resolve().parent
base=H.parent/'f25-r10-sensor-stability3'
pins={'inventory_probe.c':'aab600e570a91bc591eef4aefa1ee48b05b5d309e9a3c7d649cec3e78ac60f92',
      'inventory_probe.h':'6543ff359841d225c9ca9adba661c4a946c034506f6dc18cda8165eeec39e2a1'}
for p,sha in pins.items():assert hashlib.sha256((base/p).read_bytes()).hexdigest()==sha
c=(base/'inventory_probe.c').read_text();h=(base/'inventory_probe.h').read_text()
old=h
h=h.replace('#endif\n','''/* Finite diagnostics, no ownership or control operation. ENTER/SUCCESS
 * report errno=0; FAILURE reports the raw observed errno (which may be zero
 * or stale for a parser rejection that does not set errno). Observer must be
 * short/nonblocking, must not reenter inventory, and may not modify the
 * deadline, registry, hardware or results. Original wrapper remains intact. */
enum flame_inventory_stage {
 FLAME_INV_EPOCH_START=0, FLAME_INV_RAM_DB, FLAME_INV_SSC_LOOKUP,
 FLAME_INV_VSC_LOOKUP, FLAME_INV_SSC_ROUND1, FLAME_INV_VSC_ROUND1,
 FLAME_INV_SSC_ROUND2, FLAME_INV_VSC_ROUND2, FLAME_INV_SSC_SET_COMPARE,
 FLAME_INV_VSC_LIST_COMPARE, FLAME_INV_DB_RECHECK, FLAME_INV_DB_COMPARE,
 FLAME_INV_SSC_ENDPOINT_RECHECK, FLAME_INV_VSC_ENDPOINT_RECHECK,
 FLAME_INV_ENDPOINT_COMPARE, FLAME_INV_EPOCH_END, FLAME_INV_READY,
 FLAME_INV_STAGE_COUNT
};
enum flame_inventory_event {
 FLAME_INV_ENTER=0, FLAME_INV_FAILURE, FLAME_INV_SUCCESS
};
typedef void (*flame_inventory_report_fn)(void *opaque,enum flame_inventory_stage stage,
 enum flame_inventory_event event,int observed_errno);
const char *flame_inventory_stage_name(enum flame_inventory_stage stage);
int flame_inventory_ready_report(uint32_t epoch,int64_t deadline_ms,
 flame_inventory_report_fn report,void *opaque);
#endif
''')
assert h!=old
def once(a,b):
 global c
 assert c.count(a)==1,a;c=c.replace(a,b)
once('static int inventory(bool guarded,uint32_t epoch,int64_t deadline){','''const char *flame_inventory_stage_name(enum flame_inventory_stage stage){
 static const char *const names[FLAME_INV_STAGE_COUNT]={
  "EPOCH_START","RAM_DB","SSC_LOOKUP","VSC_LOOKUP","SSC_ROUND1",
  "VSC_ROUND1","SSC_ROUND2","VSC_ROUND2","SSC_SET_COMPARE","VSC_LIST_COMPARE",
  "DB_RECHECK","DB_COMPARE","SSC_ENDPOINT_RECHECK","VSC_ENDPOINT_RECHECK",
  "ENDPOINT_COMPARE","EPOCH_END","READY"};
 unsigned i=(unsigned)stage;return i<FLAME_INV_STAGE_COUNT?names[i]:"UNKNOWN";
}
static void inventory_notify(flame_inventory_report_fn report,void *opaque,
 enum flame_inventory_stage stage,enum flame_inventory_event event,int observed_errno){
 if(!report)return;
 int saved=errno;report(opaque,stage,event,observed_errno);errno=saved;
}
static int inventory(bool guarded,uint32_t epoch,int64_t deadline,
 flame_inventory_report_fn report,void *opaque){''')
once(' const char*stage="EPOCH_START";',''' const char*stage="EPOCH_START";enum flame_inventory_stage detail=FLAME_INV_EPOCH_START;
 int raw_failure=0;bool raw_valid=false;
 inventory_notify(report,opaque,detail,FLAME_INV_ENTER,0);
#define INV_STAGE(s,d) do {stage=(s);detail=(d);inventory_notify(report,opaque,detail,FLAME_INV_ENTER,0);} while(0)
#define INV_DETAIL(d) do {detail=(d);inventory_notify(report,opaque,detail,FLAME_INV_ENTER,0);} while(0)
#define INV_RAW_ERRNO() do {raw_failure=errno;raw_valid=true;} while(0)''')
for s,d in [('RAM_DB','RAM_DB'),('SSC_ROUND1','SSC_ROUND1'),('VSC_ROUND1','VSC_ROUND1'),('SSC_ROUND2','SSC_ROUND2'),('VSC_ROUND2','VSC_ROUND2'),('SSC_CHANGED','SSC_SET_COMPARE'),('VSC_CHANGED','VSC_LIST_COMPARE'),('EPOCH_END','EPOCH_END')]:
 once(' stage="'+s+'";',' INV_STAGE("'+s+'",FLAME_INV_'+d+');')
once(' stage="QRTR_LOOKUP";if(lookup(400,true,&ssc,deadline)||lookup(364,false,&vsc,deadline))goto fail;', ''' INV_STAGE("QRTR_LOOKUP",FLAME_INV_SSC_LOOKUP);if(lookup(400,true,&ssc,deadline))goto fail;
 INV_DETAIL(FLAME_INV_VSC_LOOKUP);if(lookup(364,false,&vsc,deadline))goto fail;''')
once(' stage="DB_CHANGED";if(read_db(&after)||memcmp(&db,&after,sizeof db)){errno=EPROTO;goto fail;}', ''' INV_STAGE("DB_CHANGED",FLAME_INV_DB_RECHECK);if(read_db(&after)){INV_RAW_ERRNO();errno=EPROTO;goto fail;}
 INV_DETAIL(FLAME_INV_DB_COMPARE);if(memcmp(&db,&after,sizeof db)){errno=EPROTO;goto fail;}''')
once(' stage="ENDPOINT_CHANGED";if(lookup(400,true,&s2,deadline)||lookup(364,false,&v2,deadline)||!same_ep(ssc,s2)||!same_ep(vsc,v2)){errno=EPROTO;goto fail;}', ''' INV_STAGE("ENDPOINT_CHANGED",FLAME_INV_SSC_ENDPOINT_RECHECK);if(lookup(400,true,&s2,deadline)){INV_RAW_ERRNO();errno=EPROTO;goto fail;}
 INV_DETAIL(FLAME_INV_VSC_ENDPOINT_RECHECK);if(lookup(364,false,&v2,deadline)){INV_RAW_ERRNO();errno=EPROTO;goto fail;}
 INV_DETAIL(FLAME_INV_ENDPOINT_COMPARE);if(!same_ep(ssc,s2)||!same_ep(vsc,v2)){errno=EPROTO;goto fail;}''')
once(' puts("TRANSPORT_INVENTORY_READY=1', ''' inventory_notify(report,opaque,FLAME_INV_READY,FLAME_INV_SUCCESS,0);
#undef INV_RAW_ERRNO
#undef INV_DETAIL
#undef INV_STAGE
 puts("TRANSPORT_INVENTORY_READY=1''')
once('fail:printf("TRANSPORT_INVENTORY_READY=0 stage=%s errno=%d\\n",stage,errno);return 0;', '''fail:inventory_notify(report,opaque,detail,FLAME_INV_FAILURE,raw_valid?raw_failure:errno);
 printf("TRANSPORT_INVENTORY_READY=0 stage=%s errno=%d\\n",stage,errno);return 0;''')
once(' return inventory(true,epoch,deadline_ms);',''' return inventory(true,epoch,deadline_ms,NULL,NULL);
}
int flame_inventory_ready_report(uint32_t epoch,int64_t deadline_ms,
 flame_inventory_report_fn report,void *opaque){
 return inventory(true,epoch,deadline_ms,report,opaque);''')
once(' return inventory(false,0,start+44000)==1?0:3;',' return inventory(false,0,start+44000,NULL,NULL)==1?0:3;')
new={'inventory_probe.c':c,'inventory_probe.h':h}
diff=''
for p,src in new.items():
 (H/p).write_text(src)
 diff+=''.join(difflib.unified_diff((base/p).read_text().splitlines(True),src.splitlines(True),fromfile='a/'+p,tofile='b/'+p))
(H/'0001-inventory-stage-observer.patch').write_text(diff)
