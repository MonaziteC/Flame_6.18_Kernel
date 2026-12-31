#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read-only future diagnostic patch on exact R10 Venus HFI source.
Never enables/registers encoder or changes firmware commands."""
from pathlib import Path
import hashlib,difflib
H=Path(__file__).resolve().parent
V=H.parent/'f25-venus-integration/venus-c2-optin-14d8c5f247da0469bc22a3dcca1f77b68f5a00e81a9d8f33aebb416dbfe58a49/drivers/media/platform/qcom/venus/hfi_msgs.c'
original=V.read_text()
assert hashlib.sha256(original.encode()).hexdigest()=="57faed7069a27cfddddf1c1a74a8579616e7f1db9def312f6cbe655f05e311cb"
s=original
def once(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
once('static int flame_sm8150_dec_mask(const u32 *data, u32 words, u32 props, u32 *mask)',
     'static int flame_sm8150_codec_masks(const u32 *data, u32 words, u32 props,\n\t\t\t\t   u32 *mask, u32 *enc_mask)')
once('\t\t\t*mask = data[0];\n\t\t\treturn 0;',
     '\t\t\t*mask = data[0];\n\t\t\t*enc_mask = data[1]; /* exact stock HFI4 word, observation only */\n\t\t\treturn 0;')
once('\tu32 mask = ~0U;','\tu32 mask = ~0U, enc_mask = 0;')
once('ret = flame_sm8150_dec_mask(pkt->data, rem_bytes / sizeof(u32),\n\t\t\t\t\t   pkt->num_properties, &mask);',
     'ret = flame_sm8150_codec_masks(pkt->data, rem_bytes / sizeof(u32),\n\t\t\t\t\t       pkt->num_properties, &mask, &enc_mask);')
once('\t\tif (!ret)\n\t\t\tdev_info(core->dev, "SM8150 firmware decoder mask=%#x\\n", mask);\n\t\telse\n\t\t\tdev_info(core->dev, "SM8150 decoder mask not established; H264 research only\\n");',
     '\t\tif (!ret) {\n\t\t\tdev_info(core->dev, "SM8150 firmware decoder mask=%#x\\n", mask);\n\t\t\tdev_info(core->dev, "SM8150 firmware encoder raw mask=%#x (not registered or verified)\\n",\n\t\t\t\t enc_mask);\n\t\t} else {\n\t\t\tdev_info(core->dev, "SM8150 decoder mask not established; H264 research only\\n");\n\t\t\tdev_info(core->dev, "SM8150 encoder raw mask not established\\n");\n\t\t}')
assert '\t\tcore->enc_codecs = 0;' in s
assert s.count('core->enc_codecs = 0;')==original.count('core->enc_codecs = 0;')==1
path='drivers/media/platform/qcom/venus/hfi_msgs.c'
patch=''.join(difflib.unified_diff(original.splitlines(True),s.splitlines(True),fromfile='a/'+path,tofile='b/'+path))
(H/'0001-observe-firmware-encoder-mask.patch').write_text(patch)
# Only extract the modified small pure parser for host comparison; do not copy
# or build the full driver. It includes the same existing parser limits.
a=s.index('static int flame_sm8150_codec_masks(');b=s.index('\nstatic void hfi_sys_init_done',a)
(H/'observed-mask-parser.inc').write_text(s[a:b]+'\n')
print('Frozen R10 hfi_msgs.c SHA',hashlib.sha256(original.encode()).hexdigest())
print('Patch SHA',hashlib.sha256(patch.encode()).hexdigest())
