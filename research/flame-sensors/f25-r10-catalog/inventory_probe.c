/* SPDX-License-Identifier: Apache-2.0 */
/* Diagnostic candidate. Only discovery/read-only QMI VSC and SSC membership.
 * No service/property/sysfs writes, calibration writes, sample configuration,
 * fake HAL descriptors, special permissions or fallback to a stale table. */
#define _GNU_SOURCE
#include "inventory_contract.h"
#include "r7_slpi_contract.h"
#include "inventory_probe.h"
#include <fcntl.h>
#include <inttypes.h>
#include <linux/magic.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/xattr.h>
#include <time.h>
static int64_t now_ms(void){
 struct timespec t;if(clock_gettime(CLOCK_MONOTONIC,&t))return -1;
 return (int64_t)t.tv_sec*1000+t.tv_nsec/1000000;
}
static bool label_is(int fd,const char *expected){
 char b[100]={0};ssize_t n=fgetxattr(fd,"security.selinux",b,sizeof b);
 size_t len=strlen(expected);
 return (n==(ssize_t)len||(n==(ssize_t)len+1&&!b[len]))&&!memcmp(b,expected,len);
}
static int read_db(struct ri_db*d){
 int mnt=open("/mnt",O_PATH|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
 if(mnt<0)return -1;
 int dir=-1,fd=-1,r=-1;struct statfs fs;struct stat m,a,b,c;uint8_t p[4097];
 if(fstat(mnt,&m)||fstatfs(mnt,&fs)||fs.f_type!=TMPFS_MAGIC){errno=EPERM;goto out;}
 dir=beneath(mnt,"vendor/flame-sensor-db",O_RDONLY|O_DIRECTORY);
 if(dir<0)goto out;
 if(fstat(dir,&c)||c.st_dev!=m.st_dev||c.st_uid!=0||c.st_gid!=1000||
    (c.st_mode&07777)!=0770||fstatfs(dir,&fs)||fs.f_type!=TMPFS_MAGIC||
    !label_is(dir,"u:object_r:vendor_flame_sensor_catalog_dir:s0")){errno=EPERM;goto out;}
 fd=beneath(dir,"sensors_list.txt",O_RDONLY|O_NONBLOCK);if(fd<0)goto out;
 if(fstat(fd,&a)||!S_ISREG(a.st_mode)||a.st_dev!=m.st_dev||a.st_nlink!=1||
    a.st_uid!=1000||a.st_gid!=1000||(a.st_mode&07113)||a.st_size<=0||a.st_size>4096||
    fstatfs(fd,&fs)||fs.f_type!=TMPFS_MAGIC||
    !label_is(fd,"u:object_r:vendor_flame_sensor_catalog_file:s0")){errno=EPROTO;goto out;}
 size_t z=0;while(z<sizeof p){ssize_t n=read(fd,p+z,sizeof p-z);if(n<0&&errno==EINTR)continue;if(n<0)goto out;if(!n)break;z+=(size_t)n;}
 if(fstat(fd,&b)||a.st_ino!=b.st_ino||a.st_dev!=b.st_dev||a.st_size!=b.st_size||
   a.st_mtim.tv_sec!=b.st_mtim.tv_sec||a.st_mtim.tv_nsec!=b.st_mtim.tv_nsec||z!=(size_t)a.st_size||ri_db_parse(p,z,d)){errno=EPROTO;goto out;}
 // The actual name still refers to this inode, not an unlinked catalog.
 if(fstatat(dir,"sensors_list.txt",&b,AT_SYMLINK_NOFOLLOW)||b.st_ino!=a.st_ino||b.st_dev!=a.st_dev||b.st_nlink!=1){errno=EPROTO;goto out;}
 r=0;
out:;int saved=errno;if(fd>=0)close(fd);if(dir>=0)close(dir);close(mnt);errno=saved;return r;
}
static int open_qrtr(struct sockaddr_qrtr*l){
 int fd=socket(AF_QIPCRTR,SOCK_DGRAM|SOCK_CLOEXEC|SOCK_NONBLOCK,0);if(fd<0)return -1;
 socklen_t n=sizeof *l;memset(l,0,sizeof *l);
 if(getsockname(fd,(struct sockaddr*)l,&n)||n!=sizeof *l||l->sq_family!=AF_QIPCRTR||l->sq_node==QRTR_NODE_BCAST)goto bad;
 l->sq_port=0;if(bind(fd,(struct sockaddr*)l,sizeof *l))goto bad;
 return fd;
bad:;int e=errno;close(fd);errno=e;return -1;
}
static int recv_exact(int fd,uint8_t*p,size_t cap,const struct sockaddr_qrtr*expect){
 struct sockaddr_qrtr src={0};socklen_t sn=sizeof src;
 ssize_t n=recvfrom(fd,p,cap,MSG_DONTWAIT|MSG_TRUNC,(struct sockaddr*)&src,&sn);
 if(n<0)return -1;
 if((size_t)n>cap||sn!=sizeof src||src.sq_family!=AF_QIPCRTR||src.sq_node!=expect->sq_node||src.sq_port!=expect->sq_port){errno=EPROTO;return -1;}
 return (int)n;
}
/* Do not accept ambiguity. SSC service400 v1 instance0; VSC service364
 * QMI object v1.1 uses ANY_INSTANCE, exact QRTR service/version filter. */
static int lookup(uint32_t service,bool exact,struct sockaddr_qrtr*ep,int64_t deadline){
 struct sockaddr_qrtr local;int fd=open_qrtr(&local);if(fd<0)return -1;
 struct sockaddr_qrtr ctrl={AF_QIPCRTR,local.sq_node,QRTR_PORT_CTRL};
 uint8_t q[20]={0};sq_w32(q,QRTR_TYPE_NEW_LOOKUP);sq_w32(q+4,service);sq_w32(q+8,exact?1:0);
 int rc=-1;bool sent=false,found=false;uint32_t instance=0;
 if(sendto(fd,q,sizeof q,MSG_DONTWAIT,(struct sockaddr*)&ctrl,sizeof ctrl)!=sizeof q)goto out;
 sent=true;int64_t start=now_ms();if(start<0)goto out;
 int64_t end=start+1500;if(end>deadline)end=deadline;
 for(;;){
  int64_t t=now_ms();if(t<0||t>=end){errno=ETIMEDOUT;goto out;}
  struct pollfd p={fd,POLLIN,0};
  int n=poll(&p,1,(int)(end-t));if(n<0&&errno==EINTR)continue;if(n<=0||p.revents!=POLLIN){errno=ETIMEDOUT;goto out;}
  uint8_t a[20];n=recv_exact(fd,a,sizeof a,&ctrl);if(n<0&&(errno==EAGAIN||errno==EINTR))continue;
  if(n!=20||sq32(a)!=QRTR_TYPE_NEW_SERVER){errno=EPROTO;goto out;}
  uint32_t svc=sq32(a+4),i=sq32(a+8),node=sq32(a+12),port=sq32(a+16);
  if(!svc&&!i&&!node&&!port){if(found){rc=0;printf("QRTR service=%u instance=%u node=%u port=%u\n",service,instance,ep->sq_node,ep->sq_port);}else errno=ENOENT;goto out;}
  if(svc!=service){errno=EPROTO;goto out;}
  if(!exact&&(i&255u)!=1u)continue;
  if((exact&&i!=1)||node==QRTR_NODE_BCAST||node==local.sq_node||!port||port>=QRTR_PORT_CTRL){errno=EPROTO;goto out;}
  if(found&&(ep->sq_node!=node||ep->sq_port!=port||instance!=i)){errno=EPROTO;goto out;}
  *ep=(struct sockaddr_qrtr){AF_QIPCRTR,node,port};instance=i;found=true;
 }
out:;int e=errno;if(sent){sq_w32(q,QRTR_TYPE_DEL_LOOKUP);if(sendto(fd,q,sizeof q,MSG_DONTWAIT,(struct sockaddr*)&ctrl,sizeof ctrl)!=sizeof q&&rc==0){rc=-1;e=errno;}}
 close(fd);errno=e;return rc;
}
static unsigned expected_uids(const char*name){
 /* Actual R7 had three camera-vsync and three physical temperature types.
  * This is a conservative all-SUID threshold, not a guessed UID/descriptor. */
 return !strcmp(name,"camera_vsync")?3:1;
}
static int ssc_round(const struct sockaddr_qrtr*ep,const struct ri_db*db,struct ri_set*out,unsigned round,int64_t deadline){
 const unsigned parallel=4;
 for(unsigned base=0;base<db->n;base+=parallel){
  const unsigned count=db->n-base<parallel?db->n-base:parallel;
  struct pollfd p[4];int r=-1;
  for(unsigned j=0;j<count;j++){p[j]=(struct pollfd){sq_begin(ep,ri_suid_request(db->names[base+j],false)),POLLIN,0};if(p[j].fd<0)out[base+j].fault=SQ_IO;}
  int64_t start=now_ms();if(start<0)goto finish;
  int64_t end=start+1300,stable=-1;if(end>deadline)end=deadline;
  for(;;){
   int64_t t=now_ms();if(t<0)goto finish;
   unsigned ready=0;for(unsigned j=0;j<count;j++){
    struct ri_set*s=&out[base+j];if(s->fault)goto finish;
    ready+=ri_set_ready(s,expected_uids(db->names[base+j]));
   }
   if(ready==count){if(stable<0)stable=t;if(t-stable>=250){r=0;break;}}
   else stable=-1;
   if(t>=end){errno=ETIMEDOUT;break;}
   int n=poll(p,count,100);if(n<0&&errno==EINTR)continue;if(n<0)goto finish;
   for(unsigned j=0;j<count;j++)if(p[j].revents){
    struct ri_set*s=&out[base+j];
    if(p[j].revents!=POLLIN){s->fault=SQ_IO;goto finish;}
    uint8_t b[12288];int z=recv_exact(p[j].fd,b,sizeof b,ep);
    if(z<0&&(errno==EINTR||errno==EAGAIN))continue;
    if(z<0){s->fault=SQ_IO;goto finish;}
    unsigned before=s->count;
    if(ri_suid_feed(s,db->names[base+j],b,(size_t)z))goto finish;
    if(s->count!=before)stable=-1;
   }
  }
finish:
  for(unsigned j=0;j<count;j++){
   struct ri_set*s=&out[base+j];printf("SSC_SET round=%u name=%s ack=%d current=%u fault=%d\n",round,db->names[base+j],s->ack,s->count,s->fault);
   for(unsigned k=0;k<s->count;k++)printf("SSC_SUID round=%u name=%s uid=%016" PRIx64 "%016" PRIx64 "\n",round,db->names[base+j],s->uid[k].hi,s->uid[k].lo);
   if(p[j].fd>=0)close(p[j].fd);
  }
  if(r)return -1;
 }
 return 0;
}
static int vsc_round(const struct sockaddr_qrtr*ep,struct ri_vsc*out,unsigned round,int64_t deadline){
 struct sockaddr_qrtr local;int fd=open_qrtr(&local);if(fd<0)return -1;
 uint8_t req[7]={0};sq_w16(req+1,1);sq_w16(req+3,1); /* stock raw GET_SENSOR_LIST */
 int rc=-1;uint8_t p[4108];int64_t start=now_ms();if(start<0)goto done;
 if(sendto(fd,req,sizeof req,MSG_DONTWAIT,(const struct sockaddr*)ep,sizeof *ep)!=sizeof req)goto done;
 for(;;){
  int64_t t=now_ms(),end=start+1000;if(end>deadline)end=deadline;
  if(t<0||t>=end){errno=ETIMEDOUT;goto done;}
  struct pollfd pf={fd,POLLIN,0};int r=poll(&pf,1,(int)(end-t));
  if(r<0&&errno==EINTR)continue;
  if(r<=0||pf.revents!=POLLIN){errno=ETIMEDOUT;goto done;}
  int n=recv_exact(fd,p,sizeof p,ep);
  if(n<0&&(errno==EAGAIN||errno==EINTR))continue;
  if(n<7||p[0]!=2||sq16(p+1)!=1||sq16(p+3)!=1||sq16(p+5)!=(unsigned)n-7||
     ri_vsc_parse(p+7,(size_t)n-7,out)||!ri_vsc_known_r7(out)){errno=EPROTO;goto done;}
  printf("VSC_LIST round=%u current=%u\n",round,out->count);
  for(unsigned j=0;j<out->count;j++){const struct ri_vsc_row*s=out->row+j;
   printf("VSC_ROW round=%u handle=%#x type=%u version=%u range_bits=%08x resolution_bits=%08x power_bits=%08x min_delay=%d max_delay=%d fifo_reserved=%u fifo_max=%u flags=%#x name=%s vendor=%s string=%s permission=%s\n",
    round,s->handle,s->type,s->version,s->range_bits,s->res_bits,s->power_bits,(int32_t)s->min_delay,(int32_t)s->max_delay,s->fifo_reserved,s->fifo_max,s->flags,s->name,s->vendor,s->string_type,s->permission);}
  rc=0;goto done;
 }
done:;int e=errno;close(fd);errno=e;return rc;
}
static bool same_ep(struct sockaddr_qrtr a,struct sockaddr_qrtr b){return a.sq_family==b.sq_family&&a.sq_node==b.sq_node&&a.sq_port==b.sq_port;}
static bool epoch_matches(uint32_t epoch){
 int fd=sys_root();if(fd<0)return false;
 char b[32],number[32],name[32],state[32];struct stat m;
 int n=snprintf(number,sizeof number,"%" PRIu32,epoch);
 bool ok=n>0&&(size_t)n<sizeof number&&
   !sys_leaf(fd,SLPI_BASE "flame_slpi_crash_count",b,sizeof b,&m)&&
   (m.st_mode&07777)==0444&&!strcmp(b,number)&&
   !sys_leaf(fd,SLPI_NAME,name,sizeof name,NULL)&&!strcmp(name,"slpi")&&
   !sys_leaf(fd,SLPI_STATE,state,sizeof state,NULL)&&!strcmp(state,"running");
 close(fd);return ok;
}
static int inventory(bool guarded,uint32_t epoch,int64_t deadline){
 struct ri_db db={0},after={0};struct sockaddr_qrtr ssc={0},vsc={0},s2={0},v2={0};
 static struct ri_set a[RI_TYPES_MAX],b[RI_TYPES_MAX];static struct ri_vsc x,y;
 memset(a,0,sizeof a);memset(b,0,sizeof b);memset(&x,0,sizeof x);memset(&y,0,sizeof y);
 const char*stage="EPOCH_START";
 if(guarded&&!epoch_matches(epoch)){errno=EPROTO;goto fail;}
 if(now_ms()<0||now_ms()>=deadline){errno=ETIMEDOUT;goto fail;}
 stage="RAM_DB";if(read_db(&db))goto fail;
 printf("RAM_DB actual_names=%u\n",db.n);
 stage="QRTR_LOOKUP";if(lookup(400,true,&ssc,deadline)||lookup(364,false,&vsc,deadline))goto fail;
 stage="SSC_ROUND1";if(ssc_round(&ssc,&db,a,1,deadline))goto fail;
 stage="VSC_ROUND1";if(vsc_round(&vsc,&x,1,deadline))goto fail;
 stage="SSC_ROUND2";if(ssc_round(&ssc,&db,b,2,deadline))goto fail;
 stage="VSC_ROUND2";if(vsc_round(&vsc,&y,2,deadline))goto fail;
 stage="SSC_CHANGED";for(unsigned j=0;j<db.n;j++)if(!ri_set_equal(&a[j],&b[j])){errno=EPROTO;goto fail;}
 stage="VSC_CHANGED";if(!ri_vsc_equal(&x,&y)){errno=EPROTO;goto fail;}
 stage="DB_CHANGED";if(read_db(&after)||memcmp(&db,&after,sizeof db)){errno=EPROTO;goto fail;}
 stage="ENDPOINT_CHANGED";if(lookup(400,true,&s2,deadline)||lookup(364,false,&v2,deadline)||!same_ep(ssc,s2)||!same_ep(vsc,v2)){errno=EPROTO;goto fail;}
 stage="EPOCH_END";if((guarded&&!epoch_matches(epoch))||now_ms()<0||now_ms()>=deadline){errno=EPROTO;goto fail;}
 puts("TRANSPORT_INVENTORY_READY=1 (current RAM mandatory SUIDs and real VSC; not full Android 37 equivalence or physical event claim)");return 1;
fail:printf("TRANSPORT_INVENTORY_READY=0 stage=%s errno=%d\n",stage,errno);return 0;
}
int flame_inventory_ready(uint32_t epoch,int64_t deadline_ms){
 return inventory(true,epoch,deadline_ms);
}
#ifndef FLAME_INVENTORY_LIBRARY
int main(int argc,char**argv){
 if(argc!=2||strcmp(argv[1],"--read-only")){fprintf(stderr,"usage: %s --read-only\n",argv[0]);return 2;}
 setvbuf(stdout,NULL,_IOLBF,0);alarm(45);int64_t start=now_ms();if(start<0)return 3;
 return inventory(false,0,start+44000)==1?0:3;
}
#endif
