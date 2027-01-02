// SPDX-License-Identifier: GPL-2.0-only
#include <stdbool.h>
#include <errno.h>
#include <assert.h>
#include <stdio.h>
#include <string.h>
typedef unsigned char u8;
#include "cold-seq.h"
#include "observed.h"
struct fake { int fail,off_fault,r,pre,ready,ups,downs; bool high; int a,b; };
static int pre(void *arg){
 struct fake *f=arg;
 assert(!f->high);
 return ++f->pre==3 ? (f->off_fault==3?-EBUSY:0) : f->fail==f->pre?-EPROTO:0;
}
static int pon(void *arg,bool on){
 struct fake *f=arg;
 f->high=on;
 if(on){assert(!f->ups++);return f->fail==3?-EIO:0;}
 assert(!f->downs++);return f->off_fault==1?-EIO:0;
}
static int ready(void *arg,bool on){
 struct fake *f=arg;assert(f->high==on);
 if(!on)return f->off_fault==2?-ETIMEDOUT:0;
 return f->fail==4+2*f->ready++?-ETIMEDOUT:0;
}
static int id(void *arg){
 struct fake *f=arg;assert(f->high&&f->r<2);
 return f->fail==5+2*f->r++?-ENXIO:f->r==1?f->a:f->b;
}
static void gap(void *p){(void)p;}
static int cases;
static void check(int fail,int off,int a,int b){
 const struct cold_ops ops={pre,pon,ready,id,gap};
 struct fake f={.fail=fail,.off_fault=off,.a=a,.b=b};
 bool owned=true;
 u8 out=77;struct cold_trace t;
 int rc=observed_once(&ops,&f,&owned,&out,&t);
 bool started=fail!=1&&fail!=2;
 bool first=fail||a!=b||a<0||a>255;
 assert(f.ups==started&&f.downs==started&&t.started==started&&!f.high);
 assert(owned==(started&&off)&&t.restored==(started&&!off));
 assert(!!t.release_error==owned&&!!t.error==first);
 assert(!!rc==(first||owned));
 assert(out==(rc?77:a));
 if(!rc)assert(t.reads==2);
 if(!fail&&a!=b&&a>=0&&a<256&&b>=0&&b<256)assert(!strcmp(t.first,"id-mismatch"));
 if(owned)assert(rc==t.release_error);
 cases++;
}
int main(void){
 for(int off=0;off<4;off++){
  for(int fail=0;fail<9;fail++)check(fail,off,2,2);
  check(0,off,1,256);check(0,off,256,0);
  for(int a=0;a<256;a++)for(int b=0;b<256;b++)check(0,off,a,b);
 }
 printf("%d handshake/rollback combinations OK\n",cases);return 0;
}
