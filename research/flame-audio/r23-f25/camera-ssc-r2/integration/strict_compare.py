#!/usr/bin/env python3
import os,subprocess,sys,re
from pathlib import Path as P
from collections import Counter
here=P(__file__).resolve().parent;w=P(sys.argv[1]).resolve();p=w/'policy-platform'
exe=P(os.environ['SECILC']);lib=os.environ['LIBSEPOL_LIBRARY_PATH']
env={**os.environ,'LD_LIBRARY_PATH':lib};out=here/'strict';out.mkdir(exist_ok=True)
def compare(name,v,extra=''):
 args=[str(exe),'-m','-M','true','-G','-c','35','-o',str(out/(name+'.policy')),'-f',str(out/(name+'.fc'))]
 for n in ('system__etc__selinux__plat_sepolicy.cil','system__etc__selinux__mapping__202604.cil','system__etc__selinux__plat_sepolicy_genfs_202604.cil','system_ext__etc__selinux__mapping__202604.cil','system_ext__etc__selinux__system_ext_sepolicy.cil','product__etc__selinux__mapping__202604.cil','product__etc__selinux__product_sepolicy.cil','vendor__etc__selinux__plat_pub_versioned.cil'):
  args.append(str(p/n))
 args.extend([str(v),str(p/'odm__etc__selinux__odm_sepolicy.cil')]);args+=([str(extra)] if extra else [])
 a=subprocess.run(args,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True);log=a.stdout;(out/(name+'.log')).write_text(log)
 return parse(name,a.returncode,log)
def parse(name,rc,log):
 blocks=re.split(r'^neverallowx? check failed at ',log,flags=re.M)[1:];asserts=Counter()
 for b in blocks:
  key=re.findall(r'^  (\(neverallowx? .+)$',b,re.M); assert len(key)==1,(name,key)
  al=re.findall(r'^(?:      (\(allow.+)|  (allow .+;))$',b,re.M); assert al
  for a1,a2 in al:asserts[(key[0],a1 or a2)]+=1
 print(name,'strict_exit=',rc,'assertions=',len(blocks),'assertion-rule pairs=',sum(asserts.values()),'pair identities=',len(asserts),flush=True)
 if rc and not blocks:raise ValueError('compile error rather than matching assertions: '+log[:1000])
 return rc,asserts
base=w/'f15-tree/etc/selinux/vendor_sepolicy.cil';candidate=here/'final-overlay/vendor_sepolicy.cil'
negative=out/'test-no-helper-write.cil';negative.write_text('(neverallow vendor_flame_ssc_gate vendor_flame_slpi_gate_state (file (write)))\n(neverallow vendor_flame_ssc_gate vendor_flame_slpi_gate_name (file (write)))\n(neverallow vendor_flame_ssc_gate vendor_flame_first_hal_prop (property_service (set)))\n')
mut=out/'test-inject.cil';mut.write_text(negative.read_text()+'(allow vendor_flame_ssc_gate vendor_flame_slpi_gate_state (file (write)))\n')
from concurrent.futures import ThreadPoolExecutor
with ThreadPoolExecutor(max_workers=4) as pool:
 jobs=[pool.submit(compare,*args) for args in [('F15',base),('R2',candidate),('R2-with-guards',candidate,negative),('R2-write-mutation',candidate,mut)]]
 orig,cand,check,m=[j.result() for j in jobs]
assert cand==orig,'strict regression'
if cand[0]:print('STRICT BLOCK: exact PRE-EXISTING violations, not a clean policy build.',flush=True)
assert check==cand and len(m[1]-cand[1])==1
print('PASS mutation: forbidden helper write caused one additional assertion and never passed silently.',flush=True)
