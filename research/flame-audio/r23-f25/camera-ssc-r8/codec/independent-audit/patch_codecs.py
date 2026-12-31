#!/usr/bin/env python3
"""Exact byte-preserving R7 vendor codec visibility correction.
Only ordinary AVC/HEVC QTI encoder entries, never audio, decoder or HAL service.
"""
from pathlib import Path
import argparse,hashlib,json,re,xml.etree.ElementTree as ET
P=Path
OLD='28ad29fa078bb370ad29764c2dbb74c4e4df0bfc7348333335e21f6a9e5b9b7d'
HASHES={
 'media_codecs.xml':'da3ae30e46650140e3a06b7df1f7edd7aaec43bf06df92b5ea2bc864a41b2145',
 'media_codecs_c2.xml':OLD,
 'media_codecs_performance.xml':'63fcc847c24f832bacb33853e70b5dfe36abed0635f736517561d09e20a290ec',
 'media_codecs_dolby_audio.xml':'65c7243f33cfdc1268cd8f307e8ed1d71c1f6f715eaf3df372af5a2c9f3da853',
 'media_profiles_V1_0.xml':'32f4e38c960d8f08daa63c5cd7e76452ccac1a309b3e904c99292d20b26be138',
}
TARGETS={
 'c2.qti.avc.encoder':'video/avc',
 'c2.qti.hevc.encoder':'video/hevc',
 'c2.qti.hevc.encoder.cq':'video/hevc',
}
def sha(b):return hashlib.sha256(b).hexdigest()
def codec_map(tree):
 # Require unique codec tag names and preserve encoder/decoder direction.
 m={}
 for direction in ('Encoders','Decoders'):
  d=tree.find(direction)
  if d is None:continue
  for node in d.findall('MediaCodec'):
   name=node.attrib['name']
   assert name not in m
   m[name]=(direction,node)
 return m
def patch(old):
 assert sha(old)==OLD,'unrecognized exact R7 codec XML'
 t=ET.fromstring(old)
 m=codec_map(t)
 assert set(TARGETS)<=set(m)
 for name,mime in TARGETS.items():
  d,n=m[name]; assert d=='Encoders' and n.get('type')==mime
  assert not any(k in n.attrib for k in ('enabled','update','domain','variant','minsdk','rank'))
  string=b'<MediaCodec name="'+name.encode()+b'" type="'+mime.encode()+b'"'
  assert old.count(string)==1
 result=old
 for name,mime in TARGETS.items():
  string=b'<MediaCodec name="'+name.encode()+b'" type="'+mime.encode()+b'"'
  result=result.replace(string,string+b' enabled="false"')
 assert len(result)-len(old)==3*len(b' enabled="false"')
 rt=ET.fromstring(result)
 changed=codec_map(rt)
 assert set(changed)==set(m)
 for name,(d,n)in changed.items():
  assert d==m[name][0]
  if name in TARGETS:assert n.attrib.pop('enabled')=='false'
  assert ET.tostring(n)==ET.tostring(m[name][1]),name
 assert len(result)==len(old)+48
 reversed_bytes=result
 for name,mime in TARGETS.items():
  s=b'<MediaCodec name="'+name.encode()+b'" type="'+mime.encode()+b'"'
  reversed_bytes=reversed_bytes.replace(s+b' enabled="false"',s)
 assert reversed_bytes==old
 return result
def audit(base,patched):
 verified={}
 for p,s in HASHES.items():
  d=(base/p).read_bytes();assert sha(d)==s
  verified[p]=sha(d)
 old=(base/'media_codecs_c2.xml').read_bytes()
 assert patch(old)==patched
 cm=codec_map(ET.fromstring(patched))
 aliases={}
 for name,(d,n) in cm.items():
  for a in n.findall('Alias'):
   al=a.attrib['name'];assert al not in aliases and al not in cm
   aliases[al]=name
 includes=[n.get('href')for n in ET.fromstring((base/'media_codecs.xml').read_bytes()).findall('Include')]
 assert includes==['media_codecs_c2.xml','media_codecs_dolby_audio.xml']
 assert not list(ET.fromstring(patched).iter('Include'))
 assert not list(ET.fromstring((base/'media_codecs_dolby_audio.xml').read_bytes()).iter('Include'))
 performance=codec_map(ET.fromstring((base/'media_codecs_performance.xml').read_bytes()))
 for name,(d,n)in performance.items():
  if name not in TARGETS:continue
  assert d=='Encoders' and n.get('update')=='true' and n.get('type')==TARGETS[name]
  assert not any(k in n.attrib for k in ('enabled','domain','variant','minsdk')),name
  assert cm[name][1].get('enabled')=='false'
 assert aliases['OMX.qcom.video.encoder.avc']=='c2.qti.avc.encoder'
 assert aliases['OMX.qcom.video.encoder.hevc']=='c2.qti.hevc.encoder'
 audio=codec_map(ET.fromstring((base/'media_codecs_dolby_audio.xml').read_bytes()))
 assert 'c2.dolby.eac3.decoder' in audio
 # XML shape: all selected entries remain valid update targets, domain-free.
 # PixelOS 17 parser changes attribute::disabled only for explicitly supplied
 # enabled/minsdk, and Codec2InfoBuilder ignores disabled domain-free codecs.
 print(json.dumps({'original_files_verified':verified,'modified_file':'media_codecs_c2.xml','new_sha256':sha(patched),'original_bytes':len(old),'new_bytes':len(patched),'disabled':sorted(TARGETS),'disabled_aliases':sorted(a for a,c in aliases.items()if c in TARGETS),'preserved_other_codecs':sorted(set(cm)-set(TARGETS)),'preserved_audio':sorted(audio),'untouched_includes':includes,'performance_updates_exist_and_do_not_reenable':sorted(set(performance)&set(TARGETS))},indent=2))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 p.add_argument('base',type=P,help='directory of exact R7 vendor/etc media XML')
 p.add_argument('output',type=P)
 a=p.parse_args()
 assert not a.output.exists() and a.output.resolve()!=(a.base/'media_codecs_c2.xml').resolve()
 data=patch((a.base/'media_codecs_c2.xml').read_bytes())
 audit(a.base,data)
 a.output.write_bytes(data)
