#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Differential host fixture for actual R10 parser vs observation-only variant."""
from pathlib import Path
import tempfile,subprocess,os,re,hashlib
H=Path(__file__).resolve().parent
V=H.parent/'f25-venus-integration/venus-c2-optin-14d8c5f247da0469bc22a3dcca1f77b68f5a00e81a9d8f33aebb416dbfe58a49/drivers/media/platform/qcom/venus'
original=(V/'hfi_msgs.c').read_text()
assert hashlib.sha256(original.encode()).hexdigest()=="57faed7069a27cfddddf1c1a74a8579616e7f1db9def312f6cbe655f05e311cb"
a=original.index('static int flame_sm8150_dec_mask(')
b=original.index('\nstatic void hfi_sys_init_done',a)
defs=[]
for k in ('CODEC_SUPPORTED','MAX_SESSIONS_SUPPORTED','PROPERTIES_SUPPORTED'):
 m=re.search(r'^#define (HFI_PROPERTY_PARAM_'+k+r')\s+(0x[0-9a-fA-F]+)',(V/'hfi_helper.h').read_text(),re.M)
 assert m;defs.append('#define %s %s'%m.groups())
test=r'''
#include <stdint.h>
#include <errno.h>
#include <stdio.h>
#include <assert.h>
typedef uint32_t u32;
'''
test+='\n'.join(defs)+'\n'+original[a:b]+'\n'+(H/'observed-mask-parser.inc').read_text()
test+=r'''
int main(void){
 u32 wire[]={HFI_PROPERTY_PARAM_CODEC_SUPPORTED,0x701a,0x2002},d=0,e=0,old=0;
 assert(!flame_sm8150_dec_mask(wire,3,1,&old));assert(!flame_sm8150_codec_masks(wire,3,1,&d,&e));
 assert(d==old&&d==0x701a&&e==0x2002); /* synthetic encoder word, NOT R10 evidence */
 unsigned total=0;u32 seed=0x1234;
 for(unsigned n=0;n<20000;n++){
  u32 a[16];
  for(unsigned i=0;i<16;i++){seed=1664525u*seed+1013904223u;
   switch(seed%8){case 0:a[i]=HFI_PROPERTY_PARAM_CODEC_SUPPORTED;break;
    case 1:a[i]=HFI_PROPERTY_PARAM_PROPERTIES_SUPPORTED;break;
    case 2:a[i]=HFI_PROPERTY_PARAM_MAX_SESSIONS_SUPPORTED;break;
    default:a[i]=seed%20;break;}
  }
  unsigned words=seed%17,props=(seed>>8)%19;
  u32 x=0x1111,y=0x1111,z=0x2222;
  int ar=flame_sm8150_dec_mask(a,words,props,&x);
  int br=flame_sm8150_codec_masks(a,words,props,&y,&z);
  assert(ar==br&&x==y);
  if(ar)assert(z==0x2222);
  total++;
 }
 printf("PASS %u old/new decoder parser comparisons + raw encoder word fixture (synthetic only)\n",total);
}
'''
with tempfile.TemporaryDirectory(prefix='venus-mask-fixture-') as td:
 p=Path(td);(p/'test.c').write_text(test)
 subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-O1','-fsanitize=address,undefined','-no-pie',str(p/'test.c'),'-o',str(p/'test')],check=True)
 subprocess.run([p/'test'],env={**os.environ,'ASAN_OPTIONS':'detect_leaks=0'},check=True)
