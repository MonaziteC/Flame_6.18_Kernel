import sys,hashlib,shutil
from pathlib import Path
src=Path(__file__).resolve().parent
root=Path(sys.argv[1])
p=root/'Test-Auto.ps1'
s=p.read_text(encoding='utf-8-sig')
digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
apk=root/'FlameTone.apk'
old=digest(apk)
assert old in s and 'Confirm-ToneLevels' not in s
shutil.copyfile(src.parent/'FlameTone.apk',apk)
s=s.replace(old,digest(apk)).replace('begin|volume|max|state','begin|volume|max|ring|ringMax|state')
s=s.replace('function Install-Tone {',(src/'preflight.ps1').read_text()+'function Install-Tone {')
s=s.replace('    Install-Tone\n    Start-Live','    Install-Tone\n    Confirm-ToneLevels\n    Start-Live')
assert s.index('    Confirm-ToneLevels\n')<s.index('    if ($StartNormalHal) {Start-NormalHalOnce}')
s=s.replace('Flame-R22g-NormalAudio','Flame-R22g1-NormalAudio')
p.write_bytes(s.replace('\n','\r\n').encode('utf-8-sig'))
p=root/'使用说明.txt'
s=p.read_text(encoding='utf-8-sig').replace('R22g 自动试音','R22g1 自动试音').replace('本版更新内核中声卡的注册时序','沿用 R22g 内核，新增音量预检').replace('4. 不用点播放。','4. 先看手机上的预检界面，在 90 秒内通过音量面板调好媒体和铃声，建议各一格。通过后保持解锁，勿再调整。不用点播放。')
p.write_bytes(s.replace('\n','\r\n').encode('utf-8-sig'))
