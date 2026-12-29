"""Run once with a clean AutoTone host directory and the R22f observer as arguments."""
import sys
from pathlib import Path
root=Path(sys.argv[1])
def observer(s):
    return next(x for x in s.splitlines() if 'match($0, /(Flame normal Cirrus' in x)
for name in ['Test-Auto.ps1','Prepare-PersistReadOnly-R21.ps1','02-Auto.cmd','使用说明.txt']:
    p=root/name
    enc='utf-8' if name.endswith('cmd') else 'utf-8-sig'
    s=p.read_text(encoding=enc)
    if name.endswith('ps1'):
        assert 'a8edc03c4aba68da574172843fcbf49fb559ca50089d97a1b6723fd86a80d8e5' in s
        old="'unroot') -Seconds 20 -Required"
        assert s.count(old)==1
        s=s.replace(old,"'unroot') -Seconds 20").replace("'unroot') -Seconds 20)","'unroot') -Seconds 20)\n            Start-Sleep -Milliseconds 1500")
    if name=='Test-Auto.ps1':
        line=observer(Path(sys.argv[2]).read_text())
        token=r'ADM OPEN\/MATRIX\/PP ACK fe=[0-9]+ session=[0-9]+ app=(69936|69940)'
        assert line.count(token+'|')==1
        s=s.replace(observer(s),line.replace(token,token+' rx=(513|514)'))
        i=s.index('$PstoreMetadata =')
        s=s[:i]+s[s.index("\n'@",i)+3:]
        s='\n'.join(l for l in s.split('\n') if '$PstoreMetadata' not in l)
        assert s.count('\n    Install-Tone\n')==1
        s=s.replace('\n    Install-Tone\n',"""
    [void](Phone 'R22g protected card requires PCM42 and both calibration nodes' 'test -c /dev/msm_audio_cal && test -c /dev/msm_cirrus_playback && grep -q "^00-42:" /proc/asound/pcm' 8 -Required)
    Mark 'R22g_PROTECTED_CARD_PRESENT=1'
    Install-Tone
""")
        s=s.replace('Flame-R21-NormalAudio-', 'Flame-R22g-NormalAudio-')
    s=s.replace('R21 CalFix','R22g').replace('内核与 CalFix 相同','本版更新内核中声卡的注册时序')
    p.write_bytes(s.replace('\n','\r\n').encode(enc))
