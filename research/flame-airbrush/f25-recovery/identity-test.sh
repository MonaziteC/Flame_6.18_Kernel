#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cat >"$tmp/test.c" <<'C'
// SPDX-License-Identifier: GPL-2.0-only
#include <stdio.h>
#include <stdbool.h>
#include <assert.h>
#include <errno.h>
struct gpio_desc { int level; };
struct i2c_client { int reads; };
static int mode, up, down;
static struct gpio_desc pon, ready;
static int gpiod_get_value_cansleep(struct gpio_desc *p) {
    if (p==&ready && mode==2 && up && !down) return -EIO;
    if (p==&pon && mode==15 && !up) return -EIO;
    if (p==&ready && mode==16 && down) return -EIO;
    return p->level;
}
static int gpiod_direction_output(struct gpio_desc *p, int v) {
    assert(p==&pon);
    if (v) {
        assert(!up++ && !down);
        if(mode==3) return -EIO; /* no observable effect */
        ready.level=mode!=4;
        pon.level=1;
        return mode==12 ? -EIO : 0; /* applied before error */
    }
    assert(up && !down++);
    if(mode==8) return -EIO;
    ready.level=mode==9;
    pon.level=mode==13;
    return mode==14 ? -EIO : 0;
}
static int i2c_smbus_read_byte_data(struct i2c_client *c,int r){
    assert(!r && pon.level && ready.level && !down);
    c->reads++;
    if(mode==5 || (mode==6 && c->reads==2)) return -EIO;
    if(mode==10 && c->reads==2) ready.level=0;
    return mode==7 ? c->reads : 42;
}
#define msleep(x) ((void)0)
#define usleep_range(x,y) ((void)0)
#define read_poll_timeout(fn,v,cond,min,max,prior,p) ((v)=fn(p),(cond)?0:-ETIMEDOUT)
#include "pon-guard.h"
C
sed -n '/^static int ab_measure_id(/,/^}/p' identify.inc >>"$tmp/test.c"
cat >>"$tmp/test.c" <<'C'
int main(void) {
    for(mode=0;mode<=16;mode++){
        struct i2c_client c={0};
        up=down=0;
        pon.level=mode==11;
        ready.level=mode==1;
        int v=ab_measure_id(&c,&pon,&ready);
        if(!mode) assert(v==42 && c.reads==2);
        else assert(v<0);
        assert(up==down && up<=1);
        if(mode==1 || mode==11 || mode==15) assert(!up && !c.reads);
        if(mode==3 || mode==12) assert(up && down && !c.reads);
        if(mode!=8 && mode!=11 && mode!=13) assert(!pon.level);
    }
    /* Exercised by both the cold host and ID path. No success or release of
       ownership on a stuck pin, READY or ambiguous low drive. */
    for(mode=0;mode<=16;mode++) {
        bool owned=false;
        up=down=0; pon.level=mode==11; ready.level=mode==1;
        int start=abc_pon_start(&pon,&ready,&owned);
        bool adopted = !(mode==1 || mode==11 || mode==15);
        assert(owned==adopted);
        if(mode==3 || mode==12) assert(start<0 && owned);
        int stop=abc_pon_stop(&pon,&ready,&owned);
        bool failed = mode==8 || mode==9 || mode==13 || mode==14 || mode==16;
        assert((stop<0)==failed && owned==failed && down==adopted);
    }
    puts("PASS 17 identity + 17 shared PON owner/rollback paths");
}
C
cc -I. -Wall -Wextra -Werror -fsanitize=address,undefined -no-pie "$tmp/test.c" -o "$tmp/test"
ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=halt_on_error=1 "$tmp/test"
