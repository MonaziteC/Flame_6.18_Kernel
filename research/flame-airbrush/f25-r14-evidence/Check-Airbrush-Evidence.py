#!/usr/bin/env python3
"""Flame R13: read-only evidence; no reset, debugfs, pin access or bus traffic."""
import argparse
from pathlib import Path
import json
import re
import sys
import r13_evidence_base as r13

BASE = Path(__file__).resolve().parent
REF_SHA = "1a199c2b36a3fea4af358d6ab7a462d26e3fd1b2e87a8141ff32f607899cff66"
KERNEL_NOTES = "7c87048ec0dd76e991214297b8edc3863bef2a67eae7594275f8c0d6b3d96f39"
RELEASE = "6.18.39-4k-g3dd93d5f1d92-dirty-f25-r13-joint"
REF_GATE = "08a8bcfafc2a5efbaa7869a9c992bbbb22d0170f8720b4d64defd5e3a6669b8e"
BUS = r13.BUS
PON_READY = (r13.PCIE, r13.PHY, r13.PROFILE, BUS, r13.PM, r13.TLMM, r13.CAMERA)

# SYS is variable only in offline fixtures; never constructed from CLI input.
TOPO = r'''
droot="$S/firmware/devicetree/base"
snapshot_bus=unavailable
if [ -r "$S/bus/i2c/devices" ] && [ -x "$S/bus/i2c/devices" ]; then snapshot_bus=visible; fi
printf 'i2c_bus|%s\n' "$snapshot_bus"
for p in "$S"/bus/i2c/devices/i2c-*; do
  [ -d "$p" ] && [ -L "$p/of_node" ] || continue
  node=$(readlink -f "$p/of_node") || continue
  [ "$node" = "$droot/soc@0/geniqup@cc0000/i2c@c84000" ] || continue
  id=${p##*/i2c-}
  case "$id" in ''|*[!0-9]*) printf 'adapter|invalid|unknown|unknown|unknown\n'; continue;; esac
  dev=$(readlink -f "$p") || { printf 'adapter|%s|unknown|unknown|unknown\n' "$id"; continue; }
  ctl=${dev%/*}
  of=$(readlink -f "$ctl/of_node"); bus=$(readlink -f "$ctl/subsystem")
  d=$(readlink -f "$ctl/driver"); name=$(cat "$p/name" 2>/dev/null) || name=
  kind=unresolved
  if [ -L "$ctl/of_node" ] && [ "$of" = "$node" ] && [ -L "$ctl/subsystem" ] && [ "$bus" = "$S/bus/platform" ]; then
    if [ -L "$ctl/driver" ] && [ -d "$ctl/driver" ]; then
      if [ "$d" = "$S/bus/platform/drivers/geni_i2c" ]; then kind=geni_i2c; else kind=other_platform_driver; fi
    elif [ -r "$ctl" ] && [ -x "$ctl" ]; then kind=no_visible_driver; fi
  fi
  match=no; [ "$name" = "Geni-I2C" ] && match=yes
  owner=not_visible; [ -e "$S/bus/i2c/devices/$id-0066" ] && owner=registered
  printf 'adapter|%s|%s|%s|%s\n' "$id" "$kind" "$match" "$owner"
done
# gpiochip parent arrangement may vary. Look only for exact OF ancestor,
# report registration/binding, never claim pin mux or sampled voltage.
for g in "$S"/bus/gpio/devices/gpiochip*; do
  [ -d "$g" ] || continue
  dev=$(readlink -f "$g") || continue
  levels=0
  while [ "$levels" -lt 4 ] && [ "$dev" != "$S" ] && [ "$dev" != "/" ]; do
    if [ -L "$dev/of_node" ]; then
      n=$(readlink -f "$dev/of_node")
      case "$n" in
        "$droot/soc@0/pinctrl@3100000") role=pon_tlmm;;
        "$droot/soc@0/spmi@c440000/pmic@4/gpio@c000") role=ready_pmic;;
        *) role=;;
      esac
      if [ -n "$role" ] && [ -L "$dev/driver" ] && [ -d "$dev/driver" ]; then
        printf 'gpio|%s|provider_bound\n' "$role"
        break
      fi
    fi
    levels=$((levels+1)); dev=${dev%/*}
  done
done
bus="$S/bus/pci/devices"; pci="$bus/0001:01:00.0"
if [ -d "$pci" ]; then
  if v=$(cat "$pci/vendor" 2>/dev/null) && p=$(cat "$pci/device" 2>/dev/null); then
    printf 'pci|visible|%s|%s\n' "$v" "$p"
  else printf 'pci|ids_unreadable\n'; fi
elif [ -r "$bus" ] && [ -x "$bus" ]; then printf 'pci|not_enumerated\n'
else printf 'pci|bus_unreadable\n'; fi
'''
ENUM = {
    'driver': {'unresolved', 'geni_i2c', 'other_platform_driver', 'no_visible_driver', 'unknown'},
    'name': {'yes','no','unknown'}, 'client': {'registered','not_visible','unknown'}
}

def topo(text):
    adapters=[]; providers={}; bus=None; ep=None
    for line in text.splitlines():
        fields=line.split('|')
        if fields[:1]==['i2c_bus'] and len(fields)==2 and fields[1] in ('visible','unavailable') and bus is None:
            bus=fields[1]
        elif fields[:1]==['adapter'] and len(fields)==5 and (re.fullmatch(r'[0-9]{1,8}',fields[1]) or fields[1]=='invalid'):
            _,nr,driver,name,client=fields
            r13.require(driver in ENUM['driver'] and name in ENUM['name'] and client in ENUM['client'],'invalid controller record')
            adapters.append({'number':nr,'parent_driver':driver,'geni_name_matches':name,'i2c_0x66_client':client})
        elif fields[:1]==['gpio'] and len(fields)==3 and fields[1] in ('pon_tlmm','ready_pmic') and fields[2]=='provider_bound':
            providers[fields[1]]=providers.get(fields[1],0)+1
        elif fields[:1]==['pci'] and len(fields)==2 and fields[1] in ('ids_unreadable','not_enumerated','bus_unreadable') and ep is None:
            ep={'state':fields[1]}
        elif fields[:2]==['pci','visible'] and len(fields)==4 and all(re.fullmatch(r'0x[0-9a-fA-F]{4}',x) for x in fields[2:]) and ep is None:
            vid,did=[x.lower() for x in fields[2:]]
            ep={'state':'airbrush_id_enumerated' if (vid,did)==('0x1ae0','0xabcd') else 'other_pci_id','vendor':vid,'device':did}
        else: raise r13.Stop('unexpected topology record')
    r13.require(bus is not None and ep is not None,'incomplete topology evidence')
    result='not_visible' if bus=='visible' else 'i2c_bus_unavailable'
    if len(adapters)>1: result='ambiguous'
    if len(adapters)==1:
        result=adapters[0]['parent_driver']
        if result=='geni_i2c' and adapters[0]['geni_name_matches']!='yes': result='inconsistent_name'
    return {'controller':result,'matches':adapters,
            'gpio_provider_observations':dict((k,providers.get(k,0)) for k in ('pon_tlmm','ready_pmic')),
            'endpoint_0001_01_00_0':ep}

def mutable(n):
    return n=='/chosen' or n.startswith('/chosen/') or bool(re.fullmatch(r'/memory(?:@[^/]+)?(?:/.*)?',n))

def safe_name(n):
    return bool(re.fullmatch(r'[A-Za-z0-9,/@#+_.:\-]{1,256}',n))

def dt_diff(ref,live):
    # For an unknown target never disclose its node/property names or values.
    # Only keys already in the public reference are named. Missing node, masks,
    # extra nodes/properties are always counted even if names cannot be shown.
    ref={k:v for k,v in ref.items() if not mutable(k)}
    live={k:v for k,v in live.items() if not mutable(k)}
    common=set(ref)&set(live)
    keys=[]; missing_nodes=[]; additions=0; changed=0
    for n in sorted(common):
        additions+=len(set(live[n])-set(ref[n]))
        for k in sorted(ref[n]):
            if k not in live[n] or ref[n][k]!=live[n][k]:
                changed+=1
                if safe_name(n) and safe_name(k):
                    # Preserve requested paths at the front if output is bounded.
                    keys.append((not any(n==p or n.startswith(p+'/') for p in PON_READY),n,k,'absent' if k not in live[n] else 'changed'))
    for n in sorted(set(ref)-set(live)):
        if safe_name(n): missing_nodes.append(n)
    return {'changed_or_missing_reference_property_count':changed,
            'reference_property_examples':[x[1:] for x in sorted(keys)[:64]],
            'added_property_count_at_shared_nodes':additions,
            'missing_reference_nodes':len(set(ref)-set(live)), 'missing_reference_node_examples':missing_nodes[:24],
            'added_unknown_nodes':len(set(live)-set(ref))}

def read_dt(a):
    ref=(BASE/'r13-reference.dtb').read_bytes()
    r13.require(r13.sha(ref)==REF_SHA and r13.dt_gate(ref)==REF_GATE,'bundled R13 reference mismatch')
    try: live=a.raw('head -c 4194305 /sys/firmware/fdt')
    except r13.Stop: return {'state':'unreadable','r13_match':False}
    try: t=r13.parse_fdt(live)
    except r13.Stop: return {'state':'invalid_or_inaccessible','r13_match':False}
    try: gate=r13.dt_gate(live)
    except r13.Stop: gate=None
    return {'state':'compared','r13_match':gate==REF_GATE,'prior_gate_sha256':gate,'reference_gate_sha256':REF_GATE,
            'structural_diff':dt_diff(r13.parse_fdt(ref),t)}

def read_state(a):
    t=topo(a.query('S=/sys; '+TOPO))
    out=a.query('p=/sys/bus/pci/drivers/flame_abc/pmic_result; if [ -r "$p" ]; then cat "$p"; else echo unavailable; fi')
    r13.require(out=='unavailable' or r13.RESULT.fullmatch(out),'invalid cached PMIC result')
    return t,out

def guard_v(a,epoch,base=BASE):
    # Refuse overlap/evidence from a boot already used for a Venus attempt.
    # This is a start/end observation, not a lock against a concurrent launcher.
    boot=epoch.split('/',1)[0]
    r13.require(r13.UUID.fullmatch(boot),'invalid boot ID for attempt isolation')
    h=base/'VenusLogs'/('boot-'+boot+'.gate-attempted')
    try:
        h.lstat()
    except FileNotFoundError:
        pass
    except OSError:
        raise r13.Stop('cannot verify local Venus marker')
    else:
        raise r13.Stop('local Venus attempt marker present for this boot; no Airbrush observation')
    cmd=('if ! [ -r /data/local/tmp ] || ! [ -x /data/local/tmp ] || '
         '! [ -r /sys/module ] || ! [ -x /sys/module ]; then echo unknown; '
         'elif [ -e /data/local/tmp/flame-venus-r13-'+boot+' ] || '
         '[ -L /data/local/tmp/flame-venus-r13-'+boot+' ]; then echo marker; '
         'else state=clear; for m in flame_venus_gate venus_core venus_dec venus_enc; do '
         'if [ -e "/sys/module/$m" ] || [ -L "/sys/module/$m" ]; then state=module; break; fi; '
         'done; echo "$state"; fi')
    state=a.query(cmd)
    if state=='marker': raise r13.Stop('remote Venus attempt marker present for this boot; no Airbrush observation')
    if state=='module': raise r13.Stop('Venus gate/core/decoder/encoder already loaded; no Airbrush observation')
    r13.require(state=='clear','cannot verify remote Venus marker/module state')

def report(a):
    a.devices()
    r13.require(a.query('getprop ro.product.device')=='flame','not Pixel 4 flame')
    epoch=a.epoch()
    guard_v(a,epoch)
    release=a.query('uname -r')
    r13.require(r13.RELEASE.fullmatch(release),'invalid kernel release')
    try: notes=r13.valid_notes(a.raw('head -c 65537 /sys/kernel/notes'))
    except r13.Stop: notes='unavailable'
    before,cached=read_state(a)
    dt=read_dt(a)
    after,cached2=read_state(a)
    guard_v(a,epoch)
    r13.require(a.epoch()==epoch and before==after and cached==cached2,'topology/boot changed; no stable evidence')
    endpoint=after['endpoint_0001_01_00_0']['state']
    return {'scope':'passive airbrush evidence, not a physical test or permission to activate',
            'r13_kernel_identity':release==RELEASE and notes==KERNEL_NOTES,
            'kernel_release':release,'kernel_notes_sha256':notes,'dt':dt,'topology':after,
            'previous_pmic_readback':cached, 'new_pmic_measurement':False,'electrical_state':'not_measured',
            'hardware_identity':'matching PCI vendor/device in kernel enumeration' if endpoint=='airbrush_id_enumerated' else 'Airbrush PCI identity not established',
            'functionality':'not tested; no PMIC/PON/PCI actions or bus transfers requested'}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--serial')
    ns=p.parse_args(argv)
    try:
        r13.require(ns.serial is None or r13.SERIAL.fullmatch(ns.serial),'invalid serial')
        r=report(r13.Adb(r13.locate_adb(),ns.serial))
        print(json.dumps(r,indent=2,sort_keys=True))
        # A completed observation is not a pass for any physical action.
        return 0
    except (OSError, r13.Stop, ValueError) as e:
        print('STOP: '+str(e),file=sys.stderr)
        return 2
if __name__=='__main__': sys.exit(main())
