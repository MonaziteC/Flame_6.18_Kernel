#!/usr/bin/env python3
"""Compile actual generated Qualcomm ID34/36 method bodies with mock DMA.
No firmware, user files or device. Positive and negative error/cleanup tests.
"""
from pathlib import Path as P
import tempfile,subprocess,sys,re
from prepare_native import harden_stdio
here=P(__file__).resolve().parent
src=P(sys.argv[1]).resolve()
up=P(sys.argv[2]).resolve()
build=(src/'build_private_sdsp.py').read_text()
pin=re.search(r'PIN = "([0-9a-f]{40})"',build)[1]
with tempfile.TemporaryDirectory(prefix='chre-reverse-') as td:
    w=P(td);(w/'src').mkdir()
    f=w/'src/apps_std_imp.c'
    f.write_bytes(subprocess.check_output(['git','-C',str(up),'show',pin+':src/apps_std_imp.c']))
    # Execute the exact generated build-script transforms for just apps_std.
    part=build[build.index('        std=work/"src/apps_std_imp.c"'):build.index('        reverse=work/"src/listener_android.c"')]
    import textwrap
    exec(textwrap.dedent(part),{'work':w,'re':re,'harden_stdio':harden_stdio})
    data=f.read_text()
    def body(name,endname):
        start=data.index('__QAIC_IMPL('+name+')(')
        end=data.index('__QAIC_IMPL('+endname+')(',start)
        # Exclude next signature's macros.
        return data[start:data.rindex('__QAIC_IMPL_EXPORT int',start,end)]
    a=body('apps_std_fopen_fd','apps_std_freopen')
    start=data.index('__QAIC_IMPL(apps_std_fopen_with_env_fd)(')
    end=data.index('__QAIC_IMPL(apps_std_get_search_paths_with_env)(',start)
    b=data[start:data.rindex('__QAIC_HEADER_EXPORT int',start,end)]
    (w/'method.inc').write_text('int '+a+'\nint '+b)
    exe=w/'test'
    subprocess.run(['cc','-std=gnu11','-O1','-I',str(w),str(here/'test_reverse.c'),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
