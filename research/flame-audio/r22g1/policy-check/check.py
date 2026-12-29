"""Compare both local speaker routes with the native open-output guard.
Usage: python3 check.py XML audio_hw.c audio-hal-enums.h [--candidate FILE]
"""
import argparse,hashlib,re,subprocess,tempfile,xml.etree.ElementTree as ET
from pathlib import Path
parser=argparse.ArgumentParser(description=__doc__)
for arg in ('xml','hal','enums'): parser.add_argument(arg,type=Path)
parser.add_argument('--candidate',type=Path)
args=parser.parse_args()
raw=args.xml.read_bytes()
assert hashlib.sha256(raw).hexdigest()=='e15fb1fb3714721c7e568f48bec6ddace27f4681cab598ff17607f76eda7bb2c'
hal=args.hal.read_text()
start=hal.index('if ((devices!=AUDIO_DEVICE_OUT_SPEAKER && devices!=AUDIO_DEVICE_OUT_SPEAKER_SAFE) ||')
guard=hal[start:hal.index(' {',start)]
assert 'AUDIO_CHANNEL_HAPTIC_ALL' in guard and 'AUDIO_OUTPUT_FLAG_DEEP_BUFFER' in guard
defs=dict(re.findall(r'V\((AUDIO_\w+),\s*(0x[\da-fA-F]+|\d+)[uU]?\)',args.enums.read_text()))
def num(name):return int(defs[name],0)
prefixes=('AUDIO_OUTPUT_FLAG_','AUDIO_DEVICE_OUT_SPEAKER','AUDIO_CHANNEL_OUT_HAPTIC_')
code='#include <stdbool.h>\n#include <stdio.h>\n'+''.join(f'#define {k} {v}u\n' for k,v in defs.items() if k.startswith(prefixes))
code+="""
#define AUDIO_CHANNEL_HAPTIC_ALL (AUDIO_CHANNEL_OUT_HAPTIC_A|AUDIO_CHANNEL_OUT_HAPTIC_B)
static int permitted(unsigned devices,unsigned flags,unsigned mask){
 struct cfg {unsigned channel_mask;} c={mask},*config=&c;
 const bool deep=(flags&AUDIO_OUTPUT_FLAG_DEEP_BUFFER)!=0;
 """+guard+""" return 0;
 return 1;
}
int main(void){unsigned d,f,m;while(scanf("%u%u%u",&d,&f,&m)==3)printf("%d\\n",permitted(d,f,m));}
"""
sinks=('Speaker','Speaker Safe')
def cases(data):
    main=ET.fromstring(data).find("./modules/module[@name='primary']")
    ports={p.get('name'):p for p in main.findall('./mixPorts/mixPort')}
    rows=[]
    for sink in sinks:
        dev=num(main.find(f"./devicePorts/devicePort[@tagName='{sink}']").get('type'))
        route,=main.findall(f"./routes/route[@sink='{sink}']")
        for name in route.get('sources').split(','):
            port=ports[name]
            flags=0
            for flag in port.get('flags','').split():flags|=num(flag)
            # Only the haptic bits participate in this guard.
            mask=num('AUDIO_CHANNEL_OUT_HAPTIC_A') if any('HAPTIC' in p.get('channelMasks','') for p in port) else 0
            rows.append((sink,name,dev,flags,mask))
    return rows
def run(data):
    rows=cases(data)
    wire=''.join(f'{d} {f} {m}\n' for _,_,d,f,m in rows)
    results=subprocess.check_output([exe],input=wire,text=True).splitlines()
    assert len(results)==len(rows)
    return [(s,n,int(r)) for (s,n,*_),r in zip(rows,results)]
with tempfile.TemporaryDirectory() as t:
    exe=t+'/guard'
    subprocess.run(['cc','-Wall','-Werror','-x','c','-','-o',exe],input=code,text=True,check=True)
    old=run(raw)
    print(old)
    good=[(s,n,1) for s in sinks for n in ('primary output','deep_buffer')]
    assert len(old)==14 and [row for row in old if row[2]]==good
    before=b'sources="primary output,raw,deep_buffer,compressed_offload,mmap_no_irq_out,voip_rx,haptic"'
    assert raw.count(before)==2
    updated=raw.replace(before,b'sources="primary output,deep_buffer"')
    assert run(updated)==good
    print('Original 4/14. Candidate 4/4. Only open flags and haptic mask tested.')
    if args.candidate:
        with args.candidate.open('xb') as f:f.write(updated)
