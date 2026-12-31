#!/usr/bin/env python3
"""Check a supplied camera metadata dump against empty-profile codec size bounds.

This arithmetic test does not emulate Android or the camera app, and cannot
establish codec ordering or device runtime profileLevels.
"""
import re, sys
from pathlib import Path
src = Path(sys.argv[1]).read_text(encoding='utf-8', errors='replace')
metadata = src.split('android.scaler.availableStreamConfigurations', 1)[1]
metadata = metadata.split('android.scaler.availableMinFrameDurations', 1)[0]
private = set((int(w), int(h)) for w,h in re.findall(r'\[34 (\d+) (\d+) OUTPUT \]', metadata))
jpeg = set((int(w), int(h)) for w,h in re.findall(r'\[33 (\d+) (\d+) OUTPUT \]', metadata))
yuv = set((int(w), int(h)) for w,h in re.findall(r'\[35 (\d+) (\d+) OUTPUT \]', metadata))
assert len(private) == 15 and jpeg == yuv == private
assert (1024,768) in private
for ratio in (4/3,16/9):
    eligible = sorted((w,h) for w,h in private if abs(w/h-ratio)<.025 and h<=768)
    assert len(eligible)>0
    # AOSP Level1 fallback spatial bounds; any additional XML limits can
    # only restrict these in the absence of unsupported profiles.
    avc = [(w,h) for w,h in eligible if ((w+15)//16)*((h+15)//16)<=99]
    hevc = [(w,h) for w,h in eligible if ((w+7)//8)*((h+7)//8)<=576]
    print(f'ratio={ratio:.6f} pre-codec={eligible}')
    print(f'  empty AVC profile bound survivors={avc}')
    print(f'  empty HEVC profile bound survivors={hevc}')
    assert not avc and not hevc
print('PASS R7 supplied metadata has candidate sizes before codec filtering;')
print('     no size can survive either empty-profile fallback spatial bound.')
print('     This does not identify device runtime codec capabilities.')
