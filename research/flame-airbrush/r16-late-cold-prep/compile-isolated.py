#!/usr/bin/env python3
from pathlib import Path
import argparse,shlex,subprocess,hashlib
P=Path(__file__).resolve().parent
arg=argparse.ArgumentParser();arg.add_argument('--ack',type=Path,required=True);arg.add_argument('--out',type=Path,required=True);arg.add_argument('--geni-cmd',type=Path,required=True);a=arg.parse_args();L=a.ack.resolve();O=a.out.resolve()
for r in ['drivers/pinctrl/qcom/pinctrl-msm.c','drivers/pinctrl/qcom/pinctrl-spmi-gpio.c','drivers/i2c/flame-cold-id/cold-id.c','drivers/i2c/flame-cold-id/lease.c','drivers/i2c/busses/i2c-qcom-geni.c']:
    rp=Path(r);stem=rp.stem
    cmdfile=(a.geni_cmd.resolve() if stem=='i2c-qcom-geni' else O/rp.parent/('.'+stem+'.o.cmd'))
    line=cmdfile.read_text().splitlines()[0].split(' := ',1)[1].split(' ; ',1)[0]
    args=shlex.split(line)
    srcidx=next(i for i,v in enumerate(args) if v.endswith('/'+stem+'.c') or v==stem+'.c')
    args[srcidx]=str(P/'modified'/r)
    dest=P/'modified'/rp.parent/(stem+'.o');args[args.index('-o')+1]=str(dest)
    for i,v in enumerate(args):
        if v.startswith('-Wp,-MMD,'): args[i]='-Wp,-MMD,'+str(dest)+'.d'
    args.insert(1,'-I'+str(P/'modified/include'))
    args.extend(['-I'+str(L/rp.parent)])
    print('compile isolated',r,flush=True)
    subprocess.run(args,cwd=cmdfile.parent if stem=='i2c-qcom-geni' else O,check=True)
    print(hashlib.file_digest(dest.open('rb'),'sha256').hexdigest(),dest.relative_to(P))
