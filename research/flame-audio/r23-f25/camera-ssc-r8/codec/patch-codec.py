#!/usr/bin/env python3
"""Remove three unavailable QTI hardware encoder advertisements on R7 kernel."""
from pathlib import Path
import argparse
import hashlib
import xml.etree.ElementTree as ET

BASE = '28ad29fa078bb370ad29764c2dbb74c4e4df0bfc7348333335e21f6a9e5b9b7d'
PERF = '63fcc847c24f832bacb33853e70b5dfe36abed0635f736517561d09e20a290ec'
PARENT = 'da3ae30e46650140e3a06b7df1f7edd7aaec43bf06df92b5ea2bc864a41b2145'
TARGETS = {
    'c2.qti.avc.encoder': 'video/avc',
    'c2.qti.hevc.encoder': 'video/hevc',
    'c2.qti.hevc.encoder.cq': 'video/hevc',
}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def patch(src, perf, parent):
    assert sha(src) == BASE, 'input must be verified R7 base XML'
    assert sha(perf) == PERF, 'unrecognized device performance metadata'
    assert sha(parent) == PARENT, 'unrecognized MediaCodecs include file'
    old = ET.fromstring(src)
    topology = ET.fromstring(parent)
    assert [e.attrib['href'] for e in topology.findall('./Include')] == [
        'media_codecs_c2.xml', 'media_codecs_dolby_audio.xml']
    out = src
    for name, mime in TARGETS.items():
        entry = old.find(f'./Encoders/MediaCodec[@name="{name}"]')
        assert entry is not None and entry.attrib == {'name': name, 'type': mime}
        spelling = f'<MediaCodec name="{name}" type="{mime}">'.encode()
        assert out.count(spelling) == 1
        out = out.replace(spelling, spelling[:-1] + b' enabled="false">', 1)
    new = ET.fromstring(out)
    for name in TARGETS:
        ent = new.find(f'./Encoders/MediaCodec[@name="{name}"]')
        assert ent.attrib.pop('enabled') == 'false'
    assert ET.tostring(old) == ET.tostring(new), 'XML structural mismatch'
    assert out.replace(b' enabled="false">', b'>') == src
    # R7 performance entries only update measured limits. Never revive a
    # disabled definition with enabled/minsdk or a domain/variant.
    perfroot = ET.fromstring(perf)
    for name, mime in TARGETS.items():
        ent = perfroot.find(f'./Encoders/MediaCodec[@name="{name}"]')
        assert ent is not None
        assert ent.attrib == {'name': name, 'type': mime, 'update': 'true'}
    return out

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('codec_xml', type=Path)
    ap.add_argument('performance_xml', type=Path)
    ap.add_argument('parent_xml', type=Path)
    ap.add_argument('output', type=Path)
    args = ap.parse_args()
    src = args.codec_xml.read_bytes()
    out = patch(src, args.performance_xml.read_bytes(), args.parent_xml.read_bytes())
    if args.output.exists() and args.output.read_bytes() != out:
        raise SystemExit('refusing to replace different output file')
    args.output.write_bytes(out)
    print(f'INPUT  {sha(src)} {len(src)}')
    print(f'OUTPUT {sha(out)} {len(out)}')
    print('PASS exact reversible three-attribute edit; codec aliases, limits,')
    print('     software, audio, VP8, HEIC and decoder entries unchanged.')
    print('PASS XML parse and exact R7 performance updates preserve disable flag.')
