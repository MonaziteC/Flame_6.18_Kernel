"""Compile built-in object only, on an already prepared ARM64 ACK output tree."""
import sys,shlex,subprocess
from pathlib import Path
src,out,overlay=map(lambda s:Path(s).resolve(),sys.argv[1:])
here=Path(__file__).resolve().parent
line=(out/'drivers/i2c/.i2c-core-base.o.cmd').read_text().splitlines()[0].split(':=',1)[1]
args=shlex.split(line)
args=args[:args.index('-c')]
args=[s.replace('i2c-core','flame-cold-id').replace('i2c_core_base','cold_id').replace('i2c_core','flame_cold_id') for s in args if not s.startswith('-Wp,-MMD,')]
args[1:1]=['-DCONFIG_FLAME_ABC_COLD_ID=1','-DCONFIG_OF_DYNAMIC=1','-I'+str(overlay/'include'),'-I'+str(src/'drivers/i2c/flame-cold-id')]
subprocess.run(args+['-c',str(here/'cold-id.c'),'-o',str(here/'cold-id.o')],cwd=out,check=True)
