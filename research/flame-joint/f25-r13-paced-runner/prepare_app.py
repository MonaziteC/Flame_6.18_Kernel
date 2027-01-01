#!/usr/bin/env python3
"""Regenerate a separately identified strictly R13 diagnostic from the exact R12 source."""
import argparse,hashlib,os
from pathlib import Path
PINS={'AndroidManifest.xml': 'a855b3434b4ef74ba7d89aed9d802e29fa5601d8ca033a30e89640f56745c64e', 'src/org/flame/yuvprobe/MainActivity.java': 'dbfb3eb2afe8a06c8ecdb09e5b79ae1b15f9d7c2f0dc8426b82ae5138550bd34', 'src/org/flame/yuvprobe/YuvProof.java': '774026138be16be59913a6ce84f87fd77f6d4797b05214dbf6d525cc51262a84', 'test/org/flame/yuvprobe/TestYuvProof.java': '0adce7eb2835e26cd33c0e93eb671e3332779b16a15cfa66a1d0c0ad49bfcad1'}
def req(ok,msg):
    if not ok:raise ValueError(msg)
def pre(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def stage(src,out):
    req(out.parent.is_dir() and not out.exists() and not out.is_symlink(),'new destination only')
    output={}
    for name,digest in PINS.items():
        p=src/name; req(p.is_file() and not p.is_symlink() and pre(p)==digest,'wrong input '+name)
        s=p.read_text();t=s.replace('org.flame.yuvprobe','org.flame.yuvprobe.r13').replace('6.18.39-4k-g3dd93d5f1d92-dirty-f25-r12-ssc-venus','6.18.39-4k-g3dd93d5f1d92-dirty-f25-r13-joint').replace('(exact R12 expected)','(exact R13 expected)').replace('android:versionCode="3"','android:versionCode="1"').replace('0.3-r12-review','0.1-r13-joint').replace('android:label="Flame YUV Proof"','android:label="Flame R13 YUV Proof"')
        dest=name.replace('/org/flame/yuvprobe/','/org/flame/yuvprobe/r13/')
        req(s!=t and ('org.flame.yuvprobe.r13' in t),'identity not changed');output[dest]=t
    req('f25-r13-joint' in output['src/org/flame/yuvprobe/r13/MainActivity.java'],'release not set')
    out.mkdir(mode=0o700)
    for n,t in output.items():
        dst=out/n;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_text(t)
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('src',type=Path);a.add_argument('out',type=Path);v=a.parse_args();stage(v.src,v.out)
