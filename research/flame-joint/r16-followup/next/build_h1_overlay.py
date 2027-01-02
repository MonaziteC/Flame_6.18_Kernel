"""Create a Windows-only host overlay for the private R16C2 kit."""
import hashlib,json,zipfile,sys
from pathlib import Path
src,emb,dst=map(Path,sys.argv[1:])
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def need(ok):
    if not ok:raise ValueError("wrong input or patch context")
def patch(name,edits):
    b=(src/name).read_bytes()
    for k,v in edits.items():
        need(k.encode() in b)
        b=b.replace(k.encode(),v.encode())
    (dst/name).write_bytes(b)
def pins(*names):return {sha(src/n):sha(dst/n) for n in names}
lock='candidate-lock.json'
run='Test-R16-Joint.ps1'
wrapper='Test-R16-Joint-ForceAwake.ps1'
pub='R16Awake/PublicProof-R16.ps1'
need(sha(src/lock)=='71607fd9d0a83f6c7206a888ffc56df3782ffb584140b9695999acc3b57bf327')
need(sha(src/run)=='2ab37f9be8743cd5f23f7b5212d81ba0c7a81edcaabf5c5af879040806289254')
need(sha(src/wrapper)=='6bf360c7962afabe7f663386264e0c2851670ea5fa92da5d5f43be2fe2a64844')
need(sha(src/pub)==json.loads((src/lock).read_bytes())['files'][pub])
need(sha(emb)=='4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3')
(dst/'R16Awake').mkdir(parents=True,exist_ok=True)
py=dst/'python312'
with zipfile.ZipFile(emb) as z:z.extractall(py)
(py/'python312._pth').write_bytes(b'python312.zip\r\n.\r\n..\r\n')
manifest=dst/'python312.sha256'
manifest.write_bytes(''.join(sha(p)+'  '+p.name+'\n' for p in sorted(py.iterdir())).encode())
patch(pub,{r"(?m)^Groups:[ \t]*([^\r\n]*)$":r"(?m)^Groups:[ \t]*([^\r\n]*)\r?$"})
patch(lock,pins(pub))
helper="""function Get-R16EmbeddedPython {
 $base=Join-Path $root 'python312'
 $list=Join-Path $root 'python312.sha256'
 Need ((Get-FileHash -LiteralPath $list -Algorithm SHA256).Hash.ToLowerInvariant() -ceq 'MANIFEST') 'Wrong Python manifest'
 $rows=@(Get-Content -LiteralPath $list)
 Need (@(Get-ChildItem -LiteralPath $base -Force).Count -eq $rows.Count) 'Unexpected Python runtime contents'
 foreach($row in $rows){
  $match=[regex]::Match($row,'^([a-f0-9]{64})  ([A-Za-z0-9_.-]+)$')
  Need $match.Success 'Invalid runtime entry'
  $item=Join-Path $base $match.Groups[2].Value
  Need ((Get-FileHash -LiteralPath $item -Algorithm SHA256).Hash.ToLowerInvariant() -ceq $match.Groups[1].Value) 'Airbrush Python checksum mismatch'
 }
 return (Join-Path $base 'python.exe')
}
""".replace('MANIFEST',sha(manifest))
patch(run,{**pins(lock),'function Run-R16Airbrush {':helper+'function Run-R16Airbrush {',
 '$py=Get-Command py.exe -CommandType Application -ErrorAction Stop':'$py=Get-R16EmbeddedPython',
 "$py.Source,'-3 --version'":"$py,'--version'", "$py.Source,$args2":"$py,$args2",
 "@('-3',$file,":"@('-B',$file,",
 'Python 3.8+ and Windows py launcher':'the bundled Python 3.12 runtime',
 " Step 'R16 first observes": """ if($wantD){
  $stage='early-codec2-identity'
  $earlyPid=Get-R15HidlPid
  [void](Get-R15PublicProcess $earlyPid 'service')
  Step 'Codec2 service identity OK. Full passive checks remain after awake guard.'
  $stage='initial-stability'
 }
 Step 'R16 first observes"""})
patch(wrapper,pins(run,lock))
for n in (run,wrapper,lock):print(n,sha(dst/n))
start='00-START-zh-CN.txt'
s=(src/start).read_text(encoding='utf-8-sig')
s=s.replace('需要 Windows PowerShell 5.1 和 Windows Python 启动器，先运行 py -3 --version 确认 Python 3.8 或更新版本。','Windows x64 需要 PowerShell 5.1。Airbrush 检查使用随附的 Python 3.12.10，无需安装。')
s='R16C2 H1 电脑端修复。已启动 R16C2 且尚未尝试硬件的设备请直接从 03 开始，不需要重新刷写。出现已尝试标记时不要删除或重跑。\n'+s
(dst/start).write_bytes(s.replace('\n','\r\n').encode('utf-8-sig'))
names={row.split('  ',1)[1] for row in (src/'SHA256SUMS').read_text().splitlines()}
names.update(str(p.relative_to(dst).as_posix()) for p in dst.rglob('*') if p.is_file())
names.discard('SHA256SUMS')
(dst/'SHA256SUMS').write_bytes(''.join(sha(dst/n if (dst/n).exists() else src/n)+'  '+n+'\n' for n in sorted(names)).encode())
