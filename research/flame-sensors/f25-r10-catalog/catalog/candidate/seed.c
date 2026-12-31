// SPDX-License-Identifier: Apache-2.0
// Flame only: seed the sensor registry from the existing, read-only mount.
// No partition writes, firmware, DAL calls, service restarts or per-file logs.
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/openat2.h>
#include <linux/magic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/syscall.h>
#include <sys/vfs.h>
#include <sys/xattr.h>
#include <unistd.h>
#include <linux/fs.h>
#include <sys/sysmacros.h>

#define SOURCE "/mnt/vendor/flame-persist-ro"
#define RAM "/mnt/vendor/persist/sensors"
#define STAGE "/mnt/vendor/flame-sensor-stage"
#define CATALOG "/mnt/vendor/flame-sensor-db"
#define CATALOG_LABEL "u:object_r:vendor_flame_sensor_catalog_dir:s0"
#define PART "/dev/block/platform/soc/1d84000.ufshc/by-name/persist"
#define LABEL "u:object_r:sensors_persist_file:s0"
#define BUFSZ 16384
#define MAX_COUNT 2048
#define MAX_FILE (4U*1024*1024)
#define MAX_TOTAL (16U*1024*1024)
typedef struct {size_t n,sum;} count_t;
static int fail(const char *s){fprintf(stderr,"flame-sensor-seed: %s\n",s);return -1;}
static int child(int d,const char *n,uint64_t flags,unsigned mode){
 struct open_how h={.flags=flags|O_CLOEXEC|O_NOFOLLOW,.mode=mode,
 .resolve=RESOLVE_BENEATH|RESOLVE_NO_SYMLINKS|RESOLVE_NO_XDEV};
 return (int)syscall(SYS_openat2,d,n,&h,sizeof h);
}
static int labelled(int fd){
#ifdef HOST_TEST
 // Host fixtures cannot set the Android SELinux label. Exercise the *real*
 // fd/xattr path on every object: absent test xattr (ENODATA) is expected;
 // O_PATH (EBADF), an inaccessible fd or an unsupported xattr must fail.
 char probe;
 return fgetxattr(fd,"user.flame_seed_fixture_absent",&probe,sizeof probe)==-1 && errno==ENODATA;
#else
 char l[100]={0};ssize_t n=fgetxattr(fd,"security.selinux",l,sizeof l);
 return (n==(ssize_t)sizeof LABEL || n==(ssize_t)sizeof LABEL-1) &&
 !memcmp(l,LABEL,(size_t)n);
#endif
}
static bool safe_meta(struct stat s,bool directory){
 if (s.st_mode & (S_ISUID|S_ISGID|S_ISVTX|S_IWOTH)) return false;
 if (!directory && ((s.st_mode&0111)||s.st_nlink!=1)) return false;
#ifndef HOST_TEST
 if ((s.st_uid!=0&&s.st_uid!=1000)||(s.st_gid!=0&&s.st_gid!=1000)) return false;
#endif
 return directory ? S_ISDIR(s.st_mode):S_ISREG(s.st_mode);
}
// The actual F15d stock init.sm8150.rc applies these exact metadata
// operations at early-boot, AFTER our new early SSC listener would start.
// Apply them only to the already verified RAM staging copy, before publishing.
// Never change source FDs or other original file metadata.
enum stock_role { KEEP_META, STOCK_REGISTRY_DIR, STOCK_REGISTRY_FILE, STOCK_SETTINGS_FILE };
static struct stat stock_meta(const struct stat *s,enum stock_role role){
 struct stat target=*s;
 if(role==STOCK_REGISTRY_DIR){target.st_uid=0;target.st_gid=1000;target.st_mode=(target.st_mode&~0777)|0775;}
 else if(role==STOCK_REGISTRY_FILE){target.st_mode=(target.st_mode&~0777)|0664;}
 else if(role==STOCK_SETTINGS_FILE){target.st_uid=0;target.st_gid=0;}
 return target;
}
// The real native listener is uid/gid system(1000), not privileged root.
// Reject unreadable registry material; do not manufacture read permission.
static bool listener_can_read(const struct stat *s){
 if(s->st_uid==1000)return (s->st_mode&S_IRUSR)!=0;
 if(s->st_gid==1000)return (s->st_mode&S_IRGRP)!=0;
 return (s->st_mode&S_IROTH)!=0;
}
static void host_ownership(struct stat *s,enum stock_role role){
#ifdef HOST_TEST
 // Fixture lacks Android's root/system identities; separately exercise the
 // exact numeric stock_meta mapping in META_TEST before this adaptation.
 if((s->st_uid==0&&s->st_gid==1000)||role==STOCK_REGISTRY_DIR||role==STOCK_SETTINGS_FILE){s->st_uid=geteuid();s->st_gid=getegid();}
#else
 (void)s;(void)role;
#endif
}
static bool meta_matches(int fd,const struct stat *s){
 struct stat got;
 return !fstat(fd,&got)&&labelled(fd)&&got.st_uid==s->st_uid&&got.st_gid==s->st_gid&&
 (got.st_mode&(S_IFMT|07777))==(s->st_mode&(S_IFMT|07777))&&
 (S_ISDIR(s->st_mode)|| (got.st_size==s->st_size&&got.st_nlink==1));
}
static int meta(int fd, const struct stat *s){
 return (!labelled(fd)||fchown(fd,s->st_uid,s->st_gid)||fchmod(fd,s->st_mode&0777)||!meta_matches(fd,s))?-1:0;
}
static int full(int fd,void *buf,size_t n,bool wr){
 char *b=buf;
 while(n){ssize_t k=wr?write(fd,b,n):read(fd,b,n);
 if(k<0&&errno==EINTR)continue;
 if(k<=0)return -1;
 b+=k;n-=(size_t)k;}return 0;
}
static bool name_ok(const char *n){
 size_t len=strlen(n); if(!len||len>127||n[0]=='.')return false;
 for(size_t i=0;i<len;i++){unsigned c=(unsigned char)n[i];
 if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'||c=='-'||c=='.'))return false;}return true;
}
// Only called for direct regular files under the pinned read-only registry.
// Android AID_OVERFLOWUID is a sentinel, never copy it to the live tmpfs.
// Require readable data and retain the original mode except stock role changes.
static bool source_file(const struct stat *s, bool leaf, const char *name, struct stat *normalized){
 struct stat t=*s;
 if(!leaf && strcmp(name,"sns_reg_version"))return false;
 if(t.st_uid==65534 && t.st_gid==65534){
  if(!(t.st_mode&S_IROTH))return false;
  t.st_uid=0;t.st_gid=1000;
 }else if(t.st_uid==65534 && t.st_gid==1000){
  if(!(t.st_mode&S_IRGRP))return false;
  t.st_uid=0;
 }else if(t.st_uid==65534||t.st_gid==65534)return false;
 if(!safe_meta(t,false))return false;
 *normalized=t;return true;
}
static int copy_one(int s,int d,const char *name,count_t *c,bool registry_leaf){
 struct stat st,pre,normalized; int si=-1,di=-1,ret=-1;unsigned char b[BUFSZ],cmp[BUFSZ];
 // Reject device nodes/FIFOs before opening; immutable source mount in production.
 if(!name_ok(name)||fstatat(s,name,&pre,AT_SYMLINK_NOFOLLOW)||!source_file(&pre,registry_leaf,name,&normalized))goto done;
 if((si=child(s,name,O_RDONLY|O_NONBLOCK,0))<0||fstat(si,&st)||!source_file(&st,registry_leaf,name,&normalized)||
 (!strcmp(name,"sns_reg_version")&&(st.st_size==0||st.st_size>4096))||
 !labelled(si)||st.st_ino!=pre.st_ino||st.st_dev!=pre.st_dev||
 st.st_size<0||st.st_size>MAX_FILE||c->n>=MAX_COUNT||
 (size_t)st.st_size>MAX_TOTAL-c->sum)goto done;
 enum stock_role role=KEEP_META;
 if(registry_leaf&&!strcmp(name,"sensors_registry"))role=STOCK_REGISTRY_FILE;
 // The source can be a 0600, system-owned registry record. Never
 // widen the mode to make that readable. Preserve the system owner.
 if(registry_leaf&&!strcmp(name,"sensors_settings") &&
    (normalized.st_mode&S_IROTH))role=STOCK_SETTINGS_FILE;
 struct stat target=stock_meta(&normalized,role);
 if(!listener_can_read(&target))goto done;
 host_ownership(&target,role);
 if((di=child(d,name,O_RDWR|O_CREAT|O_EXCL,0600))<0)goto done;
 for(size_t left=(size_t)st.st_size;left;){size_t n=left>BUFSZ?BUFSZ:left;
 if(full(si,b,n,false)||full(di,b,n,true))goto done;
 left-=n;}
 if(read(si,b,1)!=0||lseek(si,0,SEEK_SET)!=0||lseek(di,0,SEEK_SET)!=0)goto done;
 for(size_t left=(size_t)st.st_size;left;){size_t n=left>BUFSZ?BUFSZ:left;
 if(full(si,b,n,false)||full(di,cmp,n,false)||memcmp(b,cmp,n))goto done;
 left-=n;}
 if(meta(di,&target))goto done;
 c->n++;c->sum+=(size_t)st.st_size;ret=0;
done:
 if(si>=0)close(si);
 if(di>=0&&close(di))ret=-1;
 return ret;
}
// Read-only input: sensors/registry/{sns_reg_version,registry/<flat regular files>}.
// No other physical persist path (including Oslo, audio, settings outside registry).
static int seed_verified(int s,int d,int staging){
 struct stat st,leaf,tmp;int sl=-1,cl=-1,out=-1;DIR *dir=NULL;int rc=-1;count_t count={0};
 if(fstat(s,&st)||!safe_meta(st,true)||!labelled(s)||!labelled(d)||!labelled(staging))return fail("registry directory metadata");
 if(fstatat(d,"registry",&tmp,AT_SYMLINK_NOFOLLOW)==0||errno!=ENOENT)return fail("RAM registry already exists or is inaccessible; no overwrite");
 if(mkdirat(staging,"registry-candidate",0700))return fail("staging not pristine");
 if((out=child(staging,"registry-candidate",O_RDONLY|O_DIRECTORY,0))<0)goto done;
 if((sl=child(s,"registry",O_RDONLY|O_DIRECTORY,0))<0||fstat(sl,&leaf)||!safe_meta(leaf,true)||!labelled(sl))goto done;
 if(mkdirat(out,"registry",0700)||(cl=child(out,"registry",O_RDONLY|O_DIRECTORY,0))<0)goto done;
 int dupfd=dup(sl);if(dupfd<0)goto done;dir=fdopendir(dupfd);if(!dir){close(dupfd);goto done;}
 struct dirent *e;
 while(1){errno=0;e=readdir(dir);if(!e){if(errno)goto done;break;}
 if(!strcmp(e->d_name,".")||!strcmp(e->d_name,".."))continue;
 if(copy_one(sl,cl,e->d_name,&count,true))goto done;}
 if(!count.n||copy_one(s,out,"sns_reg_version",&count,false))goto done;
 struct stat leaf_target=stock_meta(&leaf,STOCK_REGISTRY_DIR),root_target=stock_meta(&st,STOCK_REGISTRY_DIR);
 host_ownership(&leaf_target,STOCK_REGISTRY_DIR);host_ownership(&root_target,STOCK_REGISTRY_DIR);
 // The private stage remains inaccessible to other UIDs until publish.
 if(meta(cl,&leaf_target)||meta(out,&root_target))goto done;
 // Capture the verified staging object and re-open the published directory
 // through the same no-symlink/no-XDEV resolver. Readiness is never inferred
 // merely from rename success or a pre-existing directory.
 struct stat candidate,live;
 if(fstat(out,&candidate)||syscall(SYS_renameat2,staging,"registry-candidate",d,"registry",RENAME_NOREPLACE))goto done;
 int published=child(d,"registry",O_RDONLY|O_DIRECTORY,0);
 bool ok=published>=0&&!fstat(published,&live)&&live.st_dev==candidate.st_dev&&
 live.st_ino==candidate.st_ino&&meta_matches(published,&root_target);
 if(published>=0)close(published);
 if(!ok)goto done;
 rc=0;
done:
 if(dir)closedir(dir);
 if(sl>=0)close(sl);
 if(cl>=0)close(cl);
 if(out>=0)close(out);
 if(rc)return fail("seed refused; no readiness published; no partial file set");
 puts("flame-sensor-seed: metadata and byte readback OK; RAM registry published");return 0;
}
// Production resolves RAM and STAGE to O_PATH anchors. Linux fgetxattr(2)
 // cannot use O_PATH, including for security.selinux. Reopen the pinned inode,
 // never its pathname, under the same resolver. Both dirs must pass the real
 // label and metadata checks in seed_verified() before publication.
static int seed(int s,int d,int staging){
 int dst=child(d,".",O_RDONLY|O_DIRECTORY,0);
 int tmp=child(staging,".",O_RDONLY|O_DIRECTORY,0);
 int rc=(dst<0||tmp<0)?fail("cannot reopen verified RAM directories"):seed_verified(s,dst,tmp);
 if(dst>=0)close(dst);
 if(tmp>=0)close(tmp);
 return rc;
}
#if !defined(HOST_TEST) || defined(MOUNT_TEST)
static bool opt(const char *l,const char *s){size_t n=strlen(s);while(*l){size_t k=strcspn(l,",");if(k==n&&!memcmp(l,s,n))return true;l+=k;if(*l)l++;}return false;}
static int scan_mounts(FILE *f,dev_t dev){
 // -1 invalid, 0 pristine RAM with no persist mount, 1 protected canonical source.
 char *line=NULL;size_t n=0;int src=0,audio=0,ram=0;bool bad=false;
 while(getline(&line,&n,f)>=0){
 char *save=NULL,*v[6];int i=0;for(;i<6;i++)if(!(v[i]=strtok_r(i?NULL:line," ",&save)))break;
 if(i!=6){bad=true;break;}char *sep=strstr(save,"- ");if(!sep){bad=true;break;}
 char *tail=NULL,*fs=strtok_r(sep+2," ",&tail),*block=strtok_r(NULL," ",&tail),*sf=strtok_r(NULL," \n",&tail);
 unsigned ma,mi;char trailing;
 if(!fs||!block||!sf||sscanf(v[2],"%u:%u%c",&ma,&mi,&trailing)!=2){bad=true;break;}
 bool same=makedev(ma,mi)==dev,s=!strcmp(v[4],SOURCE),aud=!strcmp(v[4],"/mnt/vendor/persist/audio");
 if(!strcmp(v[4],"/mnt")){ram++;if(strcmp(v[3],"/")||strcmp(fs,"tmpfs")||!opt(v[5],"rw")){bad=true;break;}}
 if(!strcmp(v[4],"/mnt/vendor")||!strcmp(v[4],"/mnt/vendor/persist")||
 !strncmp(v[4],SOURCE "/",sizeof(SOURCE))||!strcmp(v[4],RAM)||!strncmp(v[4],RAM "/",sizeof(RAM))||
 !strcmp(v[4],STAGE)||!strncmp(v[4],STAGE "/",sizeof(STAGE))||
 !strcmp(v[4],CATALOG)||!strncmp(v[4],CATALOG "/",sizeof(CATALOG))){bad=true;break;}
 if(!s&&!aud&&!same)continue;
 if(!same||(!s&&!aud)||strcmp(v[3],s?"/":"/audio")||strcmp(fs,"ext4")||
 !opt(v[5],"ro")||!opt(v[5],"nodev")||!opt(v[5],"nosuid")||!opt(v[5],"noexec")||
 !opt(v[5],"noatime")||!opt(sf,"ro")||!(opt(sf,"noload")||opt(sf,"norecovery"))){bad=true;break;}
 if(s)src++;else audio++;
 }
 bad=bad||ferror(f)||ram!=1||src>1||audio>1||(audio&&!src);free(line);
 return bad?-1:src;
}
#endif
#ifndef HOST_TEST
static int scan(dev_t d){FILE *f=fopen("/proc/self/mountinfo","re");if(!f)return -1;int rc=scan_mounts(f,d);fclose(f);return rc;}
static int absolute(const char *path){
 char *real=realpath(path,NULL);if(!real)return -1;bool ok=!strcmp(real,path);free(real);
 return ok?open(path,O_PATH|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC):-1;
}
static bool exactly_one(const char *path,char v){
 int fd=open(path,O_RDONLY|O_CLOEXEC);char b[3];if(fd<0)return false;
 ssize_t n=read(fd,b,sizeof b);close(fd);return (n==1||(n==2&&b[1]=='\n'))&&b[0]==v;
}
#include <sys/system_properties.h>
#define RAM_PROP "vendor.flame.sensor.ramdir"
#define MOUNT_PROP "vendor.flame.sensor.mountdir"
#define READY_PROP "vendor.flame.sensor.registry_ready"
static bool empty_dir(int fd){
 int n=child(fd,".",O_RDONLY|O_DIRECTORY,0);if(n<0)return false;
 DIR *dir=fdopendir(n);if(!dir){close(n);return false;}
 bool ok=true;
 for(;;){errno=0;struct dirent *e=readdir(dir);if(!e){if(errno)ok=false;break;}
 if(strcmp(e->d_name,".")&&strcmp(e->d_name,"..")){ok=false;break;}}
 closedir(dir);return ok;
}
static bool boardpart(struct stat *part){
 if(stat(PART,part)||!S_ISBLK(part->st_mode))return false;
 char path[96];snprintf(path,sizeof path,"/sys/dev/block/%u:%u/ro",major(part->st_rdev),minor(part->st_rdev));
 if(!exactly_one(path,'1'))return false;
 snprintf(path,sizeof path,"/sys/dev/block/%u:%u/uevent",major(part->st_rdev),minor(part->st_rdev));
 FILE *f=fopen(path,"re");if(!f)return false;unsigned hits=0;
 char line[256];while(fgets(line,sizeof line,f))if(!strcmp(line,"PARTNAME=persist\n"))hits++;
 bool ok=!ferror(f)&&hits==1;fclose(f);return ok;
}
static bool trusted_parent(const char *path,dev_t dev){
 int fd=absolute(path);struct stat t;bool ok=fd>=0&&!fstat(fd,&t)&&t.st_dev==dev&&t.st_uid==0&&!(t.st_mode&0022);
 if(fd>=0)close(fd);return ok;
}
// A missing final component is permitted; a symlink/dangling link is not.
static bool new_or_pristine(const char *path,dev_t dev,mode_t mode,gid_t gid,bool empty){
 struct stat st;if(lstat(path,&st))return errno==ENOENT;
 int fd=absolute(path);
 bool ok=fd>=0&&!fstat(fd,&st)&&st.st_dev==dev&&st.st_uid==0&&st.st_gid==gid&&
 (st.st_mode&07777)==mode&&(!empty||empty_dir(fd));
 if(fd>=0)close(fd);return ok;
}
static bool catalog_ready(dev_t dev){
 int fd=absolute(CATALOG);if(fd<0)return false;
 struct stat st;struct statfs fs;
 int rd=child(fd,".",O_RDONLY|O_DIRECTORY,0);bool ok=false;
 if(rd>=0){
  char l[100]={0};ssize_t n=fgetxattr(rd,"security.selinux",l,sizeof l);
  ok=!fstat(rd,&st)&&!fstatfs(rd,&fs)&&fs.f_type==TMPFS_MAGIC&&
   st.st_dev==dev&&st.st_uid==0&&st.st_gid==1000&&(st.st_mode&07777)==0770&&
   (n==(ssize_t)sizeof CATALOG_LABEL||n==(ssize_t)sizeof CATALOG_LABEL-1)&&
   !memcmp(l,CATALOG_LABEL,(size_t)n)&&empty_dir(rd);
  close(rd);
 }
 close(fd);return ok;
}
int main(int argc,char **argv){
 bool guard=argc==2&&!strcmp(argv[1],"guard");
 if(!guard&&geteuid()!=1000)return 1;
 if(!guard&&(argc!=2||strcmp(argv[1],"seed")))return 2;
 if(!exactly_one("/sys/fs/selinux/enforce",'1'))return fail("SELinux is not Enforcing")!=0;
 int mnt=absolute("/mnt");struct stat in,o,st,ms,part;struct statfs fi,fo;struct statvfs sv;
 if(mnt<0||!boardpart(&part)||fstat(mnt,&ms)||fstatfs(mnt,&fo)||fo.f_type!=TMPFS_MAGIC||
 !trusted_parent("/mnt/vendor",ms.st_dev)||!trusted_parent("/mnt/vendor/persist",ms.st_dev))
 return fail("invalid GPT, RAM mount or parents")!=0;
 int state=scan(part.st_rdev);
 if(guard){
  if(state<0||!new_or_pristine(RAM,ms.st_dev,0775,1000,false)||
  !new_or_pristine(STAGE,ms.st_dev,0700,0,true)||
 !new_or_pristine(CATALOG,ms.st_dev,0770,1000,true))return fail("guard: unacceptable existing mount or paths")!=0;
  if(!state&&!new_or_pristine(SOURCE,ms.st_dev,0755,0,true))return fail("guard: source target is not pristine RAM")!=0;
  if(state==1){int fd=absolute(SOURCE);bool ok=fd>=0&&!fstat(fd,&in)&&in.st_dev==part.st_rdev;
   if(fd>=0)close(fd);if(!ok)return fail("existing source mismatch")!=0;}
  // Nonpersistent enum selectors; no actual mount, directory creation, metadata
  // change or opaque payload read in this guard. None are enabled on error.
  if(__system_property_set(RAM_PROP,"/mnt"))return 1;
  if(!state&&__system_property_set(MOUNT_PROP,"/mnt"))return 1;
  return 0;
 }
 int root=absolute(SOURCE),dst=absolute(RAM),stage=absolute(STAGE);
 if(root<0||dst<0||stage<0||fstat(root,&in)||fstat(dst,&o)||fstat(stage,&st)||fstatfs(root,&fi)||
 fstatfs(dst,&fo)||fo.f_type!=TMPFS_MAGIC||ms.st_dev!=o.st_dev||o.st_dev!=st.st_dev||
 st.st_uid!=1000||st.st_gid!=1000||(st.st_mode&07777)!=0700||o.st_uid!=0||o.st_gid!=1000||(o.st_mode&07777)!=0775)
 return fail("unverified source or staging")!=0;
 if(fstatvfs(root,&sv)||fi.f_type!=EXT4_SUPER_MAGIC||!(sv.f_flag&ST_RDONLY)||
 in.st_dev!=part.st_rdev||in.st_dev==o.st_dev||state!=1)return fail("source not protected")!=0;
 int s=child(root,"sensors/registry",O_RDONLY|O_DIRECTORY,0);
 if(s<0)return fail("factory registry not available")!=0;
 if(seed(s,dst,stage))return 1;
 // The original registry remains useful on cold boot if the new empty catalog
 // directory was not provisioned. In that case policy leaves the dedicated
 // path unwritable; the recovery gate will report missing DB, never success.
 if(!catalog_ready(ms.st_dev))fprintf(stderr,"flame-sensor-seed: RAM catalog directory unverified (recovery remains unavailable)\n");
 else puts("flame-sensor-seed: empty labeled RAM catalog ready for genuine HAL discovery");
 // Only successful complete RAM publication may arm the listener. The init
 // action initializes this nonpersistent boolean to 0 before either helper.
 // If publication of this property fails the complete RAM copy does not
 // authorize starting a consumer: leave readiness false and report failure.
 if(__system_property_set(READY_PROP,"1"))return fail("registry readiness set failed")!=0;
 return 0;
}
#elif defined(MOUNT_TEST)
int main(void){int r=scan_mounts(stdin,makedev(8,2));printf("%d\n",r);return 0;}
#elif defined(META_TEST)
int main(void){
 // Test real production metadata transformations before host UID adaptation.
 struct stat s={.st_uid=1000,.st_gid=0,.st_mode=S_IFDIR|0750};
 struct stat d=stock_meta(&s,STOCK_REGISTRY_DIR);
 if(d.st_uid!=0||d.st_gid!=1000||(d.st_mode&0777)!=0775)return 1;
 s=(struct stat){.st_uid=1000,.st_gid=1000,.st_mode=S_IFREG|0600};
 d=stock_meta(&s,STOCK_REGISTRY_FILE);
 if(d.st_uid!=1000||d.st_gid!=1000||(d.st_mode&0777)!=0664||!listener_can_read(&d))return 1;
 d=stock_meta(&s,STOCK_SETTINGS_FILE);
 if(d.st_uid!=0||d.st_gid!=0||(d.st_mode&0777)!=0600||listener_can_read(&d))return 1;
 s.st_mode=S_IFREG|0644;d=stock_meta(&s,STOCK_SETTINGS_FILE);
 if(d.st_uid!=0||d.st_gid!=0||(d.st_mode&0777)!=0644||!listener_can_read(&d))return 1;
 s=(struct stat){.st_uid=0,.st_gid=1000,.st_mode=S_IFREG|0640};
 d=stock_meta(&s,KEEP_META);
 if(d.st_uid!=0||d.st_gid!=1000||d.st_mode!=s.st_mode||!listener_can_read(&d))return 1;
 s.st_mode=S_IFREG|0600;if(listener_can_read(&s))return 1;
 // Owner check wins over group/other; no fallback to more generous class.
 s=(struct stat){.st_uid=1000,.st_gid=1000,.st_mode=S_IFREG|0044};
 if(listener_can_read(&s))return 1;
 puts("7 exact stock metadata/DAC rules PASS (no source modification)");return 0;
}
#else
int main(int argc,char **argv){if(argc!=4)return 2;int a=open(argv[1],O_RDONLY|O_DIRECTORY),b=open(argv[2],O_PATH|O_DIRECTORY),c=open(argv[3],O_PATH|O_DIRECTORY);return (a<0||b<0||c<0||seed(a,b,c))?1:0;}
#endif


