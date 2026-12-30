#!/usr/bin/env python3
"""Host-only real openat2 fixture. Uses tmpfs, fake ordinary bytes, no RPC/device."""
import ctypes as C
from pathlib import Path
import errno, shutil, subprocess, tempfile

HERE=Path(__file__).resolve().parent

def bindlib(file):
    lib=C.CDLL(str(file),use_errno=True)
    lib.flame_registry_ready.restype=C.c_int
    lib.flame_fopen.argtypes=(C.c_char_p,C.c_char_p);lib.flame_fopen.restype=C.c_void_p
    lib.flame_rename.argtypes=(C.c_char_p,C.c_char_p);lib.flame_rename.restype=C.c_int
    lib.flame_stat.argtypes=(C.c_char_p,C.c_void_p);lib.flame_stat.restype=C.c_int
    lib.flame_remove.argtypes=(C.c_char_p,);lib.flame_remove.restype=C.c_int
    lib.flame_mkdir.argtypes=(C.c_char_p,C.c_uint);lib.flame_mkdir.restype=C.c_int
    lib.flame_rmdir.argtypes=(C.c_char_p,);lib.flame_rmdir.restype=C.c_int
    return lib

def main():
    with tempfile.TemporaryDirectory(prefix="flame-sdsp-test-",dir="/dev/shm") as t, tempfile.TemporaryDirectory() as build:
        root=Path(t); ram=root/"ram"; conf=root/"config"; dsp=root/"dsp"; rfsa=root/"rfsa"
        for d in (ram,conf,dsp,rfsa,ram/"registry"): d.mkdir()
        (conf/"cfg").write_text("original")
        (dsp/"f.so").write_text("fixture firmware")
        escape=root/"outside"; escape.write_text("outside")
        output=Path(build)/"fixture.so"
        args=["cc","-Wall","-Wextra","-Werror","-shared","-pthread","-fPIC"]
        for k,v in dict(FLAME_RAM_ROOT=ram,FLAME_RAM_ANCHOR=root,FLAME_RAM_RELATIVE="ram",
                        FLAME_CONFIG_ROOT=conf,FLAME_DSP_ROOT=dsp,FLAME_RFSA_ROOT=rfsa).items():
            args+=['-D'+k+'="'+str(v)+'"']
        subprocess.run(args+[str(HERE/"flame_sensor_paths.c"),"-o",str(output)],check=True)
        def new_instance(name):
            # Distinct inode ensures independent dlopen state, simulating a new
            # listener process without involving a real DSP.
            p=Path(build)/(name+".so");shutil.copyfile(output,p);return bindlib(p)
        libc=C.CDLL(None);libc.fclose.argtypes=(C.c_void_p,);libc.fclose.restype=C.c_int
        libc.fputs.argtypes=(C.c_char_p,C.c_void_p);libc.fputs.restype=C.c_int
        lib=new_instance("unseeded")
        def f(path,mode,ok,write=None):
            h=lib.flame_fopen(path.encode(),mode.encode())
            assert bool(h)==ok,(path,mode,C.get_errno())
            if h:
                if write is not None: assert libc.fputs(write,h)>=0
                assert libc.fclose(h)==0
        base="/persist/sensors/registry";arg=lambda s:s.encode()
        # Startup failure is terminal for this listener, not a retry from
        # whatever new directory a later writer creates.
        assert lib.flame_registry_ready()!=0
        f(base+"/registry/no-seed","w",False)
        (ram/"sns_reg_version").write_text("fixture only")
        assert lib.flame_registry_ready()!=0
        empty=new_instance("empty")
        assert empty.flame_registry_ready()!=0
        (ram/"registry"/"seed").write_text("seed data")
        (ram/"registry"/"bootstrap-link").symlink_to(escape)
        polluted=new_instance("polluted")
        assert polluted.flame_registry_ready()!=0
        (ram/"registry"/"bootstrap-link").unlink()
        lib=new_instance("seeded")
        assert lib.flame_registry_ready()==0
        # Links introduced after bootstrap must still never be followed.
        (ram/"registry"/"link").symlink_to(escape)
        (ram/"registry"/"dirlink").symlink_to(conf,target_is_directory=True)
        f(base+"/config/cfg","r",True)
        f(base+"/config/cfg","w",False)
        f("/mnt/vendor/persist/sensors/registry/config/cfg","a",False)
        f("/vendor/dsp/f.so","rb",True)
        f("/vendor/dsp/f.so","w",False)
        f(base+"/registry/data","w",True,b"new")
        assert (ram/"registry"/"data").read_bytes()==b"new"
        # O_PATH metadata handles must not inherit O_NONBLOCK.
        st=C.create_string_buffer(512)
        assert lib.flame_stat(arg(base+"/registry/data"),st)==0
        assert lib.flame_stat(arg(base+"/registry/link"),st)==-1
        f(base+"/registry/link","w",False)
        f(base+"/registry/dirlink/cfg","r",False)
        f(base+"/registry/../../outside","w",False)
        f(base+"//registry/data","r",False)
        f("/data/local/tmp/anything","w",False)
        f(base+"/registry","w",False)
        assert lib.flame_rename(arg(base+"/registry/data"),arg(base+"/registry/new"))==0
        assert lib.flame_rename(arg(base+"/registry/new"),arg(base+"/config/cfg"))==-1
        assert lib.flame_remove(arg(base+"/registry/new"))==0
        assert lib.flame_remove(arg(base+"/registry/link"))==-1
        assert lib.flame_rmdir(arg(base+"/registry"))==-1
        # Firmware legitimately updates its version marker via remove/Create,
        # truncation or rename. The authority remains the initial root fd;
        # a transient absent/empty mutable marker must not deadlock updates.
        assert lib.flame_remove(arg(base+"/sns_reg_version"))==0
        assert lib.flame_registry_ready()==0
        f(base+"/sns_reg_version","w",True,b"new version")
        assert (ram/"sns_reg_version").read_text()=="new version"
        f(base+"/version.tmp","w",True,b"next version")
        assert lib.flame_rename(arg(base+"/version.tmp"),arg(base+"/sns_reg_version"))==0
        assert (ram/"sns_reg_version").read_text()=="next version"
        assert escape.read_text()=="outside" and (conf/"cfg").read_text()=="original"
        # Atomic replacement of the named root by a newly valid TMPFS seed
        # must neither reauthorize the new directory nor write to the detached
        # old object. Even moving the old directory back does not unpoison.
        old=root/"ram-old";ram.rename(old)
        ram.mkdir();(ram/"registry").mkdir()
        (ram/"sns_reg_version").write_text("replacement");(ram/"registry"/"seed").write_text("replacement")
        f(base+"/registry/poison","w",False)
        assert C.get_errno() in (errno.ESTALE,errno.EACCES)
        assert not (ram/"registry"/"poison").exists() and not (old/"registry"/"poison").exists()
        ram.rename(root/"replacement");old.rename(ram)
        f(base+"/registry/poison","w",False)
        assert not (ram/"registry"/"poison").exists()
        # Ancestor symlink after root replacement fails even in a fresh process.
        ram.rename(old);ram.symlink_to(old,target_is_directory=True)
        symlinked=new_instance("symlinked")
        assert symlinked.flame_registry_ready()!=0
        print("native openat2 fixture: seeded writes/version remove-recreate/rename PASS; missing/empty/symlink seed, traversal, read-only config, replaced root and symlinked ancestor refused")
if __name__=="__main__": main()
