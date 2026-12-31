"""Check a packed (not merely staged) RAM boot pair against R2 Kbuild and F15.
Memory-only; reads one pair, preserves all files. No ADB/fastboot or network."""
import argparse,gzip,hashlib,json,struct,sys
from pathlib import Path
from verify_profile import unpack,verify,parse,sha,must
def part(path):
    dt=unpack(path) # re-validates full v2 layout+ID incl padding
    with path.open('rb') as f:
        h=f.read(4096)
        def u(i):return struct.unpack_from('<I',h,i)[0]
        fields=[u(i) for i in (8,16,24,1632,1648)]
        p=[]
        for v in fields:
            p.append(f.read(v));f.read((-v)%4096)
        must(p[4]==dt,'DTB iterator mismatch');return h,p
def cpio(data):
    out=[];b=gzip.decompress(data);i=0;names=set();ad=lambda x: (x+3)&~3
    while i+110<=len(b):
        must(b[i:i+6]==b'070701','RAM cpio header')
        header=b[i:i+110];fields=[int(header[6+j*8:14+j*8],16) for j in range(13)]
        n=fields[11];sz=fields[6];name=b[i+110:i+110+n-1].decode();off=ad(i+110+n);end=ad(off+sz)
        must(end<=len(b) and sz<=32<<20 and n>0 and b[i+110+n-1]==0,'RAM bad CPIO size/name')
        must(name not in names,'duplicate cpio path'); names.add(name)
        out.append((name,header[:54]+header[62:],b[off:off+sz],b[i:end]));i=end
        if name=='TRAILER!!!':
            must(not any(b[i:]),'nonzero cpio tail');return out
    raise ValueError('missing cpio trailer')
def digestfile(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
    a=argparse.ArgumentParser();a.add_argument('kit',type=Path);a.add_argument('work',type=Path);a.add_argument('abi',type=Path)
    z=a.parse_args();w=z.work;out=w/'out';ram=z.kit/'2-ram.img';loader=z.kit/'1-loader.img'
    must(digestfile(loader)=='0d59ef26bbf70e63d68a53dd1d30cab0590c1a7315c6183d2a0a216bb731badc','wrong loader')
    old=w/'vendor-work/2-ram.img'
    must(digestfile(old)=='84f39751e37db2e0b221924c356197a3d2ab5c2669cd7cc23b747bbc97bf4e53','wrong F15 donor')
    oh,op=part(old);h,p=part(ram)
    # Commandline checked against actual F15, not an untrusted supplied substring.
    must(h[608:1632]==oh[608:1632] and h[64:576].rstrip(b'\0')==oh[64:576].rstrip(b'\0')+b' androidboot.flame_sensor_registry=1','unexpected cmdline (manual SLPI would conflict)')
    must(h[12:16]==oh[12:16] and h[20:24]==oh[20:24] and h[24:64]==oh[24:64] and h[1632:1648]==oh[1632:1648] and h[1652:]==oh[1652:],'boot layout changed')
    must(p[2:4]==op[2:4], 'second or recovery_dtbo changed')
    must(sha(p[4])=='7aa5cee0b12b462ae85f3a7405096b428fc087c96f7650fabfe949a99c93f05d' and not verify(parse(p[4])),'DTB not reviewed profile')
    must(sha(p[0])==digestfile(out/'arch/arm64/boot/Image.gz') and sha(gzip.decompress(p[0]))==digestfile(out/'arch/arm64/boot/Image'),'packed kernel not current build')
    rel=(out/'include/config/kernel.release').read_text().strip()
    must(rel=='6.18.39-4k-g3dd93d5f1d92-dirty-f25-camssc-r2','wrong revision')
    a=json.loads(z.abi.read_text());must(a['release']==rel,'wrong ABI release')
    mods={Path(m['module']).name:m for m in a['modules'] if m['kind']=='ram_boot'}
    need=set('boot_watch flamelog ftm5 i2c-qcom-geni max1720x_battery pm8941-pwrkey qcom_tsens rtc-pm8xxx'.split())
    must(set(m[:-3] for m in mods)==need,'ram_boot module file membership')
    x,y=cpio(op[1]),cpio(p[1]);must([k[0] for k in x]==[k[0] for k in y],'CPIO record order and manifest changed');n=0
    for b,c in zip(x,y):
        nm=c[0];leaf=Path(nm).name
        if nm=='drivers/'+leaf and leaf in mods:
            m=mods[leaf];n+=1
            must(c[1]==b[1] and (b'vermagic='+rel.encode()+b' ') in c[2],'module metadata or vermagic '+nm)
            must(sha(c[2])==m['sha256'] and sha(c[2])==digestfile(w/m['module']), 'not audited module '+nm)
        else:must(c[3]==b[3],nm+' CPIO raw record changed')
    must(n==8,'did not validate 8 modules')
    print(json.dumps(dict(boot_sha256=digestfile(ram),dtb=sha(p[4]),image_gz=sha(p[0]),ramdisk=sha(p[1]),release=rel,valid_v2=True,modules_verified=n,cpio_records=len(x),original_nonmodule_records=True,cmdline_only_add='androidboot.flame_sensor_registry=1',static_gate_only=True),indent=2))
if __name__=='__main__':
    try: main()
    except (OSError,ValueError,KeyError,struct.error) as e: sys.exit('BLOCK: '+str(e))
