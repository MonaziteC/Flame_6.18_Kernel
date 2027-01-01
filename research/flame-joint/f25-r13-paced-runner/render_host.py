#!/usr/bin/env python3
"""Render the original R11 Windows flash / RAM boot UX for a new *fully paired* private trial.
This is host-transport staging only; it neither assembles nor publishes a phone kit.
"""
import argparse,hashlib,json,os,re,sys,tempfile,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'f25-r13-inputs'))
from block_delta import req
from recover_inputs import R11,SIZE,publish_dir
from verify_originals import ZIPS
from joint_pins import ELF,KERNEL,PROOF,CAMERA
from assemble_joint import check_binary_pin

LOADER='0d59ef26bbf70e63d68a53dd1d30cab0590c1a7315c6183d2a0a216bb731badc'
OLD_RAM='88d0439f0f7141bf40be4fdb9332b38cc7e230fb6f87a606809a2bb5d2d5de1f'
OLD_DT='385d97e70b1569cae9af9eb215e7f7012760fb0850f6ceeca0949771ac90139b'
FILES=['Common.ps1','Flash.ps1','Boot.ps1','01-Flash-R11.cmd','02-Boot-R11.cmd','Restore-R10.cmd']
def h(data):return hashlib.sha256(data).hexdigest()
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def frozen(p,x):
    req(p.is_file() and not p.is_symlink() and re.fullmatch('[0-9a-f]{64}',x) and sha(p)==x,'unreviewed or missing evidence: '+p.name)
    return json.loads(p.read_bytes())
def validate(staged,vendor,v_pin,boot_pin,abi_pin,orig_folder=None):
    check_binary_pin()
    r=frozen(vendor/'receipt.json',v_pin)
    req(r['base_sha256']==R11 and r['bytes']==SIZE and r['component_sha256']==ELF and r['kernel_release_required']==KERNEL and r['public_codec2_registered'] is False and r['device_tested'] is False,'incorrect vendor receipt')
    # Final host kit must not silently drop the existing checked camera candidate.
    req(r['status']=='OFFLINE_R13_LOCAL_PACED_C2_PLUS_AGC' and r['modified_payloads']=={'/bin/flame_c2_probe':ELF,'/lib64/libcamera.so':CAMERA} and r['camera_unchanged_from_r11'] is False and r['modified_paths']==2 and r['native_receipt_path']==PROOF,'joint camera/Codec2 required')
    req(re.fullmatch('[0-9a-f]{64}',r['target_sha256']) and r['target_sha256']!=R11,'bad vendor target hash')
    for n in ('forward.delta.bin','inverse.delta.bin'):
        p=vendor/n;req(p.is_file() and not p.is_symlink() and p.stat().st_size==r[n]['bytes']==r['changed_blocks']*4100 and sha(p)==r[n]['sha256'],'wrong vendor delta '+n)
    p=vendor/'vendor-local-paced.img'
    if p.exists() or p.is_symlink():req(p.is_file() and not p.is_symlink() and p.stat().st_size==SIZE and sha(p)==r['target_sha256'],'wrong vendor raw')
    else:
        from verify_stream import verify
        req(orig_folder is not None,'missing disk-sparing source archive chain')
        stream=verify(orig_folder,vendor);req(stream['composed_images']==[R11,r['target_sha256'],R11],'fresh exact vendor replay failed')
    boot=frozen(staged/'kit/REPACK-VERIFICATION.json',boot_pin);abi=frozen(staged/'evidence/r13-module-abi.json',abi_pin)
    req(boot['release']==abi['release']==KERNEL and boot['loader_sha256']==LOADER and boot['ram_sha256']!=OLD_RAM and boot['direct_dtb_sha256']=='1a199c2b36a3fea4af358d6ab7a462d26e3fd1b2e87a8141ff32f607899cff66' and boot['no_venus_autoload'] is True and boot['lock']['all_module_abi_receipt_sha256']==abi_pin and boot['lock']['vmlinux_sha256']==abi['vmlinux_sha256'] and boot['lock']['module_symvers_sha256']==abi['module_symvers_sha256'],'wrong kernel receipt or unsafe Venus autoload')
    for rel,dig,n in [('kit/1-loader.img',LOADER,610304),('kit/2-ram.img',boot['ram_sha256'],boot['ram_bytes']),('direct.candidate.dtb',boot['direct_dtb_sha256'],None)]:
        p=staged/rel;req(p.is_file() and not p.is_symlink() and (n is None or p.stat().st_size==n) and sha(p)==dig,'wrong kernel artifact '+rel)
    rows=abi['modules'];req(abi['module_count']==len(rows) and abi['module_count']>=108 and abi['all_crc_records']>=5829 and all(x['magic'].split()[0]==KERNEL for x in rows),'wrong module ABI receipt')
    for n in ('venus-core.ko','venus-dec.ko','flame_venus_gate.ko'):
        found=[row for row in rows if row['module'].split('/')[-1]==n];p=staged/'modules'/n
        req(len(found)==1 and p.is_file() and not p.is_symlink() and found[0]['sha256']==sha(p),'wrong runtime module '+n)
    return r,boot
def substitute(text,old,new,times):
    req(text.count(old)==times,'unexpected template '+repr(old));return text.replace(old,new)
def retarget(x):
    return re.sub(r'([rR])(10|11)',lambda m:m.group(1)+{'10':'11','11':'13'}[m.group(2)],x)
def build(p,staged,vendor,out,pins):
    name='Flame-F25-R11-Joint-Codec2-Proof.zip'
    req(not p.is_symlink() and sha(p)==ZIPS[name],'wrong original R11 archive')
    req(not out.exists() and not out.is_symlink() and out.parent.is_dir(),'fresh host output required')
    r,b=validate(staged,vendor,*pins,p.parent)
    lock={'format':1,'status':'R13_DIAGNOSTIC_LOCKED','kernel_release':KERNEL,'vendor':{'bytes':SIZE,'sha256':r['target_sha256']},'sources':{'R11':{'sha256':R11,'delta_sha256':r['forward.delta.bin']['sha256'],'delta_bytes':r['forward.delta.bin']['bytes'],'records':r['changed_blocks']}},'kit':{'1-loader.img':{'bytes':610304,'sha256':LOADER},'2-ram.img':{'bytes':b['ram_bytes'],'sha256':b['ram_sha256']}}}
    raw=(json.dumps(lock,indent=2)+'\n').encode()
    with tempfile.TemporaryDirectory(dir=out.parent) as w,zipfile.ZipFile(p) as z:
        dest=Path(w)/'host';dest.mkdir(mode=0o700);(dest/'release-lock.json').write_bytes(raw)
        for n in FILES:
            txt=retarget(z.read('Flame-R11/'+n).decode())
            if n=='Common.ps1':
                for old,new in [
                  ('96332843fbb3586ec8f32b84eea157852e8ba6cc73183eda0515ae6d903d7cf2',h(raw)),(R11,r['target_sha256']),
                  ('7eba7198b0a3dc5a881942973bba11bfc629b4951b2e2385728ede658720bcb4',R11),
                  ('0e1ed1cd0160467d6ee7fa1571fee9d9251c12b17abf9cc32c3b1a135ac5ff80',r['forward.delta.bin']['sha256']),
                  ('DeltaBytes=1123400; Records=274',f"DeltaBytes={r['forward.delta.bin']['bytes']}; Records={r['changed_blocks']}"),
                  ('vendor_Flame_R23-F25-Camera-SSC-R13-OPTIONAL-C2-PROOF.img','vendor_Flame_R23-F25-Camera-SSC-R13-PACED-CANDIDATE.img'),
                  ('vendor_Flame_R23-F25-Camera-SSC-R11-RECOVERY-DIAGNOSTIC.img','vendor_Flame_R23-F25-Camera-SSC-R11-OPTIONAL-C2-PROOF.img'),
                  ('a7d97ce5f8a4610b146ad7cad0d8f3414df89f7d3a4953fc566907d7fe8e920b',OLD_RAM),
                  ("-cnotmatch 'f25-r13(?:-|$)'","-cne '"+KERNEL+"'")]:
                    txt=substitute(txt,old,new,1)
            if n=='Flash.ps1':
                req(txt.count("'flash','vendor_b'")==1 and txt.count('Confirm-FlashDevice $device')==3 and txt.count('Read-Host "Type $word to proceed"')==1,'flash safety gate changed')
            if n=='Boot.ps1':req(txt.count("'boot',")>=2 and "'flash'," not in txt,'RAM-only guard drift')
            (dest/retarget(n)).write_bytes(txt.encode())
        publish_dir(dest,out)
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('original_r11_zip',type=Path);a.add_argument('staged',type=Path);a.add_argument('vendor_build',type=Path);a.add_argument('new_dest',type=Path)
    for n in ('vendor','boot','abi'):a.add_argument('--reviewed-'+n+'-receipt',required=True)
    v=a.parse_args();build(v.original_r11_zip,v.staged,v.vendor_build,v.new_dest,(v.reviewed_vendor_receipt,v.reviewed_boot_receipt,v.reviewed_abi_receipt))
