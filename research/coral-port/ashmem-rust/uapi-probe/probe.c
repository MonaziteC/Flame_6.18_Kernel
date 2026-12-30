/* SPDX-License-Identifier: Apache-2.0 */
/* Scratch-only UAPI regression. No raw hardware, persistent storage, global purge,
 * property changes, SELinux changes or foreign file access. ACK 3dd93d5f ABI.
 * QEMU/host modes are deliberately distinct from Android device evidence. */
#define _GNU_SOURCE 1
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/syscall.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

#ifndef F_SEAL_FUTURE_WRITE
#define F_SEAL_FUTURE_WRITE 0x0010
#endif
#ifndef MFD_ALLOW_SEALING
#define MFD_ALLOW_SEALING 0x0002U
#define MFD_CLOEXEC 0x0001U
#endif
#ifndef TMPFS_MAGIC
#define TMPFS_MAGIC 0x01021994
#endif
#define NM 256
struct apin {uint32_t offset,len;};
#define AN_SET _IOW(0x77,1,char[NM])
#define AN_GET _IOR(0x77,2,char[NM])
#define AS_SET _IOW(0x77,3,size_t)
#define AS_GET _IO(0x77,4)
#define AP_SET _IOW(0x77,5,unsigned long)
#define AP_GET _IO(0x77,6)
#define PIN _IOW(0x77,7,struct apin)
#define UNPIN _IOW(0x77,8,struct apin)
#define PIN_STATUS _IO(0x77,9)
#define ID_GET _IOR(0x77,11,unsigned long)
_Static_assert(AN_SET==0x41007701UL && AN_GET==0x81007702UL, "name ABI");
_Static_assert(AS_GET==0x7704UL && AP_GET==0x7706UL, "get ABI");
_Static_assert(AS_SET==(sizeof(void*)==8?0x40087703UL:0x40047703UL), "size ABI");
_Static_assert(AP_SET==(sizeof(void*)==8?0x40087705UL:0x40047705UL), "prot ABI");
_Static_assert(ID_GET==(sizeof(void*)==8?0x8008770bUL:0x8004770bUL), "id ABI");
_Static_assert(PIN==0x40087707UL && UNPIN==0x40087708UL && PIN_STATUS==0x7709UL,"pin ABI");
enum {M_MEMFD=1,M_RAW=2,M_HOST=3};
static unsigned ngood, nfail, nblock;
static bool host_mode;
static size_t pagesz;
static const char *scope;
static void note(const char *state,const char *name,int err,long val) {
  printf("%s scope=%s ABI=%zu test=%s value=%ld errno=%d\n",state,scope,sizeof(void*)*8,name,val,err);
  if(!strcmp(state,"PASS"))++ngood;
  else if(!strcmp(state,"FAIL"))++nfail;
  else if(!strcmp(state,"BLOCKED"))++nblock;
}
static bool blocked_errno(int e) {return e==EACCES||e==EPERM||e==ENOENT||e==ENODEV||e==ENOSYS;}
static bool result(const char *name,long got,int err,bool ok){
  note(ok?"PASS":(got<0&&blocked_errno(err)?"BLOCKED":"FAIL"),name,got<0?err:0,got); return ok;
}
static bool call(const char *name,int fd,unsigned long op,unsigned long arg,long expected,int exp_errno) {
  errno=0;long r=ioctl(fd,op,arg);int e=errno;
  bool ok=exp_errno?(r<0&&e==exp_errno):r==expected;
  return result(name,r,e,ok);
}
static bool test_id(int fd,unsigned long *out){
  struct { unsigned long before,id,after; } v={0xa5b6c7d8UL,0,0xf0e1d2c3UL};
  bool ok=call("GET_FILE_ID",fd,ID_GET,(unsigned long)&v.id,0,0);
  if(ok){printf("DATA scope=%s file_id=%lu\n",scope,v.id);
    ok=result("file_id_compat_width_canaries",0,0,v.before==0xa5b6c7d8UL&&v.after==0xf0e1d2c3UL);}
  if(out)*out=v.id;
  return ok;
}
static bool named(int fd,const char *name) {
  char actual[NM];memset(actual,0xa5,sizeof actual);
  bool ok=call("GET_NAME",fd,AN_GET,(unsigned long)actual,0,0);
  if(ok)ok=result("name_matches",0,0,memchr(actual,0,sizeof actual)&&!strcmp(actual,name));
  return ok;
}
static int make_raw(const char *path,size_t bytes){
  struct stat s,t;
  if(lstat(path,&s)){int e=errno;result("lstat_raw", -1,e,false);return -1;}
  if(!result("raw_character_node",0,0,S_ISCHR(s.st_mode)))return -1;
  errno=0;int fd=open(path,O_RDWR|O_CLOEXEC|O_NOFOLLOW);int e=errno;
  if(!result("open_raw",fd,e,fd>=0))return -1;
  if(fstat(fd,&t)||!S_ISCHR(t.st_mode)||t.st_rdev!=s.st_rdev){
    result("opened_same_char_device",-1,errno,false);close(fd);return -1;
  }
  result("opened_same_char_device",0,0,true);
  char name[NM]={0};strcpy(name,"flame_ashmem_scratch");
  bool ok=call("SET_NAME",fd,AN_SET,(unsigned long)name,0,0);
  ok=named(fd,name)&&ok;
  ok=call("SET_SIZE",fd,AS_SET,bytes,0,0)&&ok;
  ok=call("GET_SIZE",fd,AS_GET,0,(long)bytes,0)&&ok;
  unsigned long id;
  ok=call("GET_FILE_ID_before_mmap",fd,ID_GET,(unsigned long)&id,-1,EINVAL)&&ok;
  if(!ok){close(fd);return -1;}return fd;
}
static void *map_rw(int fd,size_t bytes){
  errno=0;void *p=mmap(NULL,bytes,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);int e=errno;
  result("MAP_SHARED_RW",p==MAP_FAILED?-1:0,e,p!=MAP_FAILED);return p;
}
static void protection(int fd,volatile unsigned char *p,size_t bytes,bool memfd) {
  errno=0;int old=ioctl(fd,AP_GET,0UL);int e=errno;
  if(!result("initial_RW_prot",old,e,old>=0&&(old&(PROT_READ|PROT_WRITE))==(PROT_READ|PROT_WRITE)))return;
  unsigned long newmask=(unsigned long)old&~(unsigned long)PROT_WRITE;
  if(!call("SET_PROT_MASK_drop_write",fd,AP_SET,newmask,0,0))return;
  errno=0;int changed=ioctl(fd,AP_GET,0UL);e=errno;
  result("GET_PROT_MASK_no_write",changed,e,changed>=0&&(changed&PROT_READ)&&!(changed&PROT_WRITE));
  if(memfd){
    errno=0;int seals=fcntl(fd,F_GET_SEALS);e=errno;
    result("F_SEAL_FUTURE_WRITE",seals,e,seals>=0&&(seals&F_SEAL_FUTURE_WRITE));
  }
  call("SET_PROT_MASK_restore_write_rejected",fd,AP_SET,(unsigned long)old,-1,EINVAL);
  errno=0;void *w=mmap(NULL,bytes,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);e=errno;
  result("new_shared_write_rejected",w==MAP_FAILED?-1:0,e,w==MAP_FAILED&&(e==EPERM||e==EACCES));
  if(w!=MAP_FAILED)munmap(w,bytes);
  errno=0;volatile unsigned char *r=mmap(NULL,bytes,PROT_READ,MAP_SHARED,fd,0);e=errno;
  if(result("new_shared_read_allowed",r==MAP_FAILED?-1:0,e,r!=MAP_FAILED)){
    /* Existing writable mappings remain writable. Only scratch byte. */
    p[0]=0x42;result("existing_map_still_shared",r[0],0,r[0]==0x42);
    munmap((void*)r,bytes);
  }
}
static void raw_test(const char *path){
  int fd=make_raw(path,pagesz);if(fd<0)return;
  volatile unsigned char *p=map_rw(fd,pagesz);if(p==MAP_FAILED){close(fd);return;}
  p[0]=0x36;test_id(fd,NULL);
  char name[NM]={0};strcpy(name,"must_not_rename");
  call("SET_NAME_after_map_rejected",fd,AN_SET,(unsigned long)name,-1,EINVAL);
  call("SET_SIZE_after_map_rejected",fd,AS_SET,pagesz,-1,EINVAL);
  /* PIN_STATUS is encoded _IO, but the actual ACK Rust handler reads a
   * struct ashmem_pin pointer for the queried range. Never pass NULL. */
  struct apin a={0,(uint32_t)pagesz};
  bool ok=call("UNPIN_own_page",fd,UNPIN,(unsigned long)&a,0,0);
  if(ok){
    call("GET_PIN_STATUS_unpinned",fd,PIN_STATUS,(unsigned long)&a,0,0);
    errno=0;long pin=ioctl(fd,PIN,(unsigned long)&a);int e=errno;
    if(result("PIN_own_page_purge_state",pin,e,pin==0||pin==1)){
      call("GET_PIN_STATUS_pinned",fd,PIN_STATUS,(unsigned long)&a,1,0);
      printf("DATA actual_own_page_purge_state=%ld\n",pin);
    }
  }
  protection(fd,p,pagesz,false);
  int c=close(fd);result("close_while_mapped",c,errno,c==0);
  p[0]=0x7a;result("mapping_survives_close",p[0],0,p[0]==0x7a);
  munmap((void*)p,pagesz);
}
static int make_memfd(size_t bytes) {
  errno=0;int fd=(int)syscall(SYS_memfd_create,"flame_memfd_scratch",MFD_CLOEXEC|MFD_ALLOW_SEALING);int e=errno;
  if(!result("memfd_create",fd,e,fd>=0))return -1;
  errno=0;int r=ftruncate(fd,(off_t)bytes);e=errno;
  if(!result("ftruncate_7680_or_shared_size",r,e,r==0)){close(fd);return -1;}
  errno=0;r=fcntl(fd,F_ADD_SEALS,F_SEAL_GROW|F_SEAL_SHRINK);e=errno;
  if(!result("F_ADD_SEALS_size",r,e,r==0)){close(fd);return -1;}
  errno=0;r=fcntl(fd,F_GET_SEALS);e=errno;
  if(!result("size_seals_present",r,e,r>=0&&(r&(F_SEAL_GROW|F_SEAL_SHRINK))==(F_SEAL_GROW|F_SEAL_SHRINK))){
    close(fd);return -1;
  }
  return fd;
}
static void memfd_test(void){
  size_t bytes=7680;int fd=make_memfd(bytes);if(fd<0)return;
  volatile unsigned char *p=map_rw(fd,bytes);if(p==MAP_FAILED){close(fd);return;}
  p[0]=0x77;
  struct stat st;bool st_ok=fstat(fd,&st)==0;
  result("fstat_size",st_ok?(long)st.st_size:-1,errno,st_ok&&st.st_size==(off_t)bytes);
  if(!host_mode){
    named(fd,"flame_memfd_scratch");
    call("memfd_compat_GET_SIZE",fd,AS_GET,0,(long)bytes,0);
    unsigned long id;
    if(test_id(fd,&id)&&st_ok)result("compat_ID_matches_inode",0,0,id==(unsigned long)st.st_ino);
    char name[NM]={0};strcpy(name,"not_supported");
    call("memfd_compat_SET_NAME_rejected",fd,AN_SET,(unsigned long)name,-1,EINVAL);
    call("memfd_compat_SET_SIZE_rejected",fd,AS_SET,bytes,-1,EINVAL);
    /* These memfd compatibility pin replies are constants, not purge proof. */
    struct apin a={0,(uint32_t)pagesz};
    call("memfd_compat_UNPIN_noop",fd,UNPIN,(unsigned long)&a,0,0);
    call("memfd_compat_PIN_noop",fd,PIN,(unsigned long)&a,0,0);
    call("memfd_compat_PIN_STATUS_constant",fd,PIN_STATUS,(unsigned long)&a,1,0);
    protection(fd,p,bytes,true);
  } else {
    errno=0;int r=fcntl(fd,F_ADD_SEALS,F_SEAL_FUTURE_WRITE);int e=errno;
    if(result("host_F_SEAL_FUTURE_WRITE",r,e,r==0)){
      errno=0;void *w=mmap(NULL,bytes,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);e=errno;
      result("host_new_shared_write_rejected",w==MAP_FAILED?-1:0,e,w==MAP_FAILED&&(e==EPERM||e==EACCES));
      if(w!=MAP_FAILED)munmap(w,bytes);
    }
    note("SKIP","host_does_not_validate_ACK_ashmem_compat",0,0);
  }
  int c=close(fd);result("close_while_mapped",c,errno,c==0);
  p[0]=0x17;result("mapping_survives_close",p[0],0,p[0]==0x17);munmap((void*)p,bytes);
}
static void plain_tmpfs(const char *dir){
  if(!dir){note("SKIP","no_owned_tmpfs_directory",0,0);return;}
  struct statfs fs;if(statfs(dir,&fs)){result("tmpfs_statfs",-1,errno,false);return;}
  if((unsigned long)fs.f_type!=TMPFS_MAGIC){note("SKIP","supplied_directory_not_tmpfs",0,0);return;}
  errno=0;int fd=open(dir,O_TMPFILE|O_RDWR|O_CLOEXEC,0600);int e=errno;
  if(!result("open_anonymous_plain_tmpfs",fd,e,fd>=0))return;
  call("plain_tmpfs_GET_SIZE_ENOTTY",fd,AS_GET,0,-1,ENOTTY);close(fd);
}
struct msg {uint32_t magic,kind,id,bytes,sender_bits;};
struct reply {uint32_t magic,status,child_bits;};
#define MAGIC 0x46534d31u
static bool wait_read(int fd){struct pollfd p={fd,POLLIN,0};int n;
  do n=poll(&p,1,3000);while(n<0&&errno==EINTR);
  if(n!=1||!(p.revents&POLLIN)){if(n==0)errno=ETIMEDOUT;return false;}return true;}
static bool send_fd(int sock,int fd,const struct msg *m){
  struct iovec io={(void*)m,sizeof *m};
  union {struct cmsghdr align;char data[CMSG_SPACE(sizeof(int))];} u={0};
  struct msghdr h={.msg_iov=&io,.msg_iovlen=1,.msg_control=u.data,.msg_controllen=sizeof u.data};
  struct cmsghdr *c=CMSG_FIRSTHDR(&h);c->cmsg_level=SOL_SOCKET;c->cmsg_type=SCM_RIGHTS;c->cmsg_len=CMSG_LEN(sizeof(int));memcpy(CMSG_DATA(c),&fd,sizeof fd);
  return sendmsg(sock,&h,MSG_NOSIGNAL)==sizeof *m;
}
static int receive_fd(int sock,struct msg *m){
  if(!wait_read(sock))return -1;
  struct iovec io={m,sizeof *m};
  union {struct cmsghdr align;char data[CMSG_SPACE(sizeof(int))];} u={0};
  struct msghdr h={.msg_iov=&io,.msg_iovlen=1,.msg_control=u.data,.msg_controllen=sizeof u.data};
  ssize_t n=recvmsg(sock,&h,MSG_CMSG_CLOEXEC);struct cmsghdr *c=CMSG_FIRSTHDR(&h);int fd=-1;
  if(n!=(ssize_t)sizeof *m||(h.msg_flags&(MSG_TRUNC|MSG_CTRUNC))||!c||c->cmsg_level!=SOL_SOCKET||c->cmsg_type!=SCM_RIGHTS||c->cmsg_len!=CMSG_LEN(sizeof(int))||CMSG_NXTHDR(&h,c)){errno=EPROTO;return -1;}
  memcpy(&fd,CMSG_DATA(c),sizeof fd);return fd;
}
static int peer_main(const char *s){
  char *end=NULL;long socknum=strtol(s,&end,10);
  if(!s[0]||*end||socknum<3||socknum>65535)return 4;
  int sock=(int)socknum;struct msg m={0};int kind=0;socklen_t n=sizeof kind;
  if(getsockopt(sock,SOL_SOCKET,SO_TYPE,&kind,&n)||kind!=SOCK_SEQPACKET)return 4;
  int fd=receive_fd(sock,&m);struct reply r={MAGIC,1,sizeof(void*)*8};
  if(fd<0)goto done;
  if(m.magic!=MAGIC||m.bytes!=pagesz||m.kind<1||m.kind>3||(m.sender_bits!=32&&m.sender_bits!=64))goto done;
  unsigned long id=0;
  if(m.kind!=M_HOST){
    if(ioctl(fd,AS_GET,0UL)!=(long)m.bytes||ioctl(fd,ID_GET,(unsigned long)&id)!=0||(uint32_t)id!=m.id)goto done;
  } else {
    struct stat st;if(fstat(fd,&st)||st.st_size!=(off_t)m.bytes||(uint32_t)st.st_ino!=m.id)goto done;
  }
  volatile unsigned char *p=mmap(NULL,m.bytes,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
  if(p==MAP_FAILED)goto done;
  /* Sender closed its fd before releasing this gate. Receiver's fd owns
   * its mapping; closing it must not destroy the scratch page. */
  char gate=0;
  if(wait_read(sock)&&recv(sock,&gate,1,0)==1&&gate=='G'&&p[0]==0x19){
    if(!close(fd)){fd=-1;p[0]=0x91;if(p[0]==0x91)r.status=0;}
  }
  munmap((void*)p,m.bytes);
done:
  if(fd>=0)close(fd);
  printf("DATA cross_peer_sender_bits=%u receiver_bits=%u backend=%u status=%u\n",m.sender_bits,r.child_bits,m.kind,r.status);
  (void)send(sock,&r,sizeof r,MSG_NOSIGNAL);close(sock);return r.status?3:0;
}
static void cross_test(const char *peer,int backend,const char *path) {
  int fd=backend==M_RAW?make_raw(path,pagesz):make_memfd(pagesz);if(fd<0)return;
  volatile unsigned char *p=map_rw(fd,pagesz);if(p==MAP_FAILED){close(fd);return;}
  unsigned long id=0;bool id_ok;
  if(backend==M_HOST){struct stat st;id_ok=!fstat(fd,&st);if(id_ok)id=(unsigned long)st.st_ino;}
  else id_ok=test_id(fd,&id);
  if(!id_ok)goto close_all;
  int sv[2];if(socketpair(AF_UNIX,SOCK_SEQPACKET|SOCK_CLOEXEC,0,sv)){result("socketpair",-1,errno,false);goto close_all;}
  p[0]=0x19;pid_t c=fork();
  if(c<0){result("fork",-1,errno,false);close(sv[0]);close(sv[1]);goto close_all;}
  if(c==0){
    close(sv[0]);close(fd); /* no inherited test fd; native receive only. */
    if(fcntl(sv[1],F_SETFD,0)<0)_exit(126);
    char arg[24];snprintf(arg,sizeof arg,"%d",sv[1]);execl(peer,peer,"--peer-child",arg,(char*)NULL);
    _exit(127);
  }
  close(sv[1]);struct msg m={MAGIC,(uint32_t)backend,(uint32_t)id,(uint32_t)pagesz,sizeof(void*)*8};
  bool sent=send_fd(sv[0],fd,&m);
  int closed=close(fd);fd=-1;
  bool gated=sent&&!closed&&send(sv[0],"G",1,MSG_NOSIGNAL)==1;
  struct reply r={0};bool received=gated&&wait_read(sv[0])&&recv(sv[0],&r,sizeof r,0)==sizeof r;
  close(sv[0]);int status=0;pid_t w=0;
  for(int i=0;i<50;i++){w=waitpid(c,&status,WNOHANG);if(w==c||w<0)break;usleep(20000);}
  if(w==0){kill(c,SIGKILL);w=waitpid(c,&status,0);}
  bool expected_bits=backend==M_HOST?(r.child_bits==sizeof(void*)*8):(r.child_bits==32||r.child_bits==64)&&r.child_bits!=sizeof(void*)*8;
  bool ok=received&&r.magic==MAGIC&&r.status==0&&expected_bits&&w==c&&WIFEXITED(status)&&WEXITSTATUS(status)==0&&p[0]==0x91;
  printf("DATA cross sender_bits=%zu receiver_bits=%u backend=%d sender_closed=%d receiver_status=%u marker=%u\n",sizeof(void*)*8,r.child_bits,backend,closed==0,r.status,(unsigned)p[0]);
  result(backend==M_HOST?"host_same_ABI_SCM_RIGHTS_logic":"cross_ABI_SCM_RIGHTS_size_ID_visible_after_fd_close",ok?0:-1,0,ok);
close_all:
  if(fd>=0)close(fd);
  munmap((void*)p,pagesz);
}
static bool uuid_path(char path[96]){
  FILE *f=fopen("/proc/sys/kernel/random/boot_id","r");if(!f)return false;
  char id[64]={0};bool ok=fgets(id,sizeof id,f)!=NULL;fclose(f);
  if(!ok)return false;
  if(strlen(id)==37&&id[36]=='\n')id[36]=0;
  if(strlen(id)!=36)return false;
  for(size_t i=0;i<36;i++){char x=id[i];if(i==8||i==13||i==18||i==23){if(x!='-')return false;}else if(!((x>='0'&&x<='9')||(x>='a'&&x<='f')))return false;}
  snprintf(path,96,"/dev/ashmem%s",id);return true;
}
int main(int argc,char **argv){
  setvbuf(stdout,NULL,_IOLBF,0);alarm(35);long p=sysconf(_SC_PAGESIZE);
  if(p<4096||p>65536||(p&(p-1))){fputs("Invalid page size\n",stderr);return 4;}pagesz=(size_t)p;
  if(argc==3&&!strcmp(argv[1],"--peer-child"))return peer_main(argv[2]);
  const char *peer=NULL,*tmpfs=NULL;int mode=0;
  for(int i=1;i<argc;i++){
    if(!strcmp(argv[i],"--device")&&!mode)mode=1;
    else if(!strcmp(argv[i],"--qemu")&&!mode)mode=2;
    else if(!strcmp(argv[i],"--host")&&!mode)mode=3;
    else if(!strcmp(argv[i],"--peer")&&i+1<argc&&!peer)peer=argv[++i];
    else if(!strcmp(argv[i],"--tmpfs-dir")&&i+1<argc&&!tmpfs)tmpfs=argv[++i];
    else {fputs("Usage: probe --device|--qemu|--host --peer /absolute/other-probe [--tmpfs-dir own_dir]\n",stderr);return 4;}
  }
  if(!mode||!peer||peer[0]!='/'){fputs("Mode and absolute peer path required\n",stderr);return 4;}
  printf("BEGIN mode=%s uid=%u euid=%u ABI=%zu page=%zu SET_SIZE=0x%lx SET_PROT=0x%lx GET_ID=0x%lx\n",
    mode==1?"ANDROID":mode==2?"QEMU":"HOST",getuid(),geteuid(),sizeof(void*)*8,pagesz,
    (unsigned long)AS_SET,(unsigned long)AP_SET,(unsigned long)ID_GET);
  if(mode==1&&geteuid()!=2000){fputs("STOP device mode requires ordinary shell uid=2000\n",stderr);return 2;}
  host_mode=mode==3;
  if(!host_mode){
    scope="raw";raw_test("/dev/ashmem");
    if(mode==1){
      scope="boot_uuid";char path[96];struct stat r,u;
      if(!uuid_path(path)){note("BLOCKED","read_valid_boot_uuid",errno,0);}
      else{
        if(lstat("/dev/ashmem",&r)||lstat(path,&u))result("raw_uuid_lstat",-1,errno,false);
        else if(result("raw_uuid_same_rdev",0,0,S_ISCHR(r.st_mode)&&S_ISCHR(u.st_mode)&&r.st_rdev==u.st_rdev))raw_test(path);
      }
    }else note("SKIP","QEMU_has_no_Android_ueventd_uuid",0,0);
  }
  scope="memfd";memfd_test();
  scope="plain_tmpfs";plain_tmpfs(tmpfs);
  if(!host_mode){scope="cross_raw";cross_test(peer,M_RAW,"/dev/ashmem");}
  scope="cross_memfd";cross_test(peer,host_mode?M_HOST:M_MEMFD,NULL);
  printf("SUMMARY mode=%s ABI=%zu pass=%u fail=%u blocked=%u kernel_UAPI=%s actual_HAL_FMQ=NOT_TESTED\n",
    host_mode?"host_only":mode==2?"QEMU":"ANDROID",sizeof(void*)*8,ngood,nfail,nblock,
    nfail?"FAIL":nblock?"INCOMPLETE":host_mode?"HOST_LOGIC_ONLY":"PASS");
  return nfail?1:nblock?2:0;
}

