#!/usr/bin/env python3
"""R16 exact late-only Airbrush PMIC status and explicit one-shot qualification.
No automatic root/reboot/binding/firmware/rail/PCI/DMA command. Physical
one-shot requires reviewed flag and matching awake-orchestrator epoch.
"""
from pathlib import Path
import argparse,json,re,sys,os,stat,time
import r13_evidence_base as base
P=Path(__file__).resolve().parent
MARKER_ROOT=P/"AirbrushLogs"
GUARD_LOG_ROOT=P/"VenusLogs"
RELEASE="6.18.39-4k-g3dd93d5f1d92-dirty-f25-r16-late-joint"
NOTES="0e1480586e0aa33ab4d4fec463172415d7435db7dc71b24378adf62f1ef9f645"
REFERENCE="ef56e114ae313d8e79b3f65ab363355582aff97ef7f336fb4b8d2a6c72cecb2e"
OWNER=base.BUS+"/s2mpg01-id@66"
GATE="/sys/kernel/flame_abc_cold"
GUID=base.UUID
STAGE=r"[a-z0-9-]{1,64}"
ERR=r"(?:0|-[1-9][0-9]{0,3})"
RESULT=re.compile(r"^(?:unverified -[1-9][0-9]{0,3} stage="+STAGE+r"|quarantined -[1-9][0-9]{0,3} stage="+STAGE+r"|pmic-revision-observed 0x[0-9a-f]{2} and cold-restored)$")
PREFLIGHT=re.compile(r"^preflight "+ERR+r" stage="+STAGE+r"$")
PASS="preflight 0 stage=cold-preparation-admissible"
INITIAL="unverified -61 stage=not-attempted"
# Verify native real SE18 parent, not adapter's misleading "device/driver".
# Unavailable/unbound/foreign client states are distinct and never admitted.
ADAPTER_QUERY=r'''
if ! [ -r /sys/bus/i2c/devices ] || ! [ -x /sys/bus/i2c/devices ]; then echo unknown; exit 0; fi
for p in /sys/bus/i2c/devices/i2c-*; do
 [ -d "$p" ] && [ -L "$p/of_node" ] || continue
 n=$(readlink -f "$p/of_node") || continue
 [ "$n" = /sys/firmware/devicetree/base/soc@0/geniqup@cc0000/i2c@c84000 ] || continue
 i=${p##*i2c-}
 case "$i" in *[!0-9]*|'') echo unknown; continue;; esac
 ap=$(readlink -f "$p") || { echo unknown; continue; }
 dev=${ap%/*}
 [ "$(readlink -f "$dev/of_node")" = "$n" ] || { echo unknown; continue; }
 dr=$(readlink -f "$dev/driver")
 [ "$(readlink -f "$dev/subsystem")" = /sys/bus/platform ] &&
 [ "$dr" = /sys/bus/platform/drivers/geni_i2c ] || { echo wrong-driver; continue; }
 nm=$(cat "$p/name") || { echo unknown; continue; }
 state=not-fifo
 [ "$nm" = 'Geni-I2C Flame late FIFO' ] && state=late-fifo
 addr=/sys/bus/i2c/devices/$i-0066
 owner=absent
 if [ -e "$addr" ] || [ -L "$addr" ]; then
   owner=foreign
   node=$(readlink -f "$addr/of_node")
   if [ "$node" = /sys/firmware/devicetree/base/soc@0/geniqup@cc0000/i2c@c84000/s2mpg01-id@66 ]; then
     owner=unbound
     [ "$(readlink -f "$addr/driver")" = /sys/bus/i2c/drivers/flame_abc_cold_id ] && owner=bound
   fi
 fi
 printf '%s %s %s\n' "$i" "$state" "$owner"
done
'''
def adapter_state(a):
 val=a.query(ADAPTER_QUERY)
 if not val:return None,"not_visible","unknown"
 if val in ("unknown","wrong-driver"):return None,val,"unknown"
 m=re.fullmatch(r"([0-9]{1,8}) (late-fifo|not-fifo) (absent|bound|unbound|foreign)",val)
 base.require(m is not None,"ambiguous native SE18/owner state; stop")
 return m[1],m[2],m[3]
def public_name(n):
 return bool(re.fullmatch(r"[A-Za-z0-9,/@#+_.:\-]{1,200}",n))
def mutable(n):
 return n=="/chosen" or n.startswith("/chosen/") or bool(re.fullmatch(r"/memory(?:@[^/]+)?(?:/.*)?",n))
def canon(d):
 return {n:{k:v.hex() for k,v in sorted(props.items())} for n,props in sorted(d.items()) if not mutable(n)}
def compare(ref,now):
 # Only the observed U-Boot-added root standard serial-number field is
 # reviewed as mutable. The compiled reference has no such field. Never
 # output its value or compute a reported fingerprint including it.
 base.require("serial-number" not in ref["/"],"unexpected root serial in reference")
 clean={n:dict(v) for n,v in now.items()}
 serial=clean.get("/",{}).pop("serial-number",None)
 valid_serial=serial is not None and bool(re.fullmatch(rb"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\x00",serial))
 r=canon(ref);a=canon(clean)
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
 if serial is not None:
  ac+=1;add=[["/","serial-number"]]+add
 raw_exact=r==a and serial is None
 approved=r==a and (serial is None or valid_serial)
 return {"exact":raw_exact,"approved_exact_after_root_serial_only":approved,
   "canonical_fingerprint":base.sha(json.dumps(a,sort_keys=True,separators=(",",":")).encode()),
   "fingerprint_scope":"canonical DT with root serial-number value excluded if present",
   "reviewed_root_serial":("absent" if serial is None else ("bounded NUL ASCII, value withheld" if valid_serial else "malformed, value withheld")),
   "added_property_count":ac,"added_known_path_property_names":add[:64],
   "changed_or_missing_property_count":cc,"changed_known_property_names":changed[:64],
   "unknown_added_node_count":len(set(a)-set(r)),"missing_reference_node_count":len(set(r)-set(a))}
def reference():
 blob=(P/"r16-airbrush-reference.dtb").read_bytes()
 base.require(base.sha(blob)==REFERENCE,"wrong R16 reference DT")
 d=base.parse_fdt(blob)
 base.require(d[OWNER]["compatible"]==b"google,flame-s2mpg01-cold-id\0" and
   d[OWNER]["status"]==b"disabled\0" and
   d[base.BUS]["google,flame-abc-late-id"]==b"" and
   "google,flame-abc-pio-only" not in d[base.BUS] and
   "google,abc-manual-id" not in d[base.PCIE] and
   all(d[x]["status"]==b"disabled\0" for x in (base.PCIE,base.PHY,base.PROFILE,"/soc@0/video-codec@aa00000")),
   "wrong R16 immutable late-only template DT")
 base.require(set(d[OWNER])=={"compatible","status","reg","pon-gpios","intb-gpios","ready-gpios","perst-gpios"},"unexpected late template property")
 return d
def note_digest(a):
 # adb exec-out can merge remote permission failure into binary stdout on
 # some transports. Require a readable exact device-side digest first;
 # report denial directly rather than parsing the error as ELF bytes.
 try:line=a.query("sha256sum /sys/kernel/notes")
 except base.Stop:raise base.Stop("cannot read /sys/kernel/notes; existing authorized adb root required, no automatic root")
 m=re.fullmatch(r"([0-9a-f]{64})\s+/sys/kernel/notes",line)
 base.require(m is not None,"unreadable kernel notes checksum; check adb root permission")
 return m[1]
def state(a,ref):
 epoch=a.epoch();rel=a.query("uname -r");target_notes=note_digest(a)
 notes=base.valid_notes(a.raw("head -c 65537 /sys/kernel/notes"))
 base.require(notes==target_notes,"kernel notes binary and device checksum differ")
 en=a.query("getenforce")
 try:
  dt=compare(ref,base.parse_fdt(a.raw("head -c 4194305 /sys/firmware/fdt")))
 except base.Stop:dt={"exact":False,"state":"unreadable"}
 adapter,kind,owner=adapter_state(a)
 gate=a.query("if [ -r "+GATE+"/result ] && [ -r "+GATE+"/preflight ] && [ -r "+GATE+"/pin_state ] && [ -w "+GATE+"/identify ]; then echo present; else echo unavailable; fi")
 base.require(gate in ("present","unavailable"),"unexpected late gate state")
 result="unavailable"
 if gate=="present":
  result=a.query("cat "+GATE+"/result")
  base.require(RESULT.fullmatch(result),"unexpected late-gate result")
 pci=a.query("if [ -d /sys/bus/pci/devices/0001:01:00.0 ]; then echo present; elif [ -r /sys/bus/pci/devices ] && [ -x /sys/bus/pci/devices ]; then echo not_enumerated; else echo unknown; fi")
 base.require(pci in ("present","not_enumerated"),"PCI evidence unknown")
 base.require(a.epoch()==epoch and note_digest(a)==notes,"boot/framework/notes changed")
 return epoch,adapter,{"kernel_release":rel,"kernel_notes_sha256":notes,"kernel_matches":rel==RELEASE and notes==NOTES,
  "selinux":en,"dt":dt,"native_se18":kind,"cold_i2c_owner":owner,
  "late_identity_gate":gate,"previous_result":result,"pci_endpoint":pci,
  "new_hardware_test":False}
def parse_pin_state(value):
 lines=value.splitlines()
 base.require(len(lines)==6 and PREFLIGHT.fullmatch(lines[0]),"unexpected R16 pin-state snapshot")
 out={"preflight":lines[0],"pads":{}}
 for name,line in zip(("pon","intb","perst","ready","fw"),lines[1:]):
  fields=("mux","oe","pull","drive","latch","sample") if name in ("pon","intb") else ("type","subtype","mode","vin","pull","dtest","source","drive","enable","status")
  pat=name+r" rc=("+ERR+r")"+"".join(" "+f+r"=([0-9]{1,3})" for f in fields)
  m=re.fullmatch(pat,line)
  base.require(m is not None,"malformed fixed pad record")
  p={"rc":int(m[1]),**dict(zip(fields,map(int,m.groups()[1:])))}
  base.require(-4095<=p["rc"]<=0 and all(0<=p[f]<=255 for f in fields),"pad record out of range")
  out["pads"][name]=p
 if lines[0]==PASS:
  # Match the reviewed native planners' *admissibility*, not assume stock
  # already configured. Detect contradictory host text before any physical
  # write; authoritative checks remain native and repeated by the kernel.
  p,i,r,t,f=(out["pads"][k] for k in ("pon","intb","ready","perst","fw"))
  base.require(all(x["rc"]==0 for x in (p,i,r,t,f)),"admissible plan with failed field read")
  base.require(p["mux"]==p["latch"]==p["sample"]==0 and p["oe"]<=1 and p["pull"]<=1 and p["drive"]<=7,"contradictory PON plan")
  base.require(i["mux"]==i["oe"]==0 and i["pull"]<=3 and i["drive"]<=7 and i["latch"]<=1 and i["sample"]<=1,"contradictory INTB plan")
  for n,x in (("READY",r),("PERST",t)):
   sources=1 if x["subtype"]==16 else 3 if x["subtype"]==19 else 2
   base.require(x["type"]==16 and 16<=x["subtype"]<=19 and x["vin"]<sources and x["mode"]<=1 and x["pull"]<=5 and x["dtest"]==x["source"]==0 and x["enable"]<=1 and x["status"]<=1 and (not x["enable"] or x["status"]==0),"contradictory "+n+" plan")
   if n=="READY":base.require(x["mode"]==0 and sources>1,"READY not safely input")
   else:base.require(x["drive"]&0x30==0 and x["drive"]&3!=0,"PERST unknown buffer/strength")
  base.require(f["type"]==16 and 16<=f["subtype"]<=19 and f["mode"]<=1 and f["dtest"]==f["source"]==0 and (not f["enable"] or f["status"]==0),"FW observation contradiction")
 return out
def compare_pin_state(a,b):
 def meaningful(x):
  r=json.loads(json.dumps(x,sort_keys=True))
  r["pads"]["intb"].pop("sample",None)
  for n in ("perst","ready","fw"):
   p=r["pads"][n]
   if not p.get("enable"):p.pop("status",None)
  return r
 return meaningful(a)==meaningful(b)
def marker_absent(p,what):
 try:p.lstat()
 except FileNotFoundError:return
 except OSError:raise base.Stop(what+" not verifiable")
 raise base.Stop(what+" already present; no retry")
def ready_for_new_action(a,epoch,adapter,result,active=False,expected_epoch=None):
 base.require(result["kernel_matches"] and result["selinux"]=="Enforcing","wrong kernel/security state")
 base.require(result["dt"].get("approved_exact_after_root_serial_only"),"runtime DT contains unreviewed difference")
 base.require(adapter is not None and result["native_se18"]=="late-fifo" and result["cold_i2c_owner"]=="absent" and result["late_identity_gate"]=="present" and result["pci_endpoint"]=="not_enumerated","late owner/adapter/PCI baseline not clean")
 base.require(result["previous_result"]==INITIAL,"one-shot already spent or previous state unresolved")
 base.require(a.query("id -u")=="0","root required for exact preflight; no automatic root")
 if active:base.require(expected_epoch==epoch,"missing/stale awake-orchestrator epoch")
 boot=epoch.split("/",1)[0];base.require(GUID.fullmatch(boot),"invalid boot epoch")
 q=("if ! [ -r /sys/module ] || ! [ -x /sys/module ]; then echo unknown; "
    "else state=clear; for m in flame_venus_gate venus_core venus_dec venus_enc; do "
    "if [ -e /sys/module/$m ] || [ -L /sys/module/$m ]; then state=busy; fi; done; echo $state; fi")
 base.require(a.query(q)=="clear","Venus active or module state unreadable")
 for n in ("R13","R14","R15","R16"):
  for folder in {P,P.parent/("Flame-"+n)}:
   marker_absent(folder/"VenusLogs"/("boot-"+boot+".gate-attempted"),"local Venus attempt marker")
  remote="/data/local/tmp/flame-venus-"+n.lower()+"-"+boot
  q="if ! [ -r /data/local/tmp ] || ! [ -x /data/local/tmp ]; then echo unknown; elif [ -e "+remote+" ] || [ -L "+remote+" ]; then echo busy; else echo clear; fi"
  base.require(a.query(q)=="clear","remote Venus attempt marker exists or unreadable")
 if active:marker_absent(MARKER_ROOT/("boot-"+boot+".identify-attempted"),"local Airbrush attempt marker")
 base.require(a.epoch()==epoch,"boot/framework changed")
def record_attempt(epoch):
 boot=epoch.split("/",1)[0];base.require(GUID.fullmatch(boot),"invalid boot")
 try:
  MARKER_ROOT.mkdir(exist_ok=True)
  md=MARKER_ROOT.lstat()
  base.require(stat.S_ISDIR(md.st_mode) and not MARKER_ROOT.is_symlink(),"unsafe local marker directory")
  marker=MARKER_ROOT/("boot-"+boot+".identify-attempted")
  fd=os.open(marker,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
  try:
   os.write(fd,b"Reviewed one-shot requested; do not delete to retry.\n");os.fsync(fd)
  finally:os.close(fd)
 except OSError:raise base.Stop("cannot create exclusive local Airbrush marker; no hardware action")
def require_live_guard(path,epoch):
 # The outer runner's independent actual passive guard is a separate live
 # observer. An earlier legitimate READY does not authorize a late PON if
 # it has since seen SSC/framework failure, cancellation or stale heartbeat.
 base.require(path is not None,"active identity requires live outer guard-status path")
 try:
  p=Path(path).resolve(strict=True);top=GUARD_LOG_ROOT.resolve(strict=True)
  rel=p.relative_to(top)
  base.require(len(rel.parts)==3 and
   re.fullmatch(r"R16-Joint-Awake-[0-9]{8}-[0-9]{6}-[a-f0-9]{6}",rel.parts[0]) and
   rel.parts[1:]==("sensor-guard","guard-status.json"),"guard status outside exact current-run path")
  base.require(p.is_file() and not Path(path).is_symlink(),"invalid live guard status file")
  for n in ("guard-cancel.json","guard-complete.json"):
   marker_absent(p.parent/n,"outer guard cancellation/completion marker")
  with p.open("rb") as f:raw=f.read(8193)
  base.require(2<=len(raw)<=8192,"invalid live guard status length")
  g=json.loads(raw)
  boot,pid,ticks=epoch.split("/")
  t=g.get("host_epoch_ms");observed=g.get("active_observed_ms")
  age=time.time_ns()//1000000-t if type(t) is int else -1
  server=g.get("system_server");plan=g.get("plan_mode");stages=g.get("planned_stages")
  base.require(g.get("state")=="READY" and g.get("reason")=="" and 0<=age<=15000 and
   g.get("boot")==boot and g.get("release")==RELEASE and g.get("uid")=="0" and
   g.get("slot") in ("b","_b") and isinstance(server,dict) and server.get("pid")==pid and
   type(server.get("start_ticks")) is int and server["start_ticks"]==int(ticks) and
   g.get("table_sha256")=="e13bbd34dc14c6645b3168eb2a170f3b7c5a5843bc98d6e8774531c8d81a3cd4" and
   g.get("window_complete") is True and type(observed) is int and observed>=420000 and
   g.get("sleep_pause_nonce") in (None,"") and g.get("accepted_stages")==["before-airbrush"] and
   plan in ("SA","SAD","SADE","SADP","SADEP") and isinstance(stages,list) and
   stages[:2]==["before-airbrush","after-airbrush"] and
   g.get("plan_bound") is ("E" not in plan) and g.get("encoder_mask_bound") is False and
   type(g.get("encoder_raw")) is int and g["encoder_raw"]==0 and
   type(g.get("encoder_admitted")) is int and g["encoder_admitted"]==0,
   "outer actual awake/SSC guard is stopped, stale, uncompleted or wrong stage/epoch")
 except (OSError,ValueError,TypeError,AttributeError,KeyError):
  raise base.Stop("cannot validate fresh outer awake/SSC guard; stop")
def identify_command(epoch):
 # The final request must be guarded in the actual device shell. If a
 # transport reconnect crosses a reboot between host checks and this
 # invocation, that shell cannot spend a new boot's authorization.
 m=re.fullmatch(r"([0-9a-f-]{36})/([1-9][0-9]{0,9})/([1-9][0-9]{0,19})",epoch)
 base.require(m is not None and GUID.fullmatch(m[1]),"invalid actual dispatch epoch")
 boot,pid,ticks=m.groups()
 def eq(expr,expected):return 'test "$('+expr+')" = '+expected
 identity=[eq('cat /proc/sys/kernel/random/boot_id',boot),
           eq('pidof system_server',pid),
           eq("awk '{print $22}' /proc/"+pid+"/stat",ticks)]
 steps=identity+[eq('id -u','0'),eq('getenforce','Enforcing'),
                 eq('uname -r',RELEASE),eq("sha256sum /sys/kernel/notes | awk '{print $1}'",NOTES),
                 eq('getprop ro.product.device','flame'),
                 eq('getprop ro.hardware','sm8150'),
                 '('+eq('getprop ro.boot.slot_suffix','_b')+' || '+eq('getprop ro.boot.slot_suffix','b')+')',
                 eq('getprop sys.boot_completed','1'),
                 'power=$(dumpsys -t 4 power)',
                 'window=$(dumpsys -t 4 window policy)',
                 eq("""printf '%s\n' "$power" | grep -E '^[[:space:]]*mWakefulness(Raw)?=(Awake|Asleep|Dozing|Dreaming)[[:space:]]*$' | sed 's/.*=//' | sort -u""",'Awake'),
                 eq("""printf '%s\n' "$power" | grep -E '^[[:space:]]*mWakefulnessChanging=(true|false)[[:space:]]*$' | sed 's/.*=//' | sort -u""",'false'),
                 eq("""printf '%s\n' "$window" | grep -E '^[[:space:]]*inputRestricted=(true|false)[[:space:]]*$' | sed 's/.*=//' | sort -u""",'false'),
                 eq('cat '+GATE+'/result',"'"+INITIAL+"'"),
                 'test ! -e /sys/module/flame_venus_gate',
                 'test ! -e /sys/module/venus_core',
                 'test ! -e /sys/module/venus_dec',
                 'test ! -e /sys/module/venus_enc']+identity
 # Exactly one native request, never a shell-side retry or marker reset.
 steps+=['printf identify-cold-once > '+GATE+'/identify']
 return ' && '.join(steps)
def report(a,preflight=False,identify=False,expected_epoch=None,guard_status=None):
 ref=reference();a.devices();base.require(a.query("getprop ro.product.device")=="flame","not Pixel 4")
 epoch,adapter,result=state(a,ref)
 if not (preflight or identify):return result
 try:
  ready_for_new_action(a,epoch,adapter,result,identify,expected_epoch)
  if identify:require_live_guard(guard_status,epoch)
  pins=parse_pin_state(a.query("cat "+GATE+"/pin_state"))
  result["preflight"]=pins["preflight"];result["pin_state"]=pins["pads"]
  base.require(a.epoch()==epoch,"boot/framework changed while reading pin snapshot")
 except base.Stop as e:
  result["identity_admission"]="STOP: "+str(e);result["stopped_before_pon"]=True
  return result
 if not identify or pins["preflight"]!=PASS:
  result["identity_admission"]="read-only plan; no physical power/owner request"
  if identify:result["stopped_before_pon"]=True
  return result
 try:
  e2,a2,r2=state(a,ref)
  base.require((e2,a2)==(epoch,adapter),"boot/adapter changed")
  ready_for_new_action(a,epoch,adapter,r2,True,expected_epoch)
  p2=parse_pin_state(a.query("cat "+GATE+"/pin_state"))
  base.require(p2["preflight"]==PASS and compare_pin_state(pins,p2),"native cold plan changed between snapshots; stop")
  base.require(a.epoch()==epoch and note_digest(a)==NOTES,"boot/framework/notes changed after plan")
  require_live_guard(guard_status,epoch)
  record_attempt(epoch)
  # Marker is irreversible for this boot. Recheck the real device after
  # the host filesystem operation: never let an intervening reboot link
  # this old boot's authorization to a new boot's one-shot.
  base.require(a.epoch()==epoch and note_digest(a)==NOTES,
               "boot/framework/notes changed after attempt marker; stop")
  # Last host-side operation before the same-shell actual dispatch.
  require_live_guard(guard_status,epoch)
 except base.Stop as e:
  result["identity_admission"]="STOP: "+str(e);result["stopped_before_pon"]=True
  return result
 result["identity_admission"]="explicit one-shot requested; kernel must verify actual state"
 result["new_hardware_test_requested"]=True
 try:
  a.run("-s",a.serial,"shell",identify_command(epoch),timeout=45)
  result["write_returned_success"]=True
 except base.Stop:
  result["write_returned_success"]=False
 # Only actual kernel result + exact restored missing client + retained
 # same boot/reference qualifies identity. Marker remains for uncertain exit.
 try:
  e3,a3,r3=state(a,ref)
  base.require((e3,a3)==(epoch,adapter) and r3["kernel_matches"] and r3["selinux"]=="Enforcing" and r3["dt"].get("approved_exact_after_root_serial_only") and r3["native_se18"]=="late-fifo" and r3["pci_endpoint"]=="not_enumerated","post-attempt identity/DT/PCI changed")
  outcome=r3["previous_result"];result["actual_identity_result"]=outcome
  result["post_owner"]=r3["cold_i2c_owner"]
  if outcome.startswith("quarantined "):
   result["venussafety"]="quarantined; no Venus"
  elif r3["cold_i2c_owner"]!="absent" or outcome in (INITIAL,"unavailable"):
   result["venussafety"]="unknown; stop"
  elif outcome.startswith("pmic-revision-observed "):
   result["new_hardware_test"]=True
   result["venussafety"]="actual PMIC ID cold-restored; client destroyed; kernel gate still rechecks"
  else:
   result["venussafety"]="no reported quarantine after verified teardown; not qualified for joint activation"
 except base.Stop:
  result["actual_identity_result"]="unknown; stop; no retry"
  result["venussafety"]="unknown; stop"
 return result
def main(argv=None):
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument("--serial");p.add_argument("--preflight",action="store_true")
 p.add_argument("--identify",action="store_true");p.add_argument("--reviewed-cold",action="store_true")
 p.add_argument("--expected-epoch",help="exact fresh awake-orchestrator boot UUID / system_server PID / start ticks")
 p.add_argument("--guard-status",type=Path,help="exact live outer runner sensor-guard/guard-status.json")
 n=p.parse_args(argv)
 try:
  base.require(n.serial is None or base.SERIAL.fullmatch(n.serial),"invalid serial")
  base.require(n.identify==n.reviewed_cold,"physical one-shot requires both --identify and --reviewed-cold")
  base.require(not n.identify or (n.expected_epoch and re.fullmatch(r"[0-9a-f-]{36}/[1-9][0-9]*/[1-9][0-9]*",n.expected_epoch)),"physical one-shot needs exact awake-orchestrator epoch")
  base.require(not n.identify or n.guard_status is not None,"physical one-shot needs live outer awake guard")
  r=report(base.Adb(base.locate_adb(),n.serial),n.preflight,n.identify,n.expected_epoch,n.guard_status)
  print(json.dumps(r,sort_keys=True,indent=2))
  return 2 if r.get("stopped_before_pon") or (n.identify and not r.get("new_hardware_test")) else 0
 except (base.Stop,OSError,ValueError) as e:
  print("STOP: "+str(e),file=sys.stderr);return 2
if __name__=="__main__":sys.exit(main())
