#!/usr/bin/env python3
"""Recover pinned public Android build sources/tools. No adb, image writes, or proprietary DSOs."""
import argparse,base64,concurrent.futures as cf,hashlib,json,os,shutil,subprocess,tarfile,tempfile
from pathlib import Path,PurePosixPath
from assemble import tree_id,checked

ROOT='https://android.googlesource.com/platform/'
CLANG=ROOT+'prebuilts/clang/host/linux-x86';CREF='refs/tags/android-16.0.0_r4/clang-r574158'
A17='refs/tags/android-17.0.0_r1'
MIB=1024*1024

def download(url,target,limit=120*MIB):
    subprocess.run(['curl','--proto','=https','--proto-redir','=https','-fsSL','--retry','2','--connect-timeout','30','--max-time','300','--max-filesize',str(limit),'-o',target,url],check=True)
    if target.stat().st_size>limit:raise ValueError('oversize reply')

def unpack(tgz,out):
    # Recreate files/directories first, symlinks last. No extraction through links.
    # Git trees may intentionally contain relative links outside their subtree. They
    # are only materialized for the pinned source and cannot escape the private dependency workspace.
    with tarfile.open(tgz,'r:gz') as t:
        entries=[];names=set();links=set();total=0
        for m in t:
            p=PurePosixPath(m.name)
            if not p.parts or p==PurePosixPath('.'):continue
            if p.is_absolute() or '..' in p.parts or p in names or '\\' in m.name:raise ValueError('unsafe member')
            if not (m.isfile() or m.isdir() or m.issym()):raise ValueError('non-source archive entry')
            if m.issym():
                if os.path.isabs(m.linkname) or '\\' in m.linkname:raise ValueError('unsafe source link')
                links.add(p)
            names.add(p);entries.append((m,p));total+=m.size
            if total>450*MIB or len(entries)>240000: raise ValueError('oversize source tree')
        if any(any(parent in links for parent in p.parents) for m,p in entries):raise ValueError('archive writes through link')
        for m,p in entries:
            dest=out/p
            if m.isdir():dest.mkdir(exist_ok=True,parents=True)
            elif m.isfile():
                dest.parent.mkdir(exist_ok=True,parents=True)
                with t.extractfile(m) as src,dest.open('xb') as f:shutil.copyfileobj(src,f)
                dest.chmod(0o755 if m.mode&0o111 else 0o644)
        for m,p in entries:
            if m.issym():
                dest=out/p; dest.parent.mkdir(parents=True,exist_ok=True)
                # Compilation occurs only after every file/mode/link is hash verified.
                if not (dest.parent/m.linkname).resolve(strict=False).is_relative_to(out.parent.parent.resolve()):raise ValueError('escaping dependency workspace')
                dest.symlink_to(m.linkname)

def recover_tree(d,k,url,tree):
    dest=d/k
    if dest.exists():
        # Safe to resume an unmodified, completed source download; clear nothing.
        if tree_id(dest)!=tree:raise ValueError('existing dependency differs: '+k)
        return
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=d) as t:
        t=Path(t);f=t/'in.tgz';out=t/'out';out.mkdir();download(url,f);unpack(f,out)
        if tree_id(out)!=tree:raise ValueError('unexpected official Git tree: '+k)
        out.rename(dest)
    print('Pinned tree',k,flush=True)

def blob(d,k,url,sha):
    dest=d/k;dest.parent.mkdir(exist_ok=True,parents=True)
    if dest.exists():checked(dest,sha);return
    with tempfile.TemporaryDirectory(dir=d) as t:
        t=Path(t);raw=t/'raw';download(url+'?format=TEXT',raw);f=t/'f';f.write_bytes(base64.b64decode(b''.join(raw.read_bytes().split()),validate=True));checked(f,sha);f.rename(dest)

def check_final_links(root):
    root=root.resolve()
    for src in root.rglob('*'):
        if src.is_symlink() and not src.resolve(strict=False).is_relative_to(root):
            raise ValueError('dependency link outside final workspace: '+str(src.relative_to(root)))

def main():
    g=argparse.ArgumentParser(description=__doc__);g.add_argument('venus',type=Path);g.add_argument('new_deps',type=Path);g.add_argument('--jobs',type=int,choices=range(1,6),default=3);a=g.parse_args();d=a.new_deps.resolve();v=a.venus.resolve()
    if d.exists(): raise ValueError('choose a new empty workspace; refuses existing dependencies or outputs')
    d.mkdir(parents=True);lock=json.loads(Path(__file__).with_name('deps-lock.json').read_text());tools=lock['tool_digests'];src_lock=json.loads(Path(__file__).with_name('source-lock.json').read_text())
    def get(t):
        k,m=t;path='/'+m['path'] if m['path'] else '';url=ROOT+m['repo']+'/+archive/'+m['ref']+path+'.tar.gz'
        recover_tree(d,k,url,m['tree'])
    with cf.ThreadPoolExecutor(a.jobs) as ex:list(ex.map(get,lock['source_directories'].items()))
    for k,n in [('aidl','bin/aidl'),('hidl-gen','bin/hidl-gen'),('host-libc++','lib64/libc++.so')]:
        name='libc++.so' if k=='host-libc++' else k;blob(d,'hosttools/'+name,ROOT+'prebuilts/build-tools/+/'+A17+'/linux-x86/'+n,tools[k]);(d/'hosttools'/name).chmod(0o755)
    blob(d,'hardware/current.txt',ROOT+'hardware/interfaces/+/'+A17+'/current.txt',tools['current.txt'])
    for component in ['media','graphics']:(d/'hardware'/component).symlink_to('../hardware-'+component)
    for key,sub,tree in [('exact-clang/common-headers','include/c++/v1',lock['clang_common_headers_git_tree']),('exact-clang/resource','lib/clang/21/include',lock['clang_resources_git_tree'])]:
        recover_tree(d,key,CLANG+'/+archive/'+CREF+'/'+sub+'.tar.gz',tree)
    blob(d,'exact-clang/cxx/include/c++/v1/__config_site',CLANG+'/+/'+CREF+'/android_libc++/platform/aarch64/include/c++/v1/__config_site',tools['config_site'])
    (d/'exact-clang/resdir').mkdir();(d/'exact-clang/resdir/include').symlink_to('../resource')
    with tempfile.TemporaryDirectory(dir=d) as t:
        t=Path(t);arc=t/'bin.tgz';download(CLANG+'/+archive/'+CREF+'/bin.tar.gz',arc,560*MIB)
        with tarfile.open(arc,'r:gz') as z:
            m=z.getmember('clang-21')
            if not m.isfile() or m.size!=141106320:raise ValueError('compiler size/type')
            f=t/'clang-21'
            with z.extractfile(m) as src,f.open('xb') as dst:shutil.copyfileobj(src,dst)
        checked(f,tools['clang-21']);dest=d/'exact-clang/bin/clang-21';dest.parent.mkdir();f.chmod(0o755);f.rename(dest)
    check_final_links(d)
    for script,args in [('generate-hidl.sh',[d/'hosttools/hidl-gen',d/'hardware',d/'transport',d/'generated']),('generate-jni.sh',[d/'libchrome',d/'jni'])]:
        rel='f25-codec2-mmap/scripts/'+script;checked(v/rel,src_lock['repository_inputs'][rel])
        subprocess.run(['bash',v/rel,*args],check=True,env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'})
    for name,num in [('common','2'),('graphics','7')]:
        api=d/('aidl-'+name);h=(api/'.hash').read_text().splitlines()[-1];out=d/'gen-aidl'/name;headers=out/'inc';cpp=out/'cpp';headers.mkdir(parents=True);cpp.mkdir()
        for src in sorted(api.rglob('*.aidl')):
            args=['--lang=ndk','--structured','--stability','vintf','--version',num,'--hash',h,'--min_sdk_version','29','-I'+str(d/'aidl-common'),'-I'+str(d/'aidl-graphics'),'-h',headers,'-o',cpp,src]
            subprocess.run([d/'hosttools/aidl',*args],check=True)
    check_final_links(d)
    print('Public build inputs only. Original hash-pinned vendor/system DSOs and exact NDK r28c remain separate.')
if __name__=='__main__':main()
