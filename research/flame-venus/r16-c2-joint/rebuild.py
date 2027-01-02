"""Rebuild the private, empty-encoder-evidence service without touching any device."""
from pathlib import Path
import argparse,hashlib,json,subprocess,sys
from audit_service import audit

here=Path(__file__).resolve().parent

def run(*args):
    subprocess.run([sys.executable,'-B',*args],check=True)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ['research','public','encoder','passive_artifact','decoder_lock','vendor_img','ndk_llvm','work']:
        ap.add_argument(key,type=Path)
    a=ap.parse_args()
    v=a.research/'flame-venus'
    recipe=v/'f25-r13-paced-local-build'
    w=a.work.resolve()
    w.mkdir(parents=True,exist_ok=False)
    d=w/'deps'
    src=w/'sources'
    stage=w/'staged'
    archives=w/'archives'
    libs=w/'vendor'
    lg=w/'liblog.so'
    out=w/'out'
    libs.mkdir()
    for file in [a.vendor_img,a.decoder_lock,a.passive_artifact/'build-receipt.json',
                 a.ndk_llvm/'bin/aarch64-linux-android35-clang++']:
        if not file.is_file():raise FileNotFoundError(file)
    if sys.flags.optimize:raise RuntimeError('keep assertions enabled')
    run(here/'stage.py',a.public,a.encoder,a.research,stage)
    pins=json.loads((v/'f25-r12-c2-first-au/TARGET-PINS.json').read_text())
    # Read the vendor image only. No mount, no device writes.
    for name,h in pins['vendor_direct_link_inputs_sha256'].items():
        if Path(name).name!=name or not name.endswith('.so'):raise ValueError(name)
        subprocess.run(['debugfs','-R',f'dump /lib64/{name} {name}',a.vendor_img.resolve()],cwd=libs,check=True)
        if hashlib.sha256((libs/name).read_bytes()).hexdigest()!=h:raise ValueError(name)
    run(a.research/'flame-joint/f25-r13-inputs/fetch_aosp_liblog.py',lg)
    run(recipe/'hydrate-deps.py',v,d,'--jobs','5')
    run(recipe/'assemble.py',v,d/'v4l2_codec2',src)
    run(recipe/'build-archives.py',v,d,a.ndk_llvm,archives,'--jobs','4')
    run(stage/'build_public.py',src,d,a.ndk_llvm,archives,libs,lg,out,
        '--jobs','4','--evidence-lock',a.decoder_lock)
    result=audit(a.passive_artifact,out)
    (w/'audit.json').write_text(json.dumps(result,indent=2)+'\n')
    print('Offline only. No runtime or registration claim.',result['sha256'])
if __name__=='__main__':main()
