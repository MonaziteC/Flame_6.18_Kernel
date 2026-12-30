#!/usr/bin/env python3
"""Synthetic negative fixtures, no image access or device operation."""
from importlib.machinery import SourceFileLoader
from pathlib import Path
p=Path(__file__).resolve().parent
r=SourceFileLoader('retarget',str(p/'retarget-flame-slpi-genfs.py')).load_module()
def test(ok,msg):
    assert ok,msg
    print('PASS',msg)
def rule(d,verb,perms):
    return '(%s %s sysfs_ssr (file (%s)))' % (verb,d,' '.join(sorted(perms)))
rows=[r.line(path,'sysfs_ssr') for path in r.LEAVES]
other=r.line('/devices/platform/soc/8300000.remoteproc/remoteproc','sysfs_ssr')
unrelated=r.line('/devices/platform/soc@0/gpu-other','sysfs_ssr')
base='\n'.join(rows+[other,unrelated]+[rule(d,'allow',ps) for d,ps in r.OLD_ALLOW.items()]+[rule(d,'dontaudit',ps) for d,ps in r.OLD_DONTAUDIT.items()])+'\n'
out=r.retarget(base)
test(out.count(other)==1 and out.count(unrelated)==1,'unrelated DSP and other SoC paths unchanged')
test(sum(out.count(r.line(path,label)) for path,label in r.LEAVES.items())==2,'exact canonical genfs label replacement')
test(len(out.splitlines())==len(base.splitlines()),'no new/removed base rows')
def reject(data,reason):
    try:r.retarget(data)
    except ValueError: test(True,reason);return
    raise AssertionError(reason+' unexpectedly allowed')
reject(base.replace(rows[0]+'\n',''), 'missing leaf rejected')
reject(base+rows[0]+'\n', 'duplicate leaf rejected')
reject(base.replace(rows[1],rows[1].replace('sysfs_ssr','generic_type')), 'wrong old leaf label rejected')
reject(base+rows[0].replace('/soc/','/soc@0/')+'\n', 'wrong soc@0 candidate rejected')
reject(base+r.line(r.MARKER,'sysfs_ssr')+'\n', 'preexisting marker rejected')
reject(out, 'double application rejected')
reject(base+'(allow unknown_domain sysfs_ssr (file (read open)))\n', 'changed old reader access requires re-audit')
reject(base+'(dontaudit unknown_domain sysfs_ssr (file (read)))\n', 'changed old dontaudit requires re-audit')
reject(base.replace('vendor_flame_audio_verify sysfs_ssr (file (getattr open read))','vendor_flame_audio_verify sysfs_ssr (file (getattr open read write))'), 'unexpected verifier write rejected')
ssc=(p/'ssc-gate-early-base.cil').read_text()
gate=(p/'early-gate.cil').read_text()
neg=(p/'early-negative.cil').read_text()
test(not any(path in ssc for path in r.LEAVES),'no duplicate leaf declarations in appended fragment')
test(gate.count(r.line(r.MARKER,'vendor_flame_slpi_manual_marker'))==1,'one canonical independent marker')
test(''.join((ssc,gate)).count('/devices/platform/soc@0/5c00000.remoteproc/')==0,'no wrong sysfs alias')
test('(allow vendor_flame_existing_ssr_readers vendor_flame_slpi_gate_leaves (file (ioctl read getattr lock map open watch watch_reads)))' in ssc,'existing reader AV only two real leaves')
test('(allow vendor_flame_audio_verify vendor_flame_slpi_gate_leaves (file (getattr read open)))' in ssc,'audio verifier preserved exactly')
test('(neverallow vendor_flame_existing_ssr_readers vendor_flame_slpi_manual_marker' in neg and '(neverallow vendor_flame_audio_verify vendor_flame_slpi_manual_marker' in neg,'marker specialized readers not inherited by copied grants')
print('Source-only canonical replacement fixtures PASS')
