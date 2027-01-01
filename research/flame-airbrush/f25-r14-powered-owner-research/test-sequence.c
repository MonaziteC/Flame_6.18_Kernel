// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
typedef unsigned char u8;
#include "read-sequence.h"
struct fixture {int ready[3], data[2], nready, nread, gaps, used; };
static int ready(void *x){ struct fixture *f=x;assert(f->nready<3);return f->ready[f->nready++]; }
static int spend(void *x){ struct fixture *f=x; return f->used++?-EALREADY:0; }
static int chip(void *x){ struct fixture *f=x;assert(f->nread<2);return f->data[f->nread++]; }
static void waitgap(void *x){ ((struct fixture*)x)->gaps++; }
static void check(struct fixture f,int expected,int rn,int reads,int gaps,int used,int result){
	static const struct flame_seq_ops ops={ready,spend,chip,waitgap};
	u8 out=0x88;
	assert(flame_obs_seq(&ops,&f,&out)==expected);
	assert(f.nread==reads && f.nready==rn && f.gaps==gaps && f.used==used);
	assert(out==result);
}
int main(void){
	check((struct fixture){.data={0x42,0x42}},0,3,2,1,1,0x42);
	check((struct fixture){.data={0xff,0xff}},0,3,2,1,1,0xff);
	check((struct fixture){.ready={-EHOSTDOWN}},-EHOSTDOWN,1,0,0,0,0x88);
	check((struct fixture){.ready={-EPROTO}},-EPROTO,1,0,0,0,0x88);
	check((struct fixture){.used=1},-EALREADY,1,0,0,2,0x88);
	check((struct fixture){.data={-ENXIO}},-ENXIO,1,1,0,1,0x88);
	check((struct fixture){.data={256}},-EIO,1,1,0,1,0x88);
	check((struct fixture){.ready={0,-EHOSTDOWN}},-EHOSTDOWN,2,1,1,1,0x88);
	check((struct fixture){.data={1,-ETIMEDOUT}},-ETIMEDOUT,2,2,1,1,0x88);
	check((struct fixture){.data={1,2}},-EIO,2,2,1,1,0x88);
	check((struct fixture){.ready={0,0,-EHOSTDOWN}},-EHOSTDOWN,3,2,1,1,0x88);
	check((struct fixture){.data={0,0}},0,3,2,1,1,0);
	puts("12 powered-owner sequencing cases passed; byte is observed PMIC revision, not ASIC qualification.");
}
