"""Small GPT super image with split extents, a corrupt B primary and valid backup."""
import hashlib, struct, subprocess, pathlib
P=pathlib.Path
pack=lambda fmt,*a:struct.pack('<'+fmt,*a)
sha=lambda data:hashlib.sha256(data).digest()
def seal(buf,at):
    return buf[:at]+sha(buf)+buf[at+32:]
def mkmeta(suffix):
    parts,exts=b'',b''
    for i,name in enumerate(('system','system_ext','vendor','product')):
        parts+=pack('36sIIII',(name+suffix).encode(),1,2*i,2,0)
        base=2048+i*36864
        for offset in (0,18432):
            exts+=pack('QIQI',16384,0,base+offset,0)
    groups=pack('36sIQ',b'default',0,0)
    block=pack('QIIQ36sI',2048,1048576,0,80*1024*1024,b'super',0)
    tables=parts+exts+groups+block
    h=pack('IHHI32sI32s',0x414c5030,10,2,256,b'',len(tables),sha(tables))
    off=0
    for t,w in [(parts,52),(exts,24),(groups,48),(block,64)]:
        h+=pack('III',off,len(t)//w,w)
        off+=len(t)
    return seal(h.ljust(256,b'\0'),12)+tables
with open('scratch.raw','wb') as disk:disk.truncate(96<<20)
subprocess.run(['sfdisk','scratch.raw'],input='label: gpt\nstart=2048,size=163840,name="super"\n',text=True,check=True)
geo=seal(pack('II32sIII',0x616c4467,52,b'',65536,2,4096),8)
with open('scratch.raw','r+b') as disk:
    def put(off,data):
        disk.seek((1<<20)+off)
        disk.write(data)
    for off in (4096,8192):put(off,geo)
    for i,s in enumerate(('_a','_b','_a','_b')):
        d=mkmeta(s)
        if i==1:d=d[:-1]+bytes([d[-1]^1])
        put(12288+i*65536,d)
    P('fixture/system/bin').mkdir(parents=True,exist_ok=True)
    import zipfile
    subprocess.run(['aarch64-linux-gnu-gcc','-static','-Os','-s','probe/fixture-tool.c','-o','tool7'],check=True)
    P('payload/bin').mkdir(parents=True)
    for name in ('fixture/system/bin/init','fixture/system/bin/toybox','payload/bin/linker64','payload/bin/dalvikvm64'):
        P(name).write_bytes(P('tool7').read_bytes())
        P(name).chmod(0o755)
    subprocess.run(['mkfs.ext4','-q','-F','-d','payload','runtime.img','5M'],check=True)
    apex=P('fixture/system/apex')
    apex.mkdir()
    runtime=apex/'com.android.runtime.apex'
    with zipfile.ZipFile(runtime,'w') as z:
        info=zipfile.ZipInfo('apex_payload.img')
        pad=4096-30-len(info.filename)-4
        info.extra=pack('HH',0xcafe,pad)+bytes(pad)
        z.writestr(info,P('runtime.img').read_bytes())
    with zipfile.ZipFile(apex/'com.google.android.art.capex','w',zipfile.ZIP_DEFLATED) as z:
        z.write(runtime,'original_apex')
    P('fixture/system/bin/linker64').symlink_to('/apex/com.android.runtime/bin/linker64')
    P('fixture/firmware').mkdir()
    for filename in ('a630_sqe.fw','a640_gmu.bin','a640_zap.mdt','a640_zap.b00','a640_zap.b01','a640_zap.b02'):
        P('fixture/firmware',filename).write_bytes(b'QEMU staging fixture')
    P('fixture/etc/vintf').mkdir(parents=True,exist_ok=True)
    P('fixture/etc/vintf/manifest.xml').write_text('<manifest/>')
    subprocess.run(['mkfs.ext4','-q','-F','-d','fixture','fixture.img','16M'],check=True)
    data=P('fixture.img').read_bytes()
    for i in range(4):
        base=(2048+i*36864)*512
        put(base,data[:8<<20])
        put(base+18432*512,data[8<<20:])
