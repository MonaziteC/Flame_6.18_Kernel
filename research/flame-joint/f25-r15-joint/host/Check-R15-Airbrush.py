#!/usr/bin/env python3
"""R15 exact cold-owner status/preflight; optional explicitly reviewed one shot.
No automatic root, reboot, firmware action, driver binding, module or PCI.
"""
from pathlib import Path
import argparse,json,re,sys,hashlib
import r13_evidence_base as base
P=Path(__file__).resolve().parent
RELEASE="6.18.39-4k-g3dd93d5f1d92-dirty-f25-r15-joint"
NOTES="54da262ec3e63ad207095e5a3769a4bde509c1b6c1de3e9e0add99f86f7a16b7"
REFERENCE="88186790e9478560bec8645972bea51de2b3b7a6e6ef46a6425c5c522040dcdd"
OWNER=base.BUS+"/s2mpg01-id@66"
GUID=base.UUID
STAGE=r"[a-z0-9-]{1,64}"
RESULT=re.compile(r"^(?:unverified -[1-9][0-9]{0,3} stage="+STAGE+r"|quarantined -[1-9][0-9]{0,3} stage="+STAGE+r"|pmic-revision-observed 0x[0-9a-f]{2} and cold-restored)$")
PREFLIGHT=re.compile(r"^preflight (?:0|-[1-9][0-9]{0,3}) stage="+STAGE+r"$")
OWNER_QUERY=r'''
for p in /sys/bus/i2c/devices/*-0066; do
 [ -d "$p" ] && [ -L "$p/of_node" ] || continue
 n=$(readlink -f "$p/of_node") || continue
 [ "$n" = /sys/firmware/devicetree/base'''+OWNER+''' ] || continue
 i=${p##*/}; d=$(readlink -f "$p/driver");
 [ "$d" = /sys/bus/i2c/drivers/flame_abc_cold_id ] || { echo unbound; continue; }
 printf '%s\n' "$i"
done
'''
def public_name(n):
 return bool(re.fullmatch(r"[A-Za-z0-9,/@#+_.:\-]{1,200}",n))
def mutable(n):
 return n=="/chosen" or n.startswith("/chosen/") or bool(re.fullmatch(r"/memory(?:@[^/]+)?(?:/.*)?",n))
def canon(d):
 return {n:{k:v.hex() for k,v in sorted(props.items())} for n,props in sorted(d.items()) if not mutable(n)}
def compare(ref,now):
 r=canon(ref);a=canon(now)
 shared=set(r)&set(a);add=[];changed=[];ac=cc=0
 for n in sorted(shared):
  for k in sorted(set(a[n])-set(r[n])):
   ac+=1
   # Report only sanitized field names at reference node paths, never raw
   # added property bytes, unknown node paths or arbitrary IDs.
   if public_name(n) and public_name(k): add.append([n,k])
  for k in sorted(r[n]):
   if r[n][k]!=a[n].get(k):
    cc+=1
    if public_name(n) and public_name(k): changed.append([n,k])
 return {"exact":r==a,"canonical_fingerprint":base.sha(json.dumps(a,sort_keys=True,separators=(",",":")).encode()),
   "added_property_count":ac,"added_known_path_property_names":add[:64],
   "changed_or_missing_property_count":cc,"changed_known_property_names":changed[:64],
   "unknown_added_node_count":len(set(a)-set(r)),"missing_reference_node_count":len(set(r)-set(a))}
def reference():
 blob=(P/"r15-airbrush-reference.dtb").read_bytes()
 base.require(base.sha(blob)==REFERENCE,"wrong R15 reference DT")
 d=base.parse_fdt(blob)
 base.require(d[OWNER]["compatible"]==b"google,flame-s2mpg01-cold-id\0" and
   d[base.BUS]["google,flame-abc-pio-only"]==b"" and
   "google,abc-manual-id" not in d[base.PCIE] and
   all(d[x]["status"]==b"disabled\0" for x in (base.PCIE,base.PHY,base.PROFILE)),
   "wrong R15 cold owner DT")
 return d
def state(a,ref):
 epoch=a.epoch();rel=a.query("uname -r");notes=base.valid_notes(a.raw("head -c 65537 /sys/kernel/notes"))
 en=a.query("getenforce")
 try:
  dt=compare(ref,base.parse_fdt(a.raw("head -c 4194305 /sys/firmware/fdt")))
 except base.Stop: dt={"exact":False,"state":"unreadable"}
 aresult=a.query(OWNER_QUERY)
 if aresult=="":owner=None;bound="not_visible"
 elif aresult=="unbound":owner=None;bound="unbound"
 else:
  base.require(re.fullmatch(r"[0-9]{1,8}-0066",aresult),"ambiguous owner; stop")
  owner=aresult;bound="bound"
 result="unavailable"
 if owner is not None:
  result=a.query("cat /sys/bus/i2c/devices/"+owner+"/result")
  base.require(RESULT.fullmatch(result),"unexpected cold-owner result")
 pci=a.query("if [ -d /sys/bus/pci/devices/0001:01:00.0 ]; then echo present; else echo not_enumerated; fi")
 base.require(pci in ("present","not_enumerated"),"PCI evidence unknown")
 base.require(a.epoch()==epoch,"boot/framework changed")
 return epoch,owner,{"kernel_release":rel,"kernel_notes_sha256":notes,"kernel_matches":rel==RELEASE and notes==NOTES,
                  "selinux":en,"dt":dt,"cold_i2c_owner":bound,"previous_result":result,
                  "pci_endpoint":pci,"new_hardware_test":False}
def ready_for_new_action(a,epoch,owner,result,active):
 base.require(result["kernel_matches"] and result["selinux"]=="Enforcing","wrong kernel/security state")
 base.require(result["dt"].get("exact"),"runtime DT differs from reviewed candidate; no pin or PMIC action")
 base.require(owner is not None and result["pci_endpoint"]=="not_enumerated","owner/PCI baseline not clean")
 base.require(result["previous_result"]=="unverified -61 stage=not-attempted","one-shot already spent or previous state unresolved")
 base.require(a.query("id -u")=="0","root required for this exact preflight; no automatic root")
 boot=epoch.split("/",1)[0];base.require(GUID.fullmatch(boot),"invalid boot")
 q=("if ! [ -r /sys/module ] || ! [ -x /sys/module ]; then echo unknown; "
    "else state=clear; for m in flame_venus_gate venus_core venus_dec venus_enc; do "
    "if [ -e /sys/module/$m ] || [ -L /sys/module/$m ]; then state=busy; fi; done; echo $state; fi")
 base.require(a.query(q)=="clear","Venus has already been active, or module state unreadable; no Airbrush action")
 for name in ("r13","r15"):
  p=P/"VenusLogs"/("boot-"+boot+".gate-attempted")
  try:p.lstat()
  except FileNotFoundError:pass
  except OSError:raise base.Stop("local Venus marker not verifiable")
  else:raise base.Stop("existing local Venus attempt marker; no Airbrush action")
  remote="/data/local/tmp/flame-venus-"+name+"-"+boot
  q="if ! [ -r /data/local/tmp ] || ! [ -x /data/local/tmp ]; then echo unknown; elif [ -e "+remote+" ] || [ -L "+remote+" ]; then echo busy; else echo clear; fi"
  base.require(a.query(q)=="clear","remote attempt marker exists or unreadable; stop")
 base.require(a.epoch()==epoch,"boot/framework changed")
def report(a,preflight=False,identify=False):
 ref=reference();a.devices();base.require(a.query("getprop ro.product.device")=="flame","not Pixel 4")
 epoch,owner,result=state(a,ref)
 if not (preflight or identify): return result
 try:
  ready_for_new_action(a,epoch,owner,result,identify)
  path="/sys/bus/i2c/devices/"+owner
  value=a.query("cat "+path+"/preflight")
  base.require(PREFLIGHT.fullmatch(value),"unexpected cold preflight response")
 except base.Stop as e:
  result["identity_admission"]="STOP: "+str(e);result["stopped_before_pon"]=True
  return result
 result["preflight"]=value
 if not identify or value!="preflight 0 stage=cold-electrical-precheck":
  result["identity_admission"]="read-only preflight; PON not requested"
  if identify:result["stopped_before_pon"]=True
  return result
 # Explicit opt-in. Repeat identity/epoch and check markers immediately
 # before the only write. Kernel performs its own electrical and lifetime
 # checks and spends a one-shot even on failure. Never retry here.
 e2,o2,r2=state(a,ref)
 base.require((e2,o2)==(epoch,owner),"boot or owner changed")
 ready_for_new_action(a,epoch,owner,r2,True)
 result["new_hardware_test_requested"]=True
 try:
  a.run("-s",a.serial,"shell","printf identify-cold-once > "+path+"/identify",timeout=35)
  result["write_returned_success"]=True
 except base.Stop:
  result["write_returned_success"]=False
 # Read actual kernel outcome even when echo syscall returned error; no retry.
 try:
  e3,o3,r3=state(a,ref)
  base.require((e3,o3)==(epoch,owner),"boot or owner changed after attempt")
  outcome=r3["previous_result"];result["actual_identity_result"]=outcome
  result["new_hardware_test"]=outcome.startswith("pmic-revision-observed ")
  result["venussafety"]="quarantined; no Venus" if outcome.startswith("quarantined ") else "no reported quarantine; actual gate still rechecks"
 except base.Stop:
  result["actual_identity_result"]="unknown; stop; no retry"
  result["venussafety"]="unknown; stop"
 return result
def main(argv=None):
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument("--serial");p.add_argument("--preflight",action="store_true")
 p.add_argument("--identify",action="store_true");p.add_argument("--reviewed-cold",action="store_true")
 n=p.parse_args(argv)
 try:
  base.require(n.serial is None or base.SERIAL.fullmatch(n.serial),"invalid serial")
  base.require(n.identify==n.reviewed_cold,"physical one-shot requires both --identify and --reviewed-cold")
  result=report(base.Adb(base.locate_adb(),n.serial),n.preflight,n.identify)
  print(json.dumps(result,sort_keys=True,indent=2))
  return 2 if result.get("stopped_before_pon") or (n.identify and not result.get("new_hardware_test")) else 0
 except (base.Stop,OSError,ValueError) as e:
  print("STOP: "+str(e),file=sys.stderr);return 2
if __name__=="__main__":sys.exit(main())
