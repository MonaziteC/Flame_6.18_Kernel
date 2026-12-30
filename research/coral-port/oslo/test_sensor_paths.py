#!/usr/bin/env python3
"""Host-only real openat2 fixture. Uses tmpfs, fake ordinary bytes, no RPC/device."""
import ctypes as C
from pathlib import Path
import os, subprocess, tempfile

HERE=Path(__file__).resolve().parent
def main():
    with tempfile.TemporaryDirectory(prefix="flame-sdsp-test-",dir="/dev/shm") as t, tempfile.TemporaryDirectory() as build:
        root=Path(t); ram=root/"ram"; conf=root/"config"; dsp=root/"dsp"; rfsa=root/"rfsa"
        for d in (ram,conf,dsp,rfsa,ram/"registry"): d.mkdir()
        (ram/"sns_reg_version").write_text("fixture only")
        (conf/"cfg").write_text("original")
        (dsp/"f.so").write_text("fixture firmware")
        escape=root/"outside"; escape.write_text("outside")
        (ram/"registry"/"link").symlink_to(escape)
        (ram/"registry"/"dirlink").symlink_to(conf,target_is_directory=True)
        output=Path(build)/"fixture.so"
        args=["cc","-Wall","-Wextra","-Werror","-shared","-fPIC"]
        for k,v in dict(FLAME_RAM_ROOT=ram,FLAME_CONFIG_ROOT=conf,FLAME_DSP_ROOT=dsp,FLAME_RFSA_ROOT=rfsa).items():
            args+=['-D'+k+'="'+str(v)+'"']
        subprocess.run(args+[str(HERE/"flame_sensor_paths.c"),"-o",str(output)],check=True)
        lib=C.CDLL(str(output),use_errno=True)
        lib.flame_registry_ready.restype=C.c_int
        lib.flame_fopen.argtypes=(C.c_char_p,C.c_char_p);lib.flame_fopen.restype=C.c_void_p
        libc=C.CDLL(None);libc.fclose.argtypes=(C.c_void_p,);libc.fclose.restype=C.c_int
        libc.fputs.argtypes=(C.c_char_p,C.c_void_p);libc.fputs.restype=C.c_int
        def f(path,mode,ok,write=None):
            h=lib.flame_fopen(path.encode(),mode.encode())
            assert bool(h)==ok,(path,mode,C.get_errno())
            if h:
                if write is not None: assert libc.fputs(write,h)>=0
                assert libc.fclose(h)==0
        base="/persist/sensors/registry"
        assert lib.flame_registry_ready()==0
        f(base+"/config/cfg","r",True)
        f(base+"/config/cfg","w",False)
        f("/mnt/vendor/persist/sensors/registry/config/cfg","a",False)
        f("/vendor/dsp/f.so","rb",True)
        f("/vendor/dsp/f.so","w",False)
        f(base+"/registry/data","w",True,b"new")
        assert (ram/"registry"/"data").read_bytes()==b"new"
        f(base+"/registry/link","w",False)
        f(base+"/registry/dirlink/cfg","r",False)
        f(base+"/registry/../../outside","w",False)
        f(base+"//registry/data","r",False)
        f("/data/local/tmp/anything","w",False)
        f(base+"/registry", "w",False)
        lib.flame_rename.argtypes=(C.c_char_p,C.c_char_p)
        lib.flame_remove.argtypes=(C.c_char_p,)
        arg=lambda s:s.encode()
        assert lib.flame_rename(arg(base+"/registry/data"),arg(base+"/registry/new"))==0
        assert lib.flame_rename(arg(base+"/registry/new"),arg(base+"/config/cfg"))==-1
        assert lib.flame_remove(arg(base+"/registry/new"))==0
        assert lib.flame_remove(arg(base+"/registry/link"))==-1
        assert escape.read_text()=="outside" and (conf/"cfg").read_text()=="original"
        # If the seed is missing, no create/write fallback is permitted.
        (ram/"sns_reg_version").unlink()
        assert lib.flame_registry_ready()!=0
        f(base+"/registry/no-seed","w",False)
        assert not (ram/"registry"/"no-seed").exists()
        print("native openat2 fixture: seeded registry rename/write, read-only vendor mapping, traversal/symlink/unseeded rejects PASS")
if __name__=="__main__": main()
