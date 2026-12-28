#!/usr/bin/env python3
"""Generate only the approved private original-vendor deep rate change.
No OEM XML is distributed by this source package. Inputs must be offline files."""
import argparse,hashlib
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__);p.add_argument('original',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
source=a.original.resolve();out=a.output.absolute()
if source==out or source==Path('/vendor/etc/audio_policy_configuration.xml') or out==Path('/vendor/etc/audio_policy_configuration.xml') or out.exists():raise SystemExit('separate offline source and new output required')
data=source.read_bytes();sha=lambda x:hashlib.sha256(x).hexdigest()
if sha(data)!='bb56819dc63faead9a4b2c79c3233d81ee3773878c59ca7cef60683f632534c2':raise SystemExit('wrong original policy')
marker=(b'<mixPort name="deep_buffer" role="source"\n                        flags="AUDIO_OUTPUT_FLAG_DEEP_BUFFER">\n                    <profile name="" format="AUDIO_FORMAT_PCM_24_BIT_PACKED"\n                             samplingRates="44100 48000"')
if data.count(marker)!=1:raise SystemExit('expected one exact profile')
new=data.replace(marker,marker.replace(b'44100 48000',b'48000'),1)
if sha(new)!='e15fb1fb3714721c7e568f48bec6ddace27f4681cab598ff17607f76eda7bb2c':raise SystemExit('unexpected policy delta')
with out.open('xb') as f:f.write(new)
print('PASS: only native deep-buffer sample-rate declaration changed; other XML bytes preserved')
