// SPDX-License-Identifier: GPL-2.0-only
#include <stdbool.h>
#include <errno.h>
#include <assert.h>
#include <stdio.h>
typedef unsigned char u8;
#include "cold-seq.h"
struct f {
 int pre, set_high,set_low,hi[3],lo,read[2];
 int up,down,nhi,nlo,nread,gap;
};
static int pre(void *p){return ((struct f*)p)->pre;}
static int pon(void *p,bool on){struct f *x=p;if(on){x->up++;return x->set_high;}x->down++;return x->set_low;}
static int ready(void *p,bool on){struct f *x=p;if(on){assert(x->nhi<3);return x->hi[x->nhi++];}x->nlo++;return x->lo;}
static int id(void *p){struct f *x=p; assert(x->nread<2);return x->read[x->nread++];}
static void delay(void *p){((struct f*)p)->gap++;}
static void check(struct f x,int ret,bool reserve,int nup,int ndown,int reads,int lows,int val)
{
 static const struct cold_ops ops={pre,pon,ready,id,delay};
 bool owned=99; u8 b=0x88;
 assert(cold_once(&ops,&x,&owned,&b)==ret);
 assert(owned==reserve && x.up==nup && x.down==ndown && x.nread==reads && x.nlo==lows && b==val);
}
int main(void){
 check((struct f){.read={0x42,0x42}},0,false,1,1,2,1,0x42);
 check((struct f){.read={0,0}},0,false,1,1,2,1,0);
 check((struct f){.read={0xff,0xff}},0,false,1,1,2,1,0xff);
 check((struct f){.pre=-EBUSY},-EBUSY,false,0,0,0,0,0x88);
 check((struct f){.pre=-EPROTO},-EPROTO,false,0,0,0,0,0x88);
 check((struct f){.set_high=-EIO},-EIO,false,1,1,0,1,0x88);
 check((struct f){.hi={-ETIMEDOUT}},-ETIMEDOUT,false,1,1,0,1,0x88);
 check((struct f){.read={-ENXIO}},-ENXIO,false,1,1,1,1,0x88);
 check((struct f){.read={256}},-EIO,false,1,1,1,1,0x88);
 check((struct f){.hi={0,-EHOSTDOWN}},-EHOSTDOWN,false,1,1,1,1,0x88);
 check((struct f){.read={1,2}},-EIO,false,1,1,2,1,0x88);
 check((struct f){.read={1,-EIO}},-EIO,false,1,1,2,1,0x88);
 check((struct f){.hi={0,0,-EPROTO}},-EPROTO,false,1,1,2,1,0x88);
 check((struct f){.read={9,9},.set_low=-EIO},-EIO,true,1,1,2,0,0x88);
 check((struct f){.read={9,9},.lo=-ETIMEDOUT},-ETIMEDOUT,true,1,1,2,1,0x88);
 check((struct f){.set_high=-EINVAL,.set_low=-EIO},-EIO,true,1,1,0,0,0x88);
 check((struct f){.set_high=-EINVAL,.lo=-EPROTO},-EPROTO,true,1,1,0,1,0x88);
 puts("17 cold sequence cases PASS. No hardware test.");
}
