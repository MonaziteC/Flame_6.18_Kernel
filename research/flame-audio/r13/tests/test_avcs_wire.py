#!/usr/bin/env python3
"""R13 independent offline wire fixture test against the authorized existing
vendor image. Never creates a packet on disk or sends any command to a device.
Usage: python3 test_avcs_wire.py <ACK tree> <authorized original asset>
"""
import argparse, ctypes as C, errno, hashlib, struct, subprocess, tempfile
from pathlib import Path
parser=argparse.ArgumentParser()
parser.add_argument('source',type=Path,help='integrated R13 ACK source tree')
parser.add_argument('asset',type=Path,help='authorized exact existing Global_cal.acdb file')
args=parser.parse_args()
d=args.source/'sound/soc/qcom/qdsp6'
raw=args.asset.read_bytes()
assert len(raw)==39588 and raw[:8]==b'QCMSNDDB'
assert hashlib.sha256(raw).hexdigest()=='7ecf68c09283be49e294e7a6f983329a6416b2250e4beac3d37c8d31f0f0adc9'
off=32; sections={}
while off<len(raw):
 assert len(raw)-off>=12
 name,size=struct.unpack_from('<8sI',raw,off);off+=12
 assert name not in sections and size<=len(raw)-off
 sections[name]=raw[off:off+size];off+=size
assert off==len(raw)
lut=sections[b'GPROPLUT'];pool=sections[b'DATAPOOL'];count=struct.unpack_from('<I',lut)[0]
assert len(lut)==4+count*8
props={}; spans=[]
for key,pos in struct.iter_unpack('<II',lut[4:]):
 assert key not in props and pos<=len(pool)-4
 n=struct.unpack_from('<I',pool,pos)[0]
 assert n<=len(pool)-pos-4 and all(not(pos<p1 and p0<pos+n+4) for p0,p1 in spans)
 spans.append((pos,pos+n+4));props[key]=pool[pos+4:pos+4+n]
blob=props[0x132ac]; old=props[0x131a7]; afe=props[0x130de]
assert len(blob)==4060 and len(old)==1304 and len(afe)==1964
assert hashlib.sha256(blob).hexdigest()=='471cfdf690de2705b6d0ee643b25cad72048c71eba9ccc8ef504a84f893d95bf'
nrec=struct.unpack_from('<I',blob)[0];assert nrec==65
pos=4; ids=set();cfgs=set();num_mod=empty=0;routes=set()
for _ in range(nrec):
 assert len(blob)-pos>=16
 ver,tid,cfg,nmod=struct.unpack_from('<4I',blob,pos);pos+=16
 assert ver==2 and tid not in ids and nmod<=(len(blob)-pos)//8
 ids.add(tid);cfgs.add(cfg);num_mod+=nmod;empty+=(nmod==0)
 if tid in (0x10000ccc,0x10001ccc):
  assert cfg==2 and nmod==1
  mod,word=struct.unpack_from('<II',blob,pos)
  assert mod==0x10027053 and (word&0xffff)==0
  routes.add(tid)
 pos+=8*nmod
assert pos==len(blob) and cfgs=={1,2,4,8,9} and num_mod==377 and empty==1 and len(routes)==2
print('PASS independent private vendor parse: 4060B /65 v2 topologies /377 modules /1 empty /confirmed RX+TX')
pre=r'''
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <errno.h>
#include <string.h>
#include <assert.h>
#include <openssl/sha.h>
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32;
#define SHA256_DIGEST_SIZE 32
#define APR_SEQ_CMD_HDR_FIELD 0x0250U
#define APR_SVC_ADSP_CORE 3U
#define APR_DOMAIN_APPS 5U
#define APR_DOMAIN_ADSP 4U
struct apr_hdr {u16 hdr_field,pkt_size;u8 src_svc,src_domain;u16 src_port;u8 dest_svc,dest_domain;u16 dest_port;u32 token,opcode;} __attribute__((packed));
static void sha256(const u8 *p,unsigned int n,u8*out){SHA256(p,n,out);}
static void put_unaligned_le16(u16 v,u8 *p){p[0]=v;p[1]=v>>8;}
static void put_unaligned_le32(u32 v,u8 *p){p[0]=v;p[1]=v>>8;p[2]=v>>16;p[3]=v>>24;}
static u16 get_unaligned_le16(const u8 *p){return (u16)(p[0]|(u16)p[1]<<8);}
static u32 get_unaligned_le32(const u8 *p){return (u32)p[0]|(u32)p[1]<<8|(u32)p[2]<<16|(u32)p[3]<<24;}
'''
header='\n'.join(l for l in (d/'flame-avcs-wire-fixture.h').read_text().splitlines() if not l.startswith('#include'))
src='\n'.join(l for l in (d/'flame-avcs-wire-fixture.c').read_text().splitlines() if not l.startswith('#include'))
with tempfile.TemporaryDirectory(prefix='wiretest-') as tmp:
 p=Path(tmp)/'wire.c';p.write_text(pre+'\n'+header+'\n'+src)
 so=Path(tmp)/'wire.so'
 subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-fPIC','-shared','-fsanitize=undefined','-fno-sanitize-recover=all',str(p),'-lcrypto','-o',str(so)],check=True)
 dll=C.CDLL(str(so))
 enc=dll.flame_avcs_v3_wire_fixture_build;enc.argtypes=[C.c_void_p,C.c_size_t,C.c_void_p,C.c_size_t];enc.restype=C.c_int
 dec=dll.flame_avcs_v3_wire_fixture_check;dec.argtypes=[C.c_void_p,C.c_size_t];dec.restype=C.c_int
 original=C.create_string_buffer(blob,len(blob)); frame=C.create_string_buffer(4098);frame[4096:]=b'\xee\xee'
 assert enc(original,len(blob),frame,4096)==4096
 assert frame[4096:]==b'\xee\xee' and dec(frame,4096)==0
 hdr=struct.unpack_from('<HHBBHBBH6I',frame.raw)
 assert hdr==(0x250,4096,3,5,0,3,4,0,0,0x12923,0,0,0,4060)
 assert frame[36:4096]==blob
 expected=struct.pack('<HHBBHBBH6I',0x250,4096,3,5,0,3,4,0,0,0x12923,0,0,0,4060)+blob
 assert frame[:4096]==expected
 print('PASS byte-for-byte independent stock APR 36B header / 4060B property =4096B; reserved addresses and handle zero')
 # Every single header byte perturbation rejected by field parser.
 for i in range(36):
  bad=bytearray(expected);bad[i]^=1
  buf=C.create_string_buffer(bytes(bad),4096)
  assert dec(buf,4096)==-errno.EPROTO,i
 # Every payload byte perturbation rejected by actual SHA-256, no dummy digest.
 for i in range(len(blob)):
  bad=bytearray(expected);bad[i+36]^=1
  buf=C.create_string_buffer(bytes(bad),4096)
  assert dec(buf,4096)==-errno.EKEYREJECTED,i
 # Reject truncation, overflow lengths, wrong property and mutated verified-size input.
 for n in [0,1,20,35,36,1340,2000,4095,4097]:
  assert dec(frame,n)==-errno.EMSGSIZE
 assert dec(None,4096)==-errno.EINVAL
 # On failed build no output bytes changed.
 saved=frame.raw
 for b in (old,afe,blob[:-1],blob+b'\0'):
  inp=C.create_string_buffer(b,len(b))
  assert enc(inp,len(b),frame,4096)==-errno.EMSGSIZE and frame.raw==saved
 wrong=bytearray(blob);wrong[0]^=1
 inp=C.create_string_buffer(bytes(wrong),len(wrong))
 assert enc(inp,len(wrong),frame,4096)==-errno.EKEYREJECTED and frame.raw==saved
 for n in (0,35,1340,4095):
  assert enc(original,len(blob),frame,n)==-errno.EMSGSIZE and frame.raw==saved
 assert enc(None,len(blob),frame,4096)==-errno.EINVAL and frame.raw==saved
 assert enc(original,len(blob),None,4096)==-errno.EINVAL
 # Intentional overlap must produce the identical packet, not alter blob.
 overlapped=C.create_string_buffer(4098); overlapped[:4060]=blob;overlapped[4096:]=b'\xee\xee'
 assert enc(overlapped,len(blob),overlapped,4096)==4096
 assert overlapped[:4096]==expected and overlapped[4096:]==b'\xee\xee' and dec(overlapped,4096)==0
 print('PASS 36 header and 4060 payload mutation negatives, 21 argument/property negatives, exact overlapping encode')
 print('No data packets written to disk or sent; no DMA allocated or map/handle supplied.')

