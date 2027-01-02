from pathlib import Path as P
import shutil,json,hashlib,re
def sha(p):
 with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
old=P('h2test');root=P('h3kit/Flame-R16C2')
shutil.copytree(old,root,dirs_exist_ok=True)
def save(n,s):(root/n).write_bytes(s.replace('\r\n','\n').replace('\n','\r\n').encode())
def read(n):return (old/n).read_text()
def edit(n,m):
 b=(root/n).read_bytes()
 for k,v in m.items():
  assert k.encode() in b,k
  b=b.replace(k.encode(),v.encode())
 (root/n).write_bytes(b)
def pin(*names):return {sha(old/n):sha(root/n) for n in names}
for a,b in [('f3','r15-to-r16.delta.bin'),('r3','r16-to-r15.delta.bin'),('obj/drivers/media/platform/qcom/venus/venus-enc.ko','modules/venus-enc.ko')]:shutil.copyfile(a,root/b)
vendor=sha('h3.img');size=P('f3').stat().st_size;count=str(size//4100)
delta={**pin('r15-to-r16.delta.bin'),'1172600':str(size),json.loads(read('release-lock.json'))['vendor']['sha256']:vendor}
edit('release-lock.json',{**delta,'"records": 286':'"records": '+count})
edit('Common.ps1',{**delta,**pin('release-lock.json'),'Records=286':'Records='+count,'R16C2-JOINT.img':'R16C2-H3.img'})
edit('Flash.ps1',{**pin('Common.ps1'),'FLASH-F25-R16C2-JOINT':'FLASH-F25-R16C2-H3'})
edit('Boot.ps1',pin('Common.ps1'))
n='Check-R16-Airbrush.py'
s=read(n).replace('   result["new_hardware_test"]=True',P('air3').read_text()+'   result["new_hardware_test"]=True').replace(' except base.Stop:\n  result["actual_identity_result"]',' except base.Stop as exc:\n  result["restore_error"]=str(exc)\n  result["actual_identity_result"]')
s=s.replace(' if not identify or pins',' result["pin_read_failures"]={k:v["rc"] for k,v in pins["pads"].items() if v["rc"]}\n result["preflight_stage"]=pins["preflight"].split("stage=")[-1]\n if not identify or pins')
save(n,s)
for n in ['R16Awake/SensorGuard-R16.ps1','R16Awake/SensorIntegration-R16.ps1']:
 s=read(n);a=s.index("    foreach($codec in @('avc','hevc'))");b=s.index("\n   }",a)
 save(n,s[:a]+'    # owner binding only, no native encoder loops'+s[b:])
v=json.load(open('v3.json'));m=json.loads(read('candidate-lock.json'))
n='R16Awake/PublicProof-R16.ps1'
s=read(n);s=s[:s.index('function Test-R15LiveStoreDump')]+P('traits3').read_text()+s[s.index('function Get-R15PublicProcess'):]
for p,h in v.items():s=s.replace(m['vendor_payloads'][p],h)
s=s.replace(" Set-R15PublicProp 'enable' '1'", """ Need ((S 'getprop sys.boot_completed' 'boot-system') -ceq '1' -and (S 'getprop vendor.flame.venus.public.boot' 'boot-vendor') -ceq '1') 'Boot mirror not ready'
 Set-R15PublicProp 'enable' '1'""")
save(n,s+'\n'+P('host3').read_text().replace('PROOFSHA',sha('native.json')))
remove=['Venus/flame_native_encode_probe','Venus/verify_bitstream.py','R16Awake/NativeEncodeQualification.ps1']
for x in remove:
 del m['files'][x];(root/x).unlink()
m['files']={p:sha(root/p) for p in m['files']};m['vendor_payloads']=v
(root/'candidate-lock.json').write_text(json.dumps(m,indent=2)+'\n')
n='Test-R16-Joint.ps1'
s=read(n).replace('NativeEncoder','C2Encoder').replace(" . (Join-Path $root 'R16Awake/NativeEncodeQualification.ps1')","")
for x in remove:s=s.replace("'"+x+"',",'')
s=s.replace('$wantD=[bool]',"""if($C2Encoder -and !$PublicDecoder){throw 'Bound encoder needs public service proof'}
$encoderArmed=$false
$wantD=[bool]""").replace("R16C2 H2: session-specific FBD length checks. Native encoder qualification only.","R16C2 H3 - bound C2 encoders. No native encoding test.")
s=s.replace("$args2='flame_native_encode=1'",'''Need ($C2Encoder -and $Public -and $publicState.Process.Token -cmatch '^[1-9][0-9]{0,9}:[1-9][0-9]{0,18}$') 'Unbound service'
  $args2="flame_native_encode=1 flame_c2_tgid=$($publicState.Process.Pid) flame_c2_start=$($publicState.Process.Ticks)"''')
a=s.index('    $encoderResult=Invoke-');b=s.index('\n   }',a)
s=s[:a]+"""    Need ($mask.Admitted -eq 8194) 'Firmware no longer admits both codecs'
    $encoderStatus='C2_DRIVER_BOUND_PENDING_APP_DECODER'"""+s[b:]
s=s.replace("$stage='native-encoder'","$stage='c2-encoder-bind'").replace("if($mask.Admitted -eq 0){","if($mask.Admitted -eq 0){throw 'No encoder admission';")
s=s.replace(" $stage='done';Save-Summary",""" if($C2Encoder){
  $stage='c2-encoder-enable';Need-Awake 'encoder-ready';Healthy
  $encoderArmed=$true
  Enable-FlameC2Encoder $publicState $encNode
  $encoderStatus='ENABLED_C2_OWNER_BOUND_NO_ENCODING_REQUESTED'
 }
 $stage='done';Save-Summary""").replace(" if($publicOptin){try{Same-Boot;", """ if($encoderArmed){try{Same-Boot;[void](S 'setprop vendor.flame.venus.encoder.enable 0' 'encoder-withdraw')}catch{Step 'Encoder withdrawal uncertain. Reboot.'}}
 if($publicOptin){try{Same-Boot;""")
s=s.replace('native_encoder=$encoderStatus;native_encoder_result=$encoderResult','native_encoder="NOT_REQUESTED";c2_encoder=$encoderStatus').replace('Need ($st.new_hardware_test','Need ($st.restoration_rechecked -eq $true -and $st.new_hardware_test')
s=s.replace(" $stage='final-stability'"," $stage='final-stability'")
a=s.index(' if($null -ne $encoderResult){');b=s.index(' if($C2Encoder){',a);s=s[:a]+s[b:]
s=s.replace("  $stage='c2-encoder-enable';Need-Awake 'encoder-ready';Healthy","  $stage='c2-encoder-enable';Need-Awake 'encoder-ready';Same-Boot")
save(n,s);edit(n,pin('Common.ps1','candidate-lock.json'))
w='Test-R16-Joint-ForceAwake.ps1';edit(w,{**pin('Common.ps1','candidate-lock.json',n),'NativeEncoder':'C2Encoder'})
for x in root.glob('03-*.cmd'):edit(x.name,{'NativeEncoder':'C2Encoder'})
n='00-START-zh-CN.txt';s=read(n)
s="""﻿R16C2 H3 · Pixel 4 flame 专用开发包。先备份数据，保留可启动的 A 槽、原 R15 镜像和回退包。仅限已有 R16 测试环境，可能掉线、死机或重启。
解压到新目录，放在 adb.exe、fastboot.exe 和旧包的 Flame-R15 目录旁。不要混用 H2 的脚本、模块或 vendor。至少留 2 GB。
H3 重新刷 vendor_b。AVC 与 HEVC 各提供 640×480 和 1280×720 两个固定配置，30 fps。仅显式组件选择，未验证应用出流或 GCam。
"""+s[s.index('Windows x64'):s.index('04  两个入口')]+"""04  联合运行。先保持亮屏 420 秒，再由内核临时操作 PON 读取 Airbrush PMIC，恢复后再次查验，随后走解码和 Codec2 绑定。不会自动编码。Airbrush 异常即停止，不能同次重试。
.\\Flame-R16C2\\03-Test-Airbrush-Codec2.cmd
若单独运行编解码流程则只用 03-Test-Codec2.cmd，二选一。手机提示 Test explicit Flame AVC once 时等电脑显示 Tap 再点一次，这是解码检查。
看到 ENABLED_C2_OWNER_BOUND_NO_ENCODING_REQUESTED 表示本次服务已经获准使用编码节点。重启会失效。未验证 PCIe、DMA 或推理。日志含设备信息，请勿公开。
"""+s[s.index('请发回末尾'):]
save(n,s.replace('已附带的','旧包中的').replace('FLASH-F25-R16C2-JOINT','FLASH-F25-R16C2-H3').replace(list(delta)[-1],vendor))
(root/'SHA256SUMS').write_text(''.join(sha(f)+'  '+f.relative_to(root).as_posix()+'\n' for f in sorted(root.rglob('*')) if f.is_file() and f!=root/'SHA256SUMS' and f.suffix!='.tmp' and 'R16C2-H3.img' not in f.name))
print(count,vendor)
