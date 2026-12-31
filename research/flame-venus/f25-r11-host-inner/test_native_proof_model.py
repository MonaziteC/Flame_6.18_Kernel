#!/usr/bin/env python3
"""Portable mirror of the exact PowerShell regexes; not a PS execution/device test."""
import re,sys
from pathlib import Path
src=Path(__file__).with_name('Probe-Venus.ps1').read_text()
def pattern(n): return re.compile(re.search(r"\$"+n+r"='([^']+)'",src).group(1))
serious, release, end = [pattern(n) for n in ('serious','releaseError','endPattern')]
row=re.compile(r'^\s*(?:<\d+>)?\[\s*(\d+\.\d+)\]\s+(.*)$')
def proof(text,anchor):
 alerts=set();ends=set();observed=False
 for line in text.splitlines():
  m=row.match(line)
  if not m or float(m[1])<anchor: continue
  observed=True
  if end.fullmatch(m[2]):ends.add(line)
  if release.match(m[2]) or serious.search(line):alerts.add(line)
 return observed,len(ends),len(alerts)
prefix='qcom-venus aa00000.video-codec: SM8150 '
old='[  90.000000] '+prefix+'decoder release status=-5'
good='[  101.100000] '+prefix+'decoder release outcome=END status=0'
base='\n'.join((old,good,good))
assert proof(base,100)==(True,1,0)
for err in ('decoder release status=-5','decoder release failed phase=STOP ret=-110 first=-110 state=4 sys_error=1','decoder release outcome=END status=-5','decoder release outcome=ABORT status=-5','decoder release outcome=PAS_STOPPED status=-5','decoder release outcome=QUARANTINED status=-5','actual PAS stop ret=0; DMA ownership revoked','HFI session wait failed pkt=0x123 arg=0x0 state=5 reply=0x5 timeout=1 ret=-110','retaining 4 MMAP buffers (1048576 bytes)','malformed sequence event subtype=0x1 size=32'):
 assert proof(base+'\n[ 102.000000] '+prefix+err,100)==(True,1,1),err
assert proof(base+'\n[ 103.000000] '+prefix+'decoder release outcome=END status=0',100)==(True,2,0)
assert proof(good+'\n[ 105.000000] other current line',104)==(True,0,0)
assert proof(base+'\n[ 102.100000] arm-smmu: context fault',100)==(True,1,1)
for x in sys.argv[1:]:
 text=Path(x).read_text();o,n,a=proof(text,587.0)
 assert o and n==0 and a>=2,(o,n,a)
 print('Actual old release negative fixture rejected: no END, distinct alerts',a)
assert 'firmware_release_verified=$releaseVerified' in src and '$strict -and $releaseVerified' in src
assert '246c2208a0c1f9a999a7b4ba5ebd7fbcf7b17ccb3e90243ccc9729405f3c2e1e' in src
print('PASS exact regex model, duplicate/stale END and failures rejected. Not Windows runtime or hardware.')
