from pathlib import Path
import sys,shutil
here=Path(__file__).parent
base,out=map(Path,sys.argv[1:])
def save(n,s):
 (out/n).write_bytes(s.replace('\n','\r\n').encode('ascii' if n.endswith('.cmd') else 'utf-8-sig'))
for f in ['Boot-Sound.cmd','Start-Sound.ps1','使用说明.txt']:
 save(f,(here/f).read_text())
shutil.copyfile(base/'Prepare-PersistReadOnly-R21.ps1',out/'Prepare-PersistReadOnly-R21.ps1')
p=(base/'kit/Probe.ps1').read_text(encoding='utf-8-sig')
p=p[:p.index("Write-Host 'V29 R11 RAM")] + """Write-Host 'R22h RAM boot'
Read-Fastboot "-s $loader boot 2-ram.img" 45
exit 0
"""
assert p.count(' boot 2-ram.img')==1
(out/'kit').mkdir(exist_ok=True)
save('kit/Probe.ps1',p)
s=(base/'Test-Auto.ps1').read_text(encoding='utf-8-sig')
def block(a,b,x=''):
 global s
 i=s.index(a);j=s.index(b,i+len(a));s=s[:i]+x+s[j:]
block('    [ValidateRange(10,180)]','    [switch]$StartNormalHal')
block('$script:toneInstalled=$false','function Snapshot')
block('    Install-Tone','    Start-Live')
block('    if ($StartNormalHal) {Start-NormalHalOnce}', '    Same-Phone\n    R21-CheckFreshServices\n    Snapshot',"""    if (!$Root -or !$StartNormalHal) {throw 'Explicit HAL startup required.'}
    Start-NormalHalOnce
    if (!$script:halStarted) {throw 'HAL not started.'}
    Wait-NormalRegistration
    $current=R21-CompleteSafe -Boundary
    R21-AssertSingleCore ($current.Substring($script:armOffset))
    if (Has-ObservedFault $current) {throw 'Protection fault.'}
""")
block("    Mark 'PASSIVE_OBSERVATION_COMPLETE:",'\n} catch {',"    Mark 'R22H_INIT_READY=1 playback untested'")
block('    if ($ObservePlayback','    if ($script:attempted)')
block('    if ($script:toneInstalled)','    try {Stop-NativeLive}')
block('    try {Show-ToneResult}',"    Write-Host ('本地报告")
s=s.replace('Flame-R22g1-NormalAudio','Flame-R22h-Init').replace('R22g protected','R22h protected').replace('R22g_PROTECTED','R22h_PROTECTED')
s=s.replace('Flame Native playback (route io=', 'Flame Native playback (open io=-?[0-9]+ dev=(0|0x[0-9a-fA-F]+) flags=(0|0x[0-9a-fA-F]+)( usecase=-?[0-9]+)? ret=-?[0-9]+|route io=')
assert not any(x in s for x in ('Read-Host','Tone','audiocheck','ObservePlayback','ObserveSeconds'))
save('Enable-Sound.ps1',s)
