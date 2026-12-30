// SPDX-License-Identifier: BSD-3-Clause
// Bounded normal SSC accel client. No FastRPC, persist, sysfs writes, HAL changes.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <limits.h>
#include <linux/qrtr.h>
#include <math.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/utsname.h>
#include <time.h>
#include <unistd.h>
#ifdef __ANDROID__
#include <sys/system_properties.h>
#endif
#ifndef AF_QIPCRTR
#define AF_QIPCRTR 42
#endif
#define SSC_SERVICE 400u
#define SSC_VERSION_INSTANCE 1u
#define MAX_DGRAM 12288u
#define LOOKUP_LO UINT64_C(0xabababababababab)
#define LOOKUP_HI UINT64_C(0xabababababababab)
struct uid { uint64_t lo,hi; };
struct slice { const uint8_t *p;size_t n; };
struct field { uint32_t id,wire;uint64_t x;struct slice b; };
struct buffer { uint8_t b[256];size_t n;bool bad; };
struct qmi { uint8_t type;uint16_t txn,id;struct slice fields; };
struct result { bool ack;uint16_t result,error;bool id_valid, sns_valid;uint64_t client;int32_t sns_result; };
struct state { struct uid filter, candidate;unsigned count,samples;uint64_t last;float first[3],span;bool matching_type,suid_event,bad; };
static volatile sig_atomic_t stopped;
static void stop(int sig){ (void)sig; stopped=1; }
static uint16_t le16(const uint8_t*p){return (uint16_t)(p[0]|((uint16_t)p[1]<<8));}
static uint32_t le32(const uint8_t*p){return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);}
static uint64_t le64(const uint8_t*p){return le32(p)|(uint64_t)le32(p+4)<<32;}
static void wr16(uint8_t*p,uint16_t v){p[0]=(uint8_t)v;p[1]=(uint8_t)(v>>8);}
static void wr32(uint8_t*p,uint32_t v){for(unsigned i=0;i<4;i++)p[i]=(uint8_t)(v>>(8*i));}
static void wr64(uint8_t*p,uint64_t v){for(unsigned i=0;i<8;i++)p[i]=(uint8_t)(v>>(8*i));}
static int64_t now_ms(void){struct timespec t;if(clock_gettime(CLOCK_MONOTONIC,&t))return -1;return (int64_t)t.tv_sec*1000+t.tv_nsec/1000000;}
static int fail(const char*s){fprintf(stderr,"STOP %s errno=%d (%s)\n",s,errno,strerror(errno));return 1;}
static bool eq(struct uid a,struct uid b){return a.lo==b.lo&&a.hi==b.hi;}
static bool nonzero(struct uid a){return a.lo||a.hi;}
static void push(struct buffer*b,const void*p,size_t n){if(b->bad||n>sizeof b->b-b->n){b->bad=true;return;}memcpy(b->b+b->n,p,n);b->n+=n;}
static void pv(struct buffer*b,uint64_t x){uint8_t t[10];size_t n=0;do{t[n++]=(uint8_t)(x&127)|(x>=128?128:0);x>>=7;}while(x);push(b,t,n);}
static void putvar(struct buffer*b,unsigned id,uint64_t v){pv(b,(uint64_t)id<<3);pv(b,v);}
static void put32(struct buffer*b,unsigned id,uint32_t v){uint8_t t[4];wr32(t,v);pv(b,(id<<3)|5u);push(b,t,4);}
static void put64(struct buffer*b,unsigned id,uint64_t v){uint8_t t[8];wr64(t,v);pv(b,(id<<3)|1u);push(b,t,8);}
static void putbytes(struct buffer*b,unsigned id,const void*p,size_t n){pv(b,(id<<3)|2u);pv(b,n);push(b,p,n);}
static void nested(struct buffer*b,unsigned id,const struct buffer*a){if(a->bad)b->bad=true;else putbytes(b,id,a->b,a->n);}
static struct buffer envelope(struct uid uid,uint32_t mid,const struct buffer*payload,bool stream){
 struct buffer out={0},suid={0},susp={0},req={0},batch={0};
 put64(&suid,1,uid.lo);put64(&suid,2,uid.hi);nested(&out,1,&suid);
 put32(&out,2,mid);putvar(&susp,1,1);putvar(&susp,2,1);nested(&out,3,&susp); // APSS/no wakeup
 if(stream){putvar(&batch,1,0);nested(&req,1,&batch);}
 if(payload)nested(&req,2,payload);
 nested(&out,4,&req);return out;
}
static struct buffer lookup_request(void){
 struct buffer p={0};const struct uid u={LOOKUP_LO,LOOKUP_HI};putbytes(&p,1,"accel",5);putvar(&p,2,0);putvar(&p,3,1);return envelope(u,512,&p,false);
}
static struct buffer accel_request(struct uid u){
 struct buffer p={0};float rate=10.0f;uint32_t bits;memcpy(&bits,&rate,sizeof bits);put32(&p,1,bits);return envelope(u,513,&p,true);
}
static int take(struct slice*s,size_t n,struct slice*out){if(n>s->n)return -1;*out=(struct slice){s->p,n};s->p+=n;s->n-=n;return 0;}
static int getv(struct slice*s,uint64_t*x){*x=0;for(unsigned i=0;i<10;i++){
 if(!s->n)return -1;uint8_t c=*s->p++;s->n--;
 if(i==9&&(c&254))return -1;*x|=(uint64_t)(c&127)<<(7*i);
 if(!(c&128))return 0;}return -1;}
static int next(struct slice*s,struct field*f){
 uint64_t k,n;memset(f,0,sizeof *f);if(!s->n)return 0;
 if(getv(s,&k)||!(k>>3)||(k>>3)>0x1fffffff)return -1;
 f->id=(uint32_t)(k>>3);f->wire=(uint32_t)(k&7);
 switch(f->wire){
 case 0:if(getv(s,&f->x))return -1;break;
 case 1:if(take(s,8,&f->b))return -1;f->x=le64(f->b.p);break;
 case 2:if(getv(s,&n)||n>SIZE_MAX||take(s,(size_t)n,&f->b))return -1;break;
 case 5:if(take(s,4,&f->b))return -1;f->x=le32(f->b.p);break;
 default:return -1;
 }return 1;
}
static int uid_decode(struct slice s,struct uid*u){
 struct field f;unsigned seen=0;int n;*u=(struct uid){0};
 while((n=next(&s,&f))>0){if(f.id==1||f.id==2){
  unsigned bit=1u<<(f.id-1);if(f.wire!=1||(seen&bit))return -1;seen|=bit;
  if(f.id==1)u->lo=f.x;else u->hi=f.x;}}
 return n<0||seen!=3?-1:0;
}
static int suid_event(struct slice s,struct state*st){
 struct field f;int n;bool type=false;unsigned cnt=0;struct uid found={0};
 while((n=next(&s,&f))>0){
  if(f.id==1){if(type||f.wire!=2)return -1;type=true;
   if((f.b.n!=5&&f.b.n!=6)||memcmp(f.b.p,"accel",5)||(f.b.n==6&&f.b.p[5]))return -1;}
  else if(f.id==2){struct uid u;if(f.wire!=2||uid_decode(f.b,&u)||!nonzero(u)||eq(u,(struct uid){LOOKUP_LO,LOOKUP_HI}))return -1;
   if(!cnt){found=u;cnt=1;}else if(!eq(u,found))cnt=2;}
 }
 if(n<0||!type)return -1;
 st->suid_event=true;
 if(cnt){
  if(!st->count){st->candidate=found;st->count=cnt;}
  else if(cnt>1||!eq(st->candidate,found))st->count=2;
 }
 return 0;
}
static int append_sample(float out[3],unsigned *n,uint32_t b){
 float f;memcpy(&f,&b,sizeof f);if(*n>=3||!isfinite(f)||fabsf(f)>1000)return -1;out[(*n)++]=f;return 0;}
static int accel_sample(struct slice s,uint64_t ts,struct state*st){
 float v[3];unsigned count=0,status=UINT_MAX;struct field f;int n;
 while((n=next(&s,&f))>0){
  if(f.id==1){if(f.wire==5){if(append_sample(v,&count,(uint32_t)f.x))return -1;}
   else if(f.wire==2){if(f.b.n%4)return -1;for(size_t i=0;i<f.b.n;i+=4)if(append_sample(v,&count,le32(f.b.p+i)))return -1;}else return -1;}
  else if(f.id==2){if(f.wire||f.x>3||status!=UINT_MAX)return -1;status=(unsigned)f.x;}}
 if(n<0||count!=3||status==UINT_MAX||!ts)return -1;
 if(st->samples&&ts<=st->last)return -1;st->last=ts;
 if(!st->samples)memcpy(st->first,v,sizeof v);
 for(unsigned i=0;i<3;i++){float d=fabsf(v[i]-st->first[i]);if(d>st->span)st->span=d;}
 st->samples++;
 printf("ACCEL timestamp=%" PRIu64 " x=%+.5f y=%+.5f z=%+.5f status=%u\n",ts,v[0],v[1],v[2],status);
 return 0;
}
static int single_event(struct slice s,bool stream,struct state*st){
 struct field f;int n;uint32_t id=0;uint64_t ts=0;unsigned have=0;struct slice payload={0};
 while((n=next(&s,&f))>0){
  if(f.id>3)continue;unsigned bit=1u<<(f.id-1);if(have&bit)return -1;have|=bit;
  if(f.id==1){if(f.wire!=5)return -1;id=(uint32_t)f.x;}
  if(f.id==2){if(f.wire!=1)return -1;ts=f.x;}
  if(f.id==3){if(f.wire!=2)return -1;payload=f.b;}
 }
 if(n<0||have!=7)return -1;
 if(id==130){fprintf(stderr,"SSC_STD_ERROR_EVENT\n");return -1;}
 if(!stream&&id==768)return suid_event(payload,st);
 if(stream&&id==1025)return accel_sample(payload,ts,st);
 return 0;
}
static int decode_report(struct slice s,bool stream,struct state*st){
 struct field f;int n;struct uid got={0};bool have=false;struct slice events[128];size_t ec=0;
 while((n=next(&s,&f))>0){
  if(f.id==1){if(have||f.wire!=2||uid_decode(f.b,&got))return -1;have=true;}
  else if(f.id==2){if(f.wire!=2||ec>=128)return -1;events[ec++]=f.b;}}
 if(n<0||!have)return -1;
 if(!eq(st->filter,got))return 0; // other queued indications ignored, never counted
 for(size_t i=0;i<ec;i++)if(single_event(events[i],stream,st))return -1;
 return 0;
}
static int qmi_decode(const uint8_t*p,size_t n,struct qmi*q){
 if(n<7||le16(p+5)!=n-7)return -1;
 *q=(struct qmi){p[0],le16(p+1),le16(p+3),{p+7,n-7}};return 0;
}
static int tlv_next(struct slice*s,uint8_t*tag,struct slice*v){
 if(!s->n)return 0;if(s->n<3)return -1;*tag=s->p[0];size_t n=le16(s->p+1);s->p+=3;s->n-=3;
 return take(s,n,v)?-1:1;
}
static int qmi_result(struct slice s,struct result*r){
 struct slice v;uint8_t tag;int n;*r=(struct result){0};
 while((n=tlv_next(&s,&tag,&v))>0){
  if(tag==2){if(r->ack||v.n!=4)return -1;r->ack=true;r->result=le16(v.p);r->error=le16(v.p+2);}
  else if(tag==0x10){if(r->id_valid||v.n!=8)return -1;r->id_valid=true;r->client=le64(v.p);}
  else if(tag==0x11){if(r->sns_valid||v.n!=4)return -1;r->sns_valid=true;r->sns_result=(int32_t)le32(v.p);}}
 return n<0||!r->ack?-1:0;
}
static int qmi_report(struct slice s,uint64_t expected,struct slice*out){
 struct slice v;uint8_t tag;int n;bool cid=false,payload=false;uint64_t got=0;
 while((n=tlv_next(&s,&tag,&v))>0){
  if(tag==1){if(cid||v.n!=8)return -1;cid=true;got=le64(v.p);}
  else if(tag==2){if(payload||v.n<2||le16(v.p)!=v.n-2)return -1;payload=true;*out=(struct slice){v.p+2,v.n-2};}}
 return n<0||!cid||!payload?-1:got!=expected?1:0;
}
#ifndef HOST_FIXTURE
static int qrtr_socket(struct sockaddr_qrtr*local){
 int fd=socket(AF_QIPCRTR,SOCK_DGRAM|SOCK_CLOEXEC|SOCK_NONBLOCK,0);if(fd<0)return -1;
 socklen_t l=sizeof *local;if(getsockname(fd,(struct sockaddr*)local,&l)||l!=sizeof *local||local->sq_family!=AF_QIPCRTR){close(fd);errno=EPROTO;return -1;}
 local->sq_port=0;
 if(bind(fd,(struct sockaddr*)local,sizeof *local)){int e=errno;close(fd);errno=e;return -1;}return fd;
}
static int send_pkt(int fd,const struct sockaddr_qrtr *dst,const void*p,size_t n){
 ssize_t w=sendto(fd,p,n,MSG_DONTWAIT,(const struct sockaddr*)dst,sizeof *dst);
 if(w<0)return -1;if((size_t)w!=n){errno=EIO;return -1;}return 0;
}
static ssize_t recv_pkt(int fd,uint8_t *p,size_t cap,struct sockaddr_qrtr *src,int64_t until){
 for(;;){if(stopped){errno=EINTR;return -1;}int64_t at=now_ms();if(at<0)return -1;int64_t remain=until-at;if(remain<=0){errno=ETIMEDOUT;return -1;}
  struct pollfd f={fd,POLLIN,0};int rc=poll(&f,1,(int)remain);
  if(rc==0){errno=ETIMEDOUT;return -1;}if(rc<0){if(errno==EINTR)continue;return -1;}
  if(f.revents!=POLLIN){errno=EIO;return -1;}
  socklen_t sl=sizeof *src;ssize_t n=recvfrom(fd,p,cap,MSG_TRUNC|MSG_DONTWAIT,(struct sockaddr*)src,&sl);
  if(n<0&&errno==EAGAIN)continue;if(n<0)return -1;
  if((size_t)n>cap||sl!=sizeof *src||src->sq_family!=AF_QIPCRTR){errno=EPROTO;return -1;}return n;
 }
}
static int locate(struct sockaddr_qrtr*dest){
 struct sockaddr_qrtr local={0};int s=qrtr_socket(&local);if(s<0)return fail("native AF_QIPCRTR socket/permission");
 struct sockaddr_qrtr ctrl={AF_QIPCRTR,local.sq_node,QRTR_PORT_CTRL};
 uint8_t req[20]={0};wr32(req,QRTR_TYPE_NEW_LOOKUP);wr32(req+4,SSC_SERVICE);
 if(send_pkt(s,&ctrl,req,sizeof req)){close(s);return fail("filtered QRTR lookup");}
 unsigned count=0;bool done=false,bad=false;int64_t until=now_ms()+3000;
 while(!done){uint8_t b[20];struct sockaddr_qrtr src={0};ssize_t n=recv_pkt(s,b,sizeof b,&src,until);
  if(n<0)break;if(n!=20||src.sq_node!=local.sq_node||src.sq_port!=QRTR_PORT_CTRL||le32(b)!=QRTR_TYPE_NEW_SERVER){bad=true;break;}
  uint32_t service=le32(b+4),inst=le32(b+8),node=le32(b+12),port=le32(b+16);
  if(!service&&!inst&&!node&&!port){done=true;break;}
  if(service!=SSC_SERVICE||inst!=SSC_VERSION_INSTANCE||node==local.sq_node||!port||port>=QRTR_PORT_CTRL){bad=true;break;}
  printf("SSC_SERVICE id=400 version=1 instance=0 node=%u port=%u\n",node,port);
  if(!count){*dest=(struct sockaddr_qrtr){AF_QIPCRTR,node,port};count=1;}
  else if(dest->sq_node!=node||dest->sq_port!=port)count=2;
 }
 wr32(req,QRTR_TYPE_DEL_LOOKUP);(void)send_pkt(s,&ctrl,req,sizeof req);close(s);
 if(!done||bad||count!=1){fprintf(stderr,"STOP unique remote SSC endpoint missing: count=%u lookup_complete=%d protocol_error=%d\n",count,done,bad);return 1;}
 return 0;
}
static int send_ssc(int fd,const struct sockaddr_qrtr *dest,uint16_t txn,struct buffer b){
 if(b.bad||b.n>1000){errno=EINVAL;return -1;}uint8_t p[272]={0};p[0]=0;wr16(p+1,txn);wr16(p+3,0x20);
 wr16(p+5,(uint16_t)(5+b.n));p[7]=1;wr16(p+8,(uint16_t)(b.n+2));wr16(p+10,(uint16_t)b.n);memcpy(p+12,b.b,b.n);
 return send_pkt(fd,dest,p,12+b.n);
}
static int run_stage(int fd,const struct sockaddr_qrtr*d,uint16_t txn,struct buffer req,bool sample,struct state*st,int budget){
 if(send_ssc(fd,d,txn,req))return fail("SSC normal request");
 printf("SSC_SENT txn=%u stage=%s\n",txn,sample?"accel_stream_10Hz":"accel_suid_once");
 bool ack=false,client_known=false;uint64_t client=0;int64_t until=now_ms()+budget;
 while(!stopped){
  uint8_t p[MAX_DGRAM];struct sockaddr_qrtr src={0};ssize_t n=recv_pkt(fd,p,sizeof p,&src,until);
  if(n<0){if(errno==ETIMEDOUT)break;return fail("SSC receive");}
  if(src.sq_node!=d->sq_node||src.sq_port!=d->sq_port)continue;
  struct qmi q;if(qmi_decode(p,(size_t)n,&q))return fail("invalid QMI frame");
  if(q.type==2&&q.txn==txn&&q.id==0x20){
   struct result r;if(ack||qmi_result(q.fields,&r))return fail("invalid QMI response");
   printf("SSC_ACK txn=%u qmi_result=%u error=%u sns_result=%" PRId32 " client_id_present=%d\n",txn,r.result,r.error,r.sns_result,r.id_valid);
   if(r.result||r.error||(r.sns_valid&&r.sns_result))return 1;
   ack=true;client_known=r.id_valid;client=r.client;
  } else if(q.type==4&&(q.id==0x21||q.id==0x22)&&ack&&client_known){
   struct slice body;int rc=qmi_report(q.fields,client,&body);
   if(rc<0)return fail("bad QMI report");if(rc>0)continue;
   if(decode_report(body,sample,st))return fail("SSC protobuf rejected");
  }
  if(!sample&&st->count>1)break;
  if(sample&&st->samples>=20)break;
 }
 if(!ack||!client_known){fprintf(stderr,"STOP QMI response/client id not established\n");return 1;}
 if(!sample){
  if(!st->suid_event||st->count!=1){fprintf(stderr,"STOP accel SUID count=%u event=%d\n",st->count,st->suid_event);return 1;}
  printf("ACCEL_SUID lo=%016" PRIx64 " hi=%016" PRIx64 "\n",st->candidate.lo,st->candidate.hi);
 } else if(st->samples<3){fprintf(stderr,"STOP fewer than 3 timestamped accel samples (%u)\n",st->samples);return 1;}
 return 0;
}
static int disable_stream(int fd,const struct sockaddr_qrtr*d,struct uid uid){
 // Close client even if the disable acknowledgement is absent. No blind retries.
 struct buffer b=envelope(uid,10,NULL,false);
 if(send_ssc(fd,d,3,b))return 1;
 bool was_stopped=stopped;stopped=0;int64_t until=now_ms()+900;int ret=1;
 while(!stopped){
  uint8_t pkt[MAX_DGRAM];struct sockaddr_qrtr src={0};ssize_t n=recv_pkt(fd,pkt,sizeof pkt,&src,until);if(n<0)break;
  if(src.sq_node!=d->sq_node||src.sq_port!=d->sq_port)continue;
  struct qmi q;if(qmi_decode(pkt,(size_t)n,&q)||q.type!=2||q.txn!=3||q.id!=0x20)continue;
  struct result r;if(!qmi_result(q.fields,&r)&&!r.result&&!r.error&&(!r.sns_valid||!r.sns_result)){ret=0;break;}
 }
 stopped=was_stopped||stopped;return ret;
}
int main(int argc,char**argv){
 bool sample=argc==2&&!strcmp(argv[1],"--accel");
 if(argc!=2||(!sample&&strcmp(argv[1],"--discover"))){fprintf(stderr,"usage: flame_ssc_probe --discover | --accel\n");return 64;}
 struct utsname u;if(uname(&u))return fail("uname");
 char device[PROP_VALUE_MAX]={0},vendor[PROP_VALUE_MAX]={0};
#ifdef __ANDROID__
 __system_property_get("ro.product.device",device);__system_property_get("ro.product.vendor.device",vendor);
#endif
 printf("device=%s vendor_device=%s kernel=%s uid=%u\n",device,vendor,u.release,geteuid());
 if((strcmp(device,"flame")&&strcmp(vendor,"flame"))||strncmp(u.release,"6.18.",5)){
  fprintf(stderr,"STOP not the scoped Flame 6.18 kernel\n");return 1;}
 int sec=open("/sys/fs/selinux/enforce",O_RDONLY|O_CLOEXEC);char enforce=0;
 if(sec<0||read(sec,&enforce,1)!=1||enforce!='1'){if(sec>=0)close(sec);fprintf(stderr,"STOP unable to prove Enforcing, no permissions changed\n");return 1;}close(sec);
 struct sigaction sa={.sa_handler=stop};sigemptyset(&sa.sa_mask);sigaction(SIGINT,&sa,NULL);sigaction(SIGTERM,&sa,NULL);
 struct sockaddr_qrtr d={0},local={0};if(locate(&d))return 1;
 if(stopped)return 1;
 int fd=qrtr_socket(&local);if(fd<0)return fail("SSC socket");
 struct state lookup={.filter={LOOKUP_LO,LOOKUP_HI}};
 int rc=run_stage(fd,&d,1,lookup_request(),false,&lookup,3500);
 if(!rc&&sample&&!stopped){
  struct state motion={.filter=lookup.candidate};puts("ACCEL stream requested for at most 5s; gently tilt phone now");
  rc=run_stage(fd,&d,2,accel_request(lookup.candidate),true,&motion,5000);
  int cleanup=disable_stream(fd,&d,lookup.candidate);
  printf("ACCEL_SUMMARY samples=%u max_axis_delta_m_s2=%.5f disable_ack=%s\n",motion.samples,motion.span,cleanup?"not_observed":"yes");
  if(cleanup)rc=1;
 }
 close(fd);
 printf("CLIENT_CLOSED rc=%d (temporary QRTR subscription released)\n",rc);
 return stopped?1:rc;
}
#else
// Host fixture: independent hard-coded wire examples from public proto tags.
static void require(bool v,const char*s){if(!v){fprintf(stderr,"FAIL %s\n",s);exit(1);}}
int main(void){
 const uint8_t expected[]={0x0a,0x12,0x09,0xab,0xab,0xab,0xab,0xab,0xab,0xab,0xab,0x11,0xab,0xab,0xab,0xab,0xab,0xab,0xab,0xab,0x15,0x00,0x02,0x00,0x00,0x1a,0x04,0x08,0x01,0x10,0x01,0x22,0x0d,0x12,0x0b,0x0a,0x05,0x61,0x63,0x63,0x65,0x6c,0x10,0x00,0x18,0x01};
 struct buffer b=lookup_request();require(!b.bad&&b.n==sizeof expected&&!memcmp(b.b,expected,b.n),"official proto lookup bytes");
 const uint8_t uidpayload[]={0x0a,5,'a','c','c','e','l',0x12,18,9,1,0,0,0,0,0,0,0,17,2,0,0,0,0,0,0,0};
 struct state st={0};require(!suid_event((struct slice){uidpayload,sizeof uidpayload},&st)&&st.count==1&&st.candidate.lo==1&&st.candidate.hi==2,"one SUID decode");
 require(suid_event((struct slice){uidpayload,sizeof uidpayload-1},&st)<0,"truncated SUID reject");
 const uint8_t packed[]={0x0a,12,0,0,0,0,0,0,0,0,0,0,0x1c,0x41,0x10,3};
 require(!accel_sample((struct slice){packed,sizeof packed},100,&st)&&st.samples==1,"packed sensor event");
 require(accel_sample((struct slice){packed,sizeof packed},100,&st)<0,"duplicate timestamp reject");
 uint8_t bad[sizeof packed];memcpy(bad,packed,sizeof bad);bad[4]=0x80;bad[5]=0x7f;require(accel_sample((struct slice){bad,sizeof bad},101,&st)<0,"infinity reject");
 const uint8_t response[]={2,1,0,0x20,0,18,0,2,4,0,0,0,0,0,0x10,8,0,4,0,0,0,0,0,0,0};
 struct qmi q;struct result r;
 require(!qmi_decode(response,sizeof response,&q)&&!qmi_result(q.fields,&r)&&r.client==4&&r.ack,"QMI ack decode");
 require(qmi_decode(response,sizeof response-1,&q)<0,"bad frame length");
 const uint8_t malformed[]={1,8,0,4,0,0,0,0,0,0,0,2,3,0,9,0,0};
 struct slice report;require(qmi_report((struct slice){malformed,sizeof malformed},4,&report)<0,"TLV inner array size reject");
 struct buffer core=accel_request((struct uid){1,2});require(!core.bad&&core.n>35,"stream encoder");
 puts("HOST fixtures PASS; synthetic bytes are not hardware evidence");return 0;
}
#endif
