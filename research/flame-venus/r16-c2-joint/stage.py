"""Assemble a private qualifier source tree. Does not install or grant access."""
from pathlib import Path
import argparse, hashlib, json, re, shutil, subprocess, tempfile
import xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent

def require(ok,why):
    if not ok: raise ValueError(why)

def unique(items):
    d={}
    for k,v in items:
        require(k not in d,'duplicate key')
        d[k]=v
    return d

def sha(b):
    return hashlib.sha256(b).hexdigest()

def check_hash(x):
    require(isinstance(x,str) and re.fullmatch('[a-f0-9]{64}',x) and len(set(x))>1,'digest')
    return x

def generate(raw,approval,modules,xml):
    # The independent review digest is trusted input, not calculated as approval here.
    require(sha(raw)==check_hash(approval),'review mismatch')
    doc=json.loads(raw,object_pairs_hook=unique)
    require(doc['scope']=='native-reviewed-private-c2-only','scope')
    release=doc['release']
    require(re.fullmatch('[a-zA-Z0-9_.+-]{1,64}',release),'release')
    notes=check_hash(doc['notes'])
    hashes=[check_hash(doc[k]) for k in ('core','dec','enc')]
    for key,h in zip(('core','dec','enc'),hashes):
        require(sha((modules/f'venus-{key}.ko').read_bytes())==h,'module '+key)
    require(type(doc['mask']) is int and doc['mask'] in (2,8192,8194),'mask')
    root=ET.parse(xml)
    require(root.find('Encoders') is None,'unexpected XML')
    enc=ET.SubElement(root.getroot(),'Encoders')
    rows=[]
    seen=set()
    expected={f'{c}-{w}x{h}' for c,bit in [('avc',2),('hevc',8192)] if doc['mask']&bit
              for w,h in [(640,480),(1280,720)]}
    require(set(doc['receipts'])==expected,'missing/unexpected tuple')
    for key in sorted(expected):
        digest=check_hash(doc['receipts'][key])
        require(digest not in seen,'reused receipt')
        seen.add(digest)
        c,z=key.split('-')
        w,h=map(int,z.split('x'))
        bitrate=2000000 if w==640 else 4000000
        fmt='H264' if c=='avc' else 'HEVC'
        name=f'c2.flame.venus.{c}.encoder.{z}'
        values=','.join(json.dumps(x) for x in [name,release,digest,notes,*hashes])
        rows.append('  {{V4L2_PIX_FMT_'+fmt+f',{w},{h},30,{bitrate}'+'},'+values+',nullptr},')
        codec=ET.SubElement(enc,'MediaCodec',name=name,type='video/'+c,rank='65536')
        for n,attrs in [('size',dict(min=z,max=z)),('alignment',dict(value='2x2')),
                        ('frame-rate',dict(range='30-30')),('bitrate',dict(range=f'{bitrate}-{bitrate}')),
                        ('concurrent-instances',dict(max='1'))]:
            ET.SubElement(codec,'Limit',name=n,**attrs)
        ET.SubElement(codec,'Feature',name='bitrate-modes',value='CBR')
    ET.indent(root)
    root.write(xml,encoding='utf-8',xml_declaration=True)
    return hashes[-1],"""#include "FlameEncoderFactory.h"
namespace android::flame_encoder {
const std::vector<Proof>& approvedNativeProofs(){
 static const std::vector<Proof> data={
"""+'\n'.join(rows)+'\n };return data;\n}\n}\n'

def stage(a):
    require(not a.out.exists(),'destination exists')
    with tempfile.TemporaryDirectory(dir=a.out.parent) as temp:
        tmp=Path(temp)
        dst=tmp/'service'
        shutil.copytree(a.public,dst)
        src=tmp/'vendor-source'
        shutil.copytree(a.encoder,src)
        pair=a.research/'flame-joint/r16-pair-lab'
        nxt=a.research/'flame-joint/r16-followup/next'
        for directory,patch in [(tmp,pair/'input.patch'),(tmp,nxt/'finish.patch'),(dst,HERE/'service.patch')]:
            subprocess.run(['patch','--batch','--forward','--fuzz=0','-p1'],cwd=directory,input=patch.read_bytes(),check=True)
        for f in [*src.glob('*.cpp'),*src.glob('*.h'),pair/'copy_nv12.h',nxt/'Finish.h',HERE/'JointStore.h']:
            require(not (dst/f.name).exists(),'collision '+f.name)
            shutil.copyfile(f,dst/f.name)
        shutil.copyfile(HERE/'Endpoint.h',dst/'Endpoint.h')
        subprocess.run(['patch','--batch','--forward','--fuzz=0','-p1'],cwd=dst,input=(HERE/'endpoint.patch').read_bytes(),check=True)
        rc=dst/'vendor/flame-public-c2.rc.source-only'
        marker='    setprop vendor.flame.venus.public.decision pending'
        require(rc.read_text().count(marker)==1,'rc baseline')
        rc.write_text(rc.read_text().replace(marker,marker+'''
    setprop vendor.flame.venus.encoder.enable 0
    setprop vendor.flame.venus.encoder.decision pending
    setprop vendor.flame.venus.encoder.proof_sha256 pending'''))
        evidence=dst/'FlameEncoderEvidence.cpp'
        require(sha(evidence.read_bytes())=='7f88848bbc585758c3323fa0fe38f3eb975427fef88a0e20bbaa92bd121f08db','expected empty stock evidence')
        target=''
        if a.review or a.approval or a.modules:
            require(a.review and a.approval and a.modules,'incomplete review inputs')
            target,cpp=generate(a.review.read_bytes(),a.approval,a.modules,dst/'vendor/media_codecs_flame_venus.xml.source-only')
            evidence.write_text(cpp)
        (dst/'EncoderTarget.h').write_text('#pragma once\nnamespace joint { inline constexpr char kEncoderSha[]="'+target+'"; }\n')
        (dst/'SOURCE-SHA256SUMS').unlink(missing_ok=True)
        manifest=''.join(sha(f.read_bytes())+'  '+str(f.relative_to(dst))+'\n' for f in sorted(dst.rglob('*')) if f.is_file())
        (dst/'SOURCE-SHA256SUMS').write_text(manifest)
        dst.rename(a.out)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('public','encoder','research','out'):p.add_argument(k,type=Path)
    p.add_argument('--review',type=Path)
    p.add_argument('--approval')
    p.add_argument('--modules',type=Path)
    stage(p.parse_args())
