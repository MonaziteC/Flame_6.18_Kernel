#!/usr/bin/env python3
"""Device-independent wire fixtures, including real control-flow from the Android entrypoint."""
from pathlib import Path
import ctypes as C, struct as S, subprocess as sp, tempfile, os
root=Path(__file__).resolve().parent
def rv(x):
 b=b''
 while x>127:b+=bytes([(x&127)|128]);x>>=7
 return b+bytes([x])
def field(k,v):return rv(k*8+2)+rv(len(v))+v
def u32(i,x):return rv(i*8+5)+S.pack('<I',x)
def u64(i,x):return rv(i*8+1)+S.pack('<Q',x)
def vv(i,x):return rv(i*8)+rv(x)
def tlv(k,b):return bytes([k])+S.pack('<H',len(b))+b
def frame(typ,id,b,txn=1):return S.pack('<BHHH',typ,txn,id,len(b))+b
def uid(lo,hi):return u64(1,lo)+u64(2,hi)
LOOK=uid(0xabababababababab,0xabababababababab)
def ack(client=12,result=0,error=0):return frame(2,0x20,tlv(2,S.pack('<HH',result,error))+tlv(16,S.pack('<Q',client)))
def out_ev(sid,events,client=12):
 b=field(1,sid)+b''.join(field(2,u32(1,id)+u64(2,t)+field(3,p)) for id,t,p in events)
 return frame(4,0x21,tlv(1,S.pack('<Q',client))+tlv(2,S.pack('<H',len(b))+b),0)
def evt(kind,ry,client=12):return out_ev(LOOK,[(768,100,field(1,kind)+b''.join(field(2,s) for s in ry))],client)
def sample(sid,items,client=12):
 return out_ev(sid,[(1025,t,field(1,S.pack('<3f',*xyz))+vv(2,st)) for t,xyz,st in items],client)
tmp=tempfile.TemporaryDirectory(dir=root);d=Path(tmp.name)
gate=(root/'flame_ssc_gate.c').read_text()
frag=gate[gate.index('#define SQ_SNAPSHOT'):gate.index('static int publish(')]
frag=frag[:frag.index('static bool link_live(')]+frag[frag.index('/* A small diagnostic'):]
(d/'host.c').write_text('''
#define _GNU_SOURCE
#define SQ_FIXTURE
#include "ssc_suid_query.h"
#include <stdio.h>
#include <stdlib.h>
#define ANDROID_LOG_WARN 1
#define ANDROID_LOG_INFO 2
#define TAG "SSC"
static inline void __android_log_print(int pr,const char *t,const char *fmt,...){(void)pr;(void)t;(void)fmt;}
struct ctx {struct sockaddr_qrtr endpoint;};
typedef void (*snapshotter)(const char*,const char*);static snapshotter cb;
typedef int (*transmitter)(int,int,const unsigned char*,unsigned);static transmitter tx;
typedef int (*receiver)(int,unsigned char*,unsigned);static receiver rx;
typedef int (*guarder)(void);static guarder guard;
static unsigned ticks;static int ports;static unsigned closes;static bool closed[10];
static int __system_property_set(const char*k,const char*v){cb(k,v);return 0;}
static int64_t monotonic_ms(void*v){(void)v;return (int64_t)ticks;}
static bool link_live(struct ctx*c){(void)c;return guard()!=0;}
static int sq_begin(const struct sockaddr_qrtr*d,struct sq_buf b){
 (void)d;int f=++ports;if(f>5||b.bad)abort();if(tx(f,1,b.b,b.n))return -1;return f;
}
static void sq_recv(struct sq_lane*l,int fd,unsigned kind,const struct sockaddr_qrtr*d){
 (void)d;unsigned char b[12288];int n=rx(fd,b,sizeof b);if(n<0||closed[fd])abort();if(n)sq_feed(l,kind,b,n);
}
static int sq_send(int fd,const struct sockaddr_qrtr*d,struct sq_buf b,unsigned txn){
 (void)d;if(closed[fd])abort();return tx(fd,txn,b.b,b.n);
}
static int fake_close(int f){if(f<=0||f>ports||closed[f])abort();closed[f]=true;closes++;return 0;}
#define close fake_close
static int fake_poll(struct pollfd*p,nfds_t n,int ms){
 if(ms<=0)abort();ticks+=(ms<100?ms:100);
 for(nfds_t i=0;i<n;i++)p[i].revents=p[i].fd<0?0:POLLIN;return 1;
}
#define poll fake_poll
'''+frag+'''
int run(snapshotter c,transmitter t,receiver r,guarder g){cb=c;tx=t;rx=r;guard=g;ticks=0;ports=0;closes=0;
 memset(closed,0,sizeof closed);struct ctx ctx={0};return watch_suids(&ctx,18000);}
unsigned time_ms(void){return ticks;}unsigned close_count(void){return closes;}
''')
sp.run(['cc','-shared','-fPIC','-Wall','-Wno-misleading-indentation','-Werror','-O1','-I',str(root),str(d/'host.c'),'-o',str(d/'host.so')],check=True)
m=C.CDLL(str(d/'host.so'))
CB=C.CFUNCTYPE(None,C.c_char_p,C.c_char_p);TX=C.CFUNCTYPE(C.c_int,C.c_int,C.c_int,C.c_void_p,C.c_uint);RX=C.CFUNCTYPE(C.c_int,C.c_int,C.c_void_p,C.c_uint);GUARD=C.CFUNCTYPE(C.c_int)
def envelope(h,id,payload=None,stream=False):
 req=field(1,vv(1,0)) if stream else b''
 if payload is not None:req+=field(2,payload)
 return field(1,h)+u32(2,id)+field(3,vv(1,1)+vv(2,int(id!=512)))+field(4,req)
names=[b'registry',b'accel',b'gyro'];ids=[uid(101+i,200+i) for i in range(3)]
def run(mode):
 msg=[];calls=[];q={};errors=[];props={}
 def transmit(fd,txn,p,n):
  b=C.string_at(p,n);calls.append((fd,txn))
  if fd<4:
   kind=fd-1;name=names[kind];ty=ids[kind]
   expect=envelope(LOOK,512,field(1,name)+vv(2,1)+vv(3,int(fd!=1)));a=ack(fd)
   hit=evt(name,[ty],fd);empty=evt(name,[],fd)
   rr=[a,empty,hit]
   if mode=='early':rr=[hit,a]
   if mode=='empty' and fd==2:rr=[a,empty]
   if mode=='noack' and fd==2:rr=[]
   if mode=='ack_only' and fd==2:rr=[a]
   if mode=='early_noack' and fd==2:rr=[hit]
   if mode=='mismatch' and fd==2:rr=[hit,ack(99)]
   if mode=='reject' and fd==2:rr=[ack(fd,1,42)]
   if mode=='wrong_type' and fd==2:rr=[a,evt(b'gyro',[ty],fd)]
   if mode=='zero' and fd==2:rr=[a,evt(name,[uid(0,0)],fd)]
   if mode=='multiple' and fd==2:rr=[a,evt(name,[ty,ids[2]],fd)]
   if mode=='dsp_error' and fd==2:rr=[a,out_ev(LOOK,[(130,10,vv(1,1))],fd)]
   if mode=='bad_frame' and fd==2:rr=[a,hit[:-1]]
   if mode=='revoke' and fd==2:rr=[a,hit,empty]
   if mode=='revoke' and fd==3:rr=[a,empty,b'',b'',hit]
   q[fd]=list(rr)
  else:
   sid=ids[fd-3]
   expect=envelope(sid,10 if txn==2 else 513,None if txn==2 else u32(1,0x41200000),txn!=2)
   if txn==1:
    samples=[(400,(1,2,3),3),(450,(1.1,2.1,3.1),3),(501,(-0.1,7.8,9.8),3)]
    if mode=='badtime' and fd==4:samples[2]=(450,(1,2,3),2)
    if mode=='nan' and fd==4:samples[2]=(501,(1,float('nan'),3),3)
    if mode=='bad_status' and fd==4:samples[2]=(501,(1,2,3),9)
    r=sample(sid,samples,fd)
    if mode=='wrong_source' and fd==4:r=sample(ids[2],samples,fd)
    if mode=='sample_dup_client' and fd==4:r=sample(sid,samples,21)
    q[fd]=[ack(fd),r] if mode!='early_raw' else [r,ack(fd)]
    if mode=='no_sample' and fd==4:q[fd]=[ack(fd)]
  if b!=expect:errors.append((fd,txn,b.hex(),expect.hex()))
  return 0
 def receive(fd,p,n):
  if not q[fd]:return 0
  b=q[fd].pop(0)
  if len(b)>n:errors.append('too large');return 0
  C.memmove(p,b,len(b));return len(b)
 count=[0]
 def guard():
  count[0]+=1
  return int(not(mode=='guard' and count[0]>2))
 def observe(k,v):
  k=k.decode().split('.')[-1];props[k]=v.decode();msg.append((k,props[k]))
 ok=m.run(CB(observe),TX(transmit),RX(receive),GUARD(guard))
 assert not errors,(mode,errors)
 assert m.time_ms()<=18000,(mode,m.time_ms())
 assert m.close_count()==len([x for x in calls if x[1]==1]),(mode,calls)
 if mode in ('ok','early','early_raw','no_sample','badtime','nan','bad_status','wrong_source','sample_dup_client'):
  assert ok and props['suid_observed']=='ready:r=ok,a=ok,g=ok' and calls.count((4,2))==calls.count((5,2))==1,(mode,props,calls)
  assert props['ssc_gyro'].startswith('ok/3/190/1f5/3/'),(mode,props)
  assert props['ssc_accel'].startswith('ok/3/' if mode in ('ok','early','early_raw') else 'fail/'),(mode,props)
  assert m.time_ms()<=2300,(mode,m.time_ms())
 else:
  assert not ok and len(calls)==3 and 'ssc_gyro' not in props,(mode,calls,props)
  expected={'empty':'empty','revoke':'empty','ack_only':'ack_only','noack':'noack','early_noack':'early_noack','reject':'reject','dsp_error':'dsp_err','mismatch':'wire','wrong_type':'wire','multiple':'wire','zero':'wire','bad_frame':'wire'}
  if mode in expected:assert ('a='+expected[mode]+',') in props['suid_observed'],(mode,props)
 print('PASS',mode,m.time_ms(),props)
for mode in ('ok','early','early_raw','empty','noack','ack_only','early_noack','reject','dsp_error','zero','multiple','wrong_type','bad_frame','mismatch','revoke','guard','no_sample','badtime','nan','bad_status','wrong_source','sample_dup_client'):run(mode)
