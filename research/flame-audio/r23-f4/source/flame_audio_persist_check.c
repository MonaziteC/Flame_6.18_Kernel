// Read-only verifier only. Neither this service nor the normal audio HAL mounts.
// No caller-chosen paths, no calibration payload reads, no property-based audio authorization.
#define _GNU_SOURCE 1
#include <stdio.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/sysmacros.h>
#include <sys/types.h>
#include <sys/xattr.h>
#include <dirent.h>
#include <fcntl.h>
#include <string.h>
#include <stdlib.h>
#include <unistd.h>
#include <stdbool.h>
#include <stddef.h>
#include <limits.h>
#include <errno.h>
#include <time.h>
#ifdef __ANDROID__
#include <sys/system_properties.h>
#else
extern int __system_property_set(const char *,const char *);
#endif
#define TMPFS_MAGIC 0x01021994
#define ROOT "/mnt/vendor/persist"
#define SOURCE "/mnt/vendor/flame-persist-ro"
#define AUDIO ROOT "/audio"
#define XCAL "/audio.cal"
#define BYNAME "/dev/block/platform/soc/1d84000.ufshc/by-name/persist"
#define STAGE_PROP "vendor.flame.audio.persist_stage"
struct snapshot { bool ram, src, sub; };
static int err(const char *why){fprintf(stderr,"flame-audio-persist: %s\n",why);return 1;}
static bool same(const struct stat *a,const struct stat *b){return a->st_dev==b->st_dev && a->st_ino==b->st_ino;}
static bool opt(const char *s,const char *wanted){size_t n=strlen(wanted);for(;s&&*s;){const char *p=strchr(s,',');if((size_t)(p?p-s:(ptrdiff_t)strlen(s))==n && !strncmp(s,wanted,n))return true;s=p?p+1:NULL;}return false;}
static bool ispart(const char *s){if(strncmp(s,"/dev/block/sd",13))return false;s+=13;const char *p=s;while(*s>='a'&&*s<='z')s++;if(s==p)return false;p=s;while(*s>='0'&&*s<='9')s++;return s>p && !*s;}
static bool exact(const char *path, struct stat *s,bool dir){char real[PATH_MAX];return realpath(path,real)&&!strcmp(real,path)&&lstat(path,s)==0&&(dir?S_ISDIR(s->st_mode):S_ISREG(s->st_mode));}
static bool oneline(const char *p,const char *want,bool matchline){FILE*f=fopen(p,"re");if(!f)return false;char buf[256];int total=0,n=0;while(fgets(buf,sizeof(buf),f)){buf[strcspn(buf,"\r\n")]=0;total++;n+=!strcmp(buf,want);}bool ok=!ferror(f)&&(matchline?n==1:n==1&&total==1);fclose(f);return ok;}
/* Genuine named remoteproc states from the measured same board, not properties.
 * Do not start, stop or recover a processor.  Require two consecutive live
 * snapshots of all four suppliers and the previously used 120s boot floor. */
static bool suppliers(const char *base) {
 const char *names[]={"slpi","modem","cdsp","adsp"}; unsigned mask=0;
 for(unsigned i=0;i<4;i++){char id[PATH_MAX],st[PATH_MAX];
  if(snprintf(id,sizeof(id),"%s/remoteproc%u/name",base,i)>=(int)sizeof(id)||
     snprintf(st,sizeof(st),"%s/remoteproc%u/state",base,i)>=(int)sizeof(st))return false;
  if(!oneline(st,"running",false))return false;
  unsigned bit=0;
  for(unsigned j=0;j<4;j++)if(oneline(id,names[j],false))bit=1u<<j;
  if(!bit||(mask&bit))return false;
  mask|=bit;
 }
 return mask==15;
}
static bool ready(void) {struct timespec ts;
 return !clock_gettime(CLOCK_BOOTTIME,&ts)&&ts.tv_sec>=120&&suppliers("/sys/class/remoteproc");}
static void await_suppliers(void){
 unsigned good=0;while(good<2){if(ready())good++;else good=0;if(good<2)sleep(3);}
}
static bool empty(const char*p){DIR*d=opendir(p);if(!d)return false;bool ok=true;struct dirent *e;errno=0;while((e=readdir(d)))if(strcmp(e->d_name,".")&&strcmp(e->d_name,"..")){ok=false;break;} if(errno)ok=false;closedir(d);return ok;}
static bool partition(dev_t *dev){char resolved[PATH_MAX],p[PATH_MAX],sys[64],id[64];struct stat st;if(!realpath(BYNAME,resolved)||!ispart(resolved)||lstat(resolved,&st)||!S_ISBLK(st.st_mode))return false;
const char *b=strrchr(resolved,'/')+1;if(snprintf(sys,sizeof(sys),"/sys/class/block/%s",b)>=(int)sizeof(sys))return false;
snprintf(p,sizeof(p),"%s/uevent",sys);if(!oneline(p,"PARTNAME=persist",true))return false;snprintf(p,sizeof(p),"%s/ro",sys);if(!oneline(p,"1",false))return false;snprintf(p,sizeof(p),"%s/dev",sys);snprintf(id,sizeof(id),"%u:%u",major(st.st_rdev),minor(st.st_rdev));if(!oneline(p,id,false))return false;*dev=st.st_rdev;return true;}
static bool below(const char *p,const char *d){size_t n=strlen(d);return !strncmp(p,d,n)&&(!p[n]||p[n]=='/');}
static bool inventory(FILE*f,dev_t dev,struct snapshot *m){char *line=NULL;size_t size=0;bool ok=true;unsigned nm=0;memset(m,0,sizeof(*m));while(ok&&getline(&line,&size,f)>=0){
char *ls[125],*t,*ctx;unsigned n=0;for(t=strtok_r(line," \n",&ctx);t&&n<125;t=strtok_r(NULL," \n",&ctx))ls[n++]=t;
unsigned j=6;while(j<n&&strcmp(ls[j],"-"))j++;if(n>=125||j+4!=n||j<6){ok=false;break;}nm++;
unsigned ma,mi;char extra;if(sscanf(ls[2],"%u:%u%c",&ma,&mi,&extra)!=2){ok=false;break;}
const char *r=ls[3],*p=ls[4],*flags=ls[5],*fs=ls[j+1],*sbf=ls[j+3];
bool sameblk=ma==major(dev)&&mi==minor(dev);
if(!strcmp(p,"/mnt")){if(m->ram||strcmp(r,"/")||strcmp(fs,"tmpfs")||!opt(flags,"rw"))ok=false; m->ram=true;continue;}
if(!strcmp(p,"/mnt/vendor")||!strcmp(p,ROOT)){ok=false;break;}
bool src=!strcmp(p,SOURCE),sub=!strcmp(p,AUDIO);if(src||sub){
if(!sameblk||strcmp(fs,"ext4")||strcmp(r,src?"/":"/audio")||!opt(flags,"ro")||!opt(flags,"nosuid")||!opt(flags,"nodev")||!opt(flags,"noexec")||!opt(flags,"noatime")||!opt(sbf,"ro")||(!opt(sbf,"noload")&&!opt(sbf,"norecovery"))||(src?m->src:m->sub)){ok=false;break;}if(src)m->src=true;else m->sub=true;}
else if(sameblk||below(p,SOURCE)||below(p,AUDIO)||below(p,ROOT "/data")||below(p,ROOT "/secnvm")){ok=false;break;}
} if(ferror(f))ok=false;free(line);return ok&&nm&&m->ram&&(!m->sub||m->src);}
static bool metadata(const char*p,struct stat*s){char label[128]; if(!exact(p,s,false)||s->st_nlink!=1||(s->st_size!=24 && s->st_size!=32))return false;
ssize_t n=lgetxattr(p,"security.selinux",label,sizeof(label));const char want[]="u:object_r:persist_audio_file:s0";return (n==(ssize_t)sizeof(want)||n==(ssize_t)sizeof(want)-1)&&!memcmp(label,want,(size_t)n);}
static int run(const char *phase){const bool first=!strcmp(phase,"pre"),second=!strcmp(phase,"source"),final=!strcmp(phase,"bound");if(!first&&!second&&!final)return err("bad phase");
retry_suppliers:
if(!oneline("/sys/fs/selinux/enforce","1",false))return err("SELinux not Enforcing");
await_suppliers();
dev_t dev;if(!partition(&dev))return err("original read-only GPT source not proven");
struct stat ram,s,src,cal,checked;struct statfs tmp;if(!exact("/mnt",&ram,true)||statfs("/mnt",&tmp)||tmp.f_type!=TMPFS_MAGIC)return err("not original RAM mount");
const char *dirs[]={"/mnt/vendor",ROOT,ROOT "/data",ROOT "/secnvm"};for(size_t i=0;i<sizeof(dirs)/sizeof(dirs[0]);i++)if(!exact(dirs[i],&s,true)||s.st_dev!=ram.st_dev)return err("existing RAM/security paths changed");
char alias[PATH_MAX];if(!realpath("/persist",alias)||strcmp(alias,ROOT)||lstat("/persist",&s)||!S_ISLNK(s.st_mode))return err("stock alias absent");
FILE *f=fopen("/proc/self/mountinfo","re");struct snapshot st;bool ok=f&&inventory(f,dev,&st);if(f)fclose(f);if(!ok)return err("mount inventory unexpected");
if(!exact(AUDIO,&s,true))return err("stock audio destination redirected or absent");
if(!st.sub&&(s.st_dev!=ram.st_dev||!empty(AUDIO)))return err("would shadow existing audio data");
if(!st.src){if(!first)return err("init source mount failed"); if(lstat(SOURCE,&s)==0){if(!exact(SOURCE,&s,true)||s.st_dev!=ram.st_dev||s.st_uid!=0||(s.st_mode&0022)||!empty(SOURCE))return err("source target not dedicated empty RAM");}else if(errno!=ENOENT)return err("uninspectable source target"); if(!ready())goto retry_suppliers; return __system_property_set(STAGE_PROP,"mount")?err("publish mount request rejected"):0;}
if(!exact(SOURCE,&s,true)||s.st_dev!=dev||!exact(SOURCE "/audio",&src,true)||src.st_dev!=dev||!metadata(SOURCE "/audio" XCAL,&cal)||cal.st_dev!=dev)return err("original mounted calibration metadata not verified");
if(!st.sub){if(final)return err("init subtree bind failed");if(!ready())goto retry_suppliers; return __system_property_set(STAGE_PROP,"bind")?err("publish bind request rejected"):0;}
if(!exact(AUDIO,&s,true)||!same(&src,&s)||!metadata(AUDIO XCAL,&checked)||!same(&cal,&checked))return err("different physical calibration object");
if(!ready())goto retry_suppliers;
if(!final)return __system_property_set(STAGE_PROP,"verify")?err("publish final verification request rejected"):0;
if(__system_property_set(STAGE_PROP,"ready"))return err("publish verified source failed");
fprintf(stderr,"flame-audio-persist: original read-only calibration subtree verified (no bytes read)\n");return 0;}
int main(int n,char**v){if(n!=2)return err("wrong argument count");return run(v[1]);}
