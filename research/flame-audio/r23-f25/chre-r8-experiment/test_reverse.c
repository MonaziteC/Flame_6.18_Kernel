/* Actual generated apps_std ABI methods, mock transport and real temporary FILE. */
#define _GNU_SOURCE
#include <sys/stat.h>
#include <stdint.h>
#include <stdbool.h>
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#include <errno.h>
#include <string.h>
#include <unistd.h>
#include <pthread.h>
#define __QAIC_IMPL(x) x
#define __QAIC_IMPL_ATTRIBUTE
#define AEE_SUCCESS 0
#define AEE_EBADPARM EINVAL
#define AEE_ENOMEMORY ENOMEM
#define AEE_ENORPCMEMORY ENOMEM
#define AEE_EFILE EIO
#define AEE_ERPC EIO
#define ERRNO (errno?errno:EIO)
#define VERIFYC(cond,err) do {if(!(cond)){nErr=(err);goto bail;}}while(0)
#define VERIFY(cond) do {if(!(cond)){if(!nErr)nErr=EIO;goto bail;}}while(0)
#define PROFILE_ALWAYS(t,...) do{__VA_ARGS__;}while(0)
#define FARF(...)
#define FASTRPC_ATRACE_BEGIN_L(...)
#define FASTRPC_ATRACE_END_L(...)
#define FASTRPC_ATRACE_END(...)
#define VERIFY_WPRINTF(...)
#define FREEIF(p) do{free(p);p=NULL;}while(0)
#define ADSP_LIBRARY_PATH "ADSP_LIBRARY_PATH"
#define DSP_LIBRARY_PATH "DSP_LIBRARY_PATH"
#define OEM_CONFIG_FILE_NAME "oem"
#define RPC_VERSION_FILE_NAME "version"
#define TESTSIG_FILE_NAME "testsig"
#define GET_DOMAIN_FROM_EFFEC_DOMAIN_ID(x) (x)
#define RPCMEM_HEAP_DEFAULT 0
#define FASTRPC_MAP_FD 2
typedef struct {int n;} QNode;
struct mem_io_to_fd{QNode qn;int size,fd,fdfile;FILE *stream;void *buf;};
static struct mem_io_to_fd* queued;
static struct{pthread_mutex_t mut;int ql;}fdlist={.mut=PTHREAD_MUTEX_INITIALIZER};
static int allocs,maps,unmaps,freed,seen,case_id,read_count;
static char last[256];
static const char *good="/vendor/dsp/sdsp/chre_pal.so";
static int get_current_domain(void){return 2;}
static const char *apps_std_domain_name(int d){assert(d==2);return "sdsp";}
static size_t test_strlcpy(char*d,const char*s,size_t n){size_t z=strlen(s);if(n){size_t v=z<n-1?z:n-1;memcpy(d,s,v);d[v]=0;}return z;}
static size_t test_strlcat(char*d,const char*s,size_t n){size_t z=strnlen(d,n);return z+test_strlcpy(d+z,s,n-z);}
 #define strlcpy test_strlcpy
#define strlcat test_strlcat
static int get_dirlist_from_env(const char *s,char**out){*out=strdup("/vendor/dsp");return *out?0:ENOMEM;}
static bool flame_abs19_allowed(const char *e,const char*d,const char*p,const char*m){return !strcmp(d,";")&&!strcmp(p,good)&&(!strcmp(m,"r")||!strcmp(m,"rb"));}
static FILE* flame_fopen(const char*p,const char*m){
  seen++;strlcpy(last,p,sizeof last);
  if(strcmp(p,good)||strcmp(m,"r")){errno=EACCES;return NULL;}
  FILE*f=tmpfile();assert(f);
  if(case_id==3){assert(!ftruncate(fileno(f),16*1024*1024+1));}
  else if(case_id!=4){assert(fwrite("123456",1,6,f)==6);rewind(f);}
  return f;
}
static ssize_t test_read(int fd,void*p,size_t len){
 read_count++;
 if(case_id==1&&read_count==1){errno=EINTR;return -1;}
 if(case_id==2&&read_count>1)return 0;
 if(len>2)len=2;
 return read(fd,p,len);
}
static void* rpcmem_alloc_internal(int a,int b,size_t n){allocs++;return malloc(n);}
static int rpcmem_to_fd(void*p){return case_id==5?-1:77;}
static void rpcmem_free_internal(void*p){freed++;free(p);}
static int fastrpc_mmap(int d,int fd,void*a,int offset,int len,int flags){
 assert(d==2&&fd==77&&len==6&&!memcmp(a,"123456",6)&&flags==FASTRPC_MAP_FD);
 maps++;return case_id==6?-7:0;
}
static int fastrpc_munmap(int d,int fd,void*a,int len){assert(fd==77&&len==6);unmaps++;return 0;}
static void QNode_CtorZ(QNode*q){q->n=0;}
static void QList_AppendNode(int*q,QNode*n){assert(!queued);queued=(struct mem_io_to_fd*)n;}
static void* test_calloc(size_t n,size_t s){if(case_id==7)return NULL;return calloc(n,s);}
#define read test_read
#define calloc test_calloc
#include "method.inc"
#undef read
#undef calloc
static void reset(int n){assert(!queued);allocs=maps=unmaps=freed=seen=read_count=0;case_id=n;last[0]=0;}
static void dispose(void){assert(queued&&queued->fd==77&&queued->size==6);assert(!memcmp(queued->buf,"123456",6));fclose(queued->stream);free(queued->buf);free(queued);queued=NULL;}
int main(void){
 int fd=42,len=42,rc;
 reset(0);rc=apps_std_fopen_with_env_fd("ADSP_LIBRARY_PATH",";","chre_pal.so","r",&fd,&len);
 assert(!rc&&fd==77&&len==6&&seen==1&&!strcmp(last,good)&&maps==1);dispose();
 reset(1);rc=apps_std_fopen_with_env_fd("DSP_LIBRARY_PATH",";",good,"r",&fd,&len);
 assert(!rc&&fd==77&&len==6&&read_count==4&&seen==1&&!strcmp(last,good));dispose();
 for(int n=2;n<=7;n++){reset(n);fd=len=42;rc=apps_std_fopen_fd(good,"r",&fd,&len);
  assert(rc&&fd==-1&&len==0&&!queued);
  if(n==2||n==5||n==6||n==7)assert(allocs==1&&freed==1);else assert(!allocs);
  assert(unmaps==(n==7));}
 reset(0);fd=len=42;assert(apps_std_fopen_with_env_fd("DSP_LIBRARY_PATH",";","/persist/sensors/registry/temp.json","r",&fd,&len)&&fd==-1&&!len&&!seen);
 fd=len=42;assert(apps_std_fopen_with_env_fd("OTHER",";",good,"r",&fd,&len)&&fd==-1&&!len&&!seen);
 fd=len=42;assert(apps_std_fopen_with_env_fd("DSP_LIBRARY_PATH","",good,"r",&fd,&len)&&fd==-1&&!len&&!seen);
 fd=len=42;assert(apps_std_fopen_with_env_fd("DSP_LIBRARY_PATH",";",good,"wb",&fd,&len)&&fd==-1&&!len&&!seen);
 assert(apps_std_fopen_fd(good,"r",NULL,&len));
 puts("Generated ID34/36: exact guarded absolute and domain relative path, actual complete partial-read/EINTR handling, oversized/empty/short-read/bad FD/map/alloc failure and required cleanup PASS (mock DMA)");
}
