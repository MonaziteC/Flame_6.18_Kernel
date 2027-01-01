#!/usr/bin/env python3
"""Create isolated vendor-only sources from exact R13 verified TU bases."""
import argparse, hashlib, json
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('base',type=Path);p.add_argument('output',type=Path);a=p.parse_args();b=a.base;o=a.output;o.mkdir(exist_ok=True)
def sub(s,x,y,n=1):
 if s.count(x)!=n:raise ValueError('source anchor '+str(s.count(x))+' != '+str(n)+': '+x)
 return s.replace(x,y)
def read(rel):return (b/rel).read_text()
def write(n,t): (o/n).write_text(t)
# Actual proven R13 V4L2Device and interface, separate public metadata/probe gates.
s=read('local-src/v4l2/V4L2Device.cpp');s=sub(s,'localProofGate()','publicProbeGate()',2);write('V4L2Device.cpp',s)
s=read('local-src/components/DecodeInterface.cpp');s=sub(s,'flame_venus::localProofGate()','flame_venus::kVerified');s=sub(s,'C2F(mMaxInputSize, value).any()','C2F(mMaxInputSize, value).inRange(kInputBufferSizeFor1080p, kInputBufferSizeFor1080p)');write('DecodeInterface.cpp',s)
s=read('joint/decoder/v4l2/V4L2Decoder.cpp');s=sub(s,'#include <v4l2_codec2/common/FlameFirstAu.h>','#include <v4l2_codec2/common/FlameFirstAu.h>\n#include <v4l2_codec2/common/FlameQualificationAu.h>');s=sub(s,'flame_venus::localProofGate()','flame_venus::publicReadyGate()');s=sub(s,'    return openSession();\n}', '    if(!openSession()){flame_venus::invalidatePublic();return false;}\n    return true;\n}')
s=sub(s,'        b->setTimeStamp({.tv_sec=id,.tv_usec=0});','        if(!flame_venus::qualifiedAccessUnit(static_cast<const uint8_t*>(mapping),payload,!mFirstAuQueued))\n            return failStage("unqualified_avc_access_unit");\n        b->setTimeStamp({.tv_sec=id,.tv_usec=0});')
s=sub(s,'    mCloseFailed |= !ok;','    mCloseFailed |= !ok;\n    if(!ok) flame_venus::invalidatePublic();')
s=sub(s,'void V4L2Decoder::onError() {','void V4L2Decoder::onError() {\n    // Initial public smoke candidate: a failed stream never triggers another hardware session in this service process.\n    flame_venus::invalidatePublic();')
# New sessions may not reuse a terminal service after flush/drain; preserve actual close and error cleanup.
s=sub(s,'if (!mDevice && !openSession())','if (!mDevice && (!flame_venus::publicReadyGate() || !openSession()))');write('V4L2Decoder.cpp',s)
s=read('joint/decoder/v4l2/V4L2ComponentFactory.cpp');s=sub(s,'#include <v4l2_codec2/common/Common.h>','#include <v4l2_codec2/common/Common.h>\n#include <v4l2_codec2/common/FlameVenusVerified.h>\n#include "PublicCapabilities.h"')
s=sub(s,'    if (mReflector == nullptr) return C2_CORRUPTED;\n    std::shared_ptr<DecodeInterface> intfImpl;', '    if (mReflector == nullptr || !component) return C2_CORRUPTED;\n    // No Binder thread waits for a device, service or property.\n    if (!flame_venus::publicReadyGate()) return C2_NOT_FOUND;\n    std::shared_ptr<DecodeInterface> intfImpl;')
s=sub(s,'    // Re-query instead of retaining stale capabilities across device replacement.\n    const auto caps = V4L2Device::queryDecodingCapabilities(VideoCodec::H264);','    // Immutable exact observed fixture metadata; actual device query only in late worker.\n    const auto caps = flame_venus::observedAvcCapabilities();')
s=sub(s,'    if (!mReflector) return C2_CORRUPTED;', '    if (!mReflector || !interface) return C2_CORRUPTED;')
write('V4L2ComponentFactory.cpp',s)
for f in o.glob('*.cpp'):print(hashlib.sha256(f.read_bytes()).hexdigest(),f.name)
