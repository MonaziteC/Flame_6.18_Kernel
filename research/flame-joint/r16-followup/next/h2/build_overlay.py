"""Create H2 module/host delta from the pinned R16C2 H1 tree, no device operations."""
from pathlib import Path
import hashlib, json, shutil, sys, subprocess, re, struct
src,module,out=map(Path,sys.argv[1:])
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
lock='candidate-lock.json'
core='modules/venus-core.ko'
native='R16Awake/NativeEncodeQualification.ps1'
runner='Test-R16-Joint.ps1'
wrapper='Test-R16-Joint-ForceAwake.ps1'
need(sha(src/lock)=='4c24fb21d196e9f14f2b57f3a62032b213a626e594f0460085d30357e3355769','H1 required')
need(sha(src/runner)=='f570504a0e7817d86420c9269cb6692ef868e56ce44dd4df6b98e963d901c099','H1 runner')
need(sha(src/wrapper)=='4928dbb8e3038b3215e934ac5af752ce66dc73dd1163f1f7685ab804debefe95','H1 wrapper')
m=json.loads((src/lock).read_bytes())
for n,h in m['files'].items():need(sha(src/n)==h,n)
def section(p,name):
    s=subprocess.check_output(['readelf','-SW',p],text=True)
    hit=re.search(r'\]\s+'+re.escape(name)+r'\s+\S+\s+\w+\s+(\w+)\s+(\w+)',s)
    off,size=(int(i,16) for i in hit.groups())
    b=p.read_bytes()[off:off+size]
    need(len(b)==size>0,name)
    return b
for k in ['.BTF','.modinfo','__versions','__ksymtab_strings','__kcrctab']:
    need(section(src/core,k)==section(module,k),k)
need(len(section(module,'__versions'))==187*64,'modversions')
need(section(module,'.text')!=section(src/core,'.text'),'no driver change')
need(sha(module)=='a49ecc76470362ebef42a2b8babeeb7ab4a6469cea65f839c28bf4804b3759d6','unreviewed module')
(out/'modules').mkdir(parents=True,exist_ok=True)
(out/'R16Awake').mkdir(exist_ok=True)
shutil.copyfile(module,out/core)
def edit(n,refs,extras=None):
    b=(src/n).read_bytes()
    swaps={sha(src/i):sha(out/i) for i in refs}
    for a,z in {**swaps,**(extras or {})}.items():
        need(b.count(a.encode())==1,n+' context '+a)
        b=b.replace(a.encode(),z.encode())
    (out/n).write_bytes(b)
edit(native,[core],{'SM8150 (?:decoder release':'SM8150 (?:short HFI packet|invalid FBD|decoder release',
    "'Native probe did not complete naturally; retain marker, no retry'":'''"Native probe failed rc=$($r.Code) natural=$($r.NaturalExit) drained=$($r.DrainComplete); see native.stdout and probe stderr; retain marker, no retry"'''})
edit(lock,[core,native])
edit(runner,[lock],{" Step 'R16 first observes":" Step 'R16C2 H2: session-specific FBD length checks. Native encoder qualification only.'\n Step 'R16 first observes"})
edit(wrapper,[lock,runner])
start='00-START-zh-CN.txt'
s=(src/start).read_text(encoding='utf-8-sig').split('\n',1)[1]
s="""R16C2 H2 | 仅覆盖 H1 目录，替换开机后按需加载的 Venus 核心模块。没有刷写操作。
已经运行过 H1 硬件测试的设备必须重新 RAM 启动。请勿删除标记、卸载模块或在同一次开机内重试。
已刷 R16C2 vendor_b 并保留原镜像的设备跳过 00 和 01。回到原厂 bootloader，确认当前槽位为 b，再按 02、03、04 操作，选择 03-Test-Codec2.cmd。
限制：应用层硬编码尚未开放。若出现 STOP 请保留本轮日志。原 peer-kmi-all.json 只记录基线。
"""+s
(out/start).write_bytes(s.replace('\n','\r\n').encode('utf-8-sig'))
rows=[]
for line in (src/'SHA256SUMS').read_text().splitlines():
    h,n=line.split('  ',1)
    need(sha(src/n)==h,n)
    rows.append((sha(out/n) if (out/n).exists() else h)+'  '+n)
(out/'SHA256SUMS').write_text('\n'.join(rows)+'\n')
for n in [lock,runner,wrapper]:print(n,sha(out/n))
