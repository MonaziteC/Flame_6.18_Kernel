#define main run_listener
#include "listener.c"
#undef main
#include <stdio.h>
int errnum,mode,seen,failed,registered;
int* __errno(void){return &errnum;}
int __system_property_get(const char*k,char*v){
 const char*x=!strcmp(k,"ro.product.vendor.device")?"flame":!strcmp(k,ACK)||!strcmp(k,BASE "first_hal_released")?"0":"1";
 return snprintf(v,92,"%s",x);
}
int __system_property_set(const char*k,const char*v){
 if(!strcmp(k,ACK))registered+=*v=='1';
 if(!strcmp(k,BASE "rpc_failed"))failed++;
 if(!strcmp(v,"reverse/0/0"))seen++;
 return 0;
}
unsigned getuid(void){return 1000;}unsigned geteuid(void){return 1000;}unsigned getgid(void){return 1000;}unsigned getegid(void){return 1000;}
int __android_log_print(int l,const char*t,const char*f,...){return 0;}
int flame_registry_ready(void){return mode==1;}
int remote_handle_open(const char*name,unsigned*h){*h=4;return mode==2;}
int remote_handle_invoke(unsigned h,unsigned sc,void*args){return mode==3||h!=4||sc||args;}
unsigned flame_reverse_count(void){return 1;}
int fcntl(int f,int cmd,...){return 1;}
long readlink(const char*p,char*t,size_t n){return snprintf(t,n,"%s",mode==4?"bogus":"anon_inode:[eventfd]");}
int poll(struct pfd*p,unsigned n,int ms){p->revents=1;return 1;}
int eventfd_read(int f,uint64_t*v){*v=1;return 0;}
int main(void){
 char *a[]={"r5","sensorspd",0};
 for(mode=0;mode<5;mode++){
  failed=registered=seen=0;
  int rc=run_listener(2,a);
  if(!rc||failed!=1||seen!=(mode==0)||registered!=(mode==0))return 1;
 }
 puts("ARM64 simulated registration, reverse + exit, and four rejection paths passed");
}
