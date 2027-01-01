#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cat >"$tmp/test.c" <<'C'
// SPDX-License-Identifier: GPL-2.0-only
#include <stdio.h>
#include <assert.h>
#include <errno.h>
struct gpio_desc { int level; };
struct i2c_client { int reads; };
static int mode, high, low;
static struct gpio_desc pon, ready;
static int gpiod_get_value_cansleep(struct gpio_desc *p) {
    if (p==&ready && mode==2 && high) return -EIO;
    return p->level;
}
static int gpiod_direction_output(struct gpio_desc *p, int v) {
    assert(p==&pon && v==1);
    if (mode==3) return -EIO;
    high++;
    ready.level=mode!=4;
    p->level=v;
    return 0;
}
static int gpiod_set_value_cansleep(struct gpio_desc *p, int v) {
    assert(p==&pon && !v);
    low++;
    if(mode==8) return -EIO;
    ready.level=mode==9;
    p->level=v;
    return 0;
}
static int i2c_smbus_read_byte_data(struct i2c_client *c,int r){
    assert(!r && pon.level && ready.level);
    c->reads++;
    if(mode==5 || (mode==6 && c->reads==2)) return -EIO;
    if(mode==10 && c->reads==2) ready.level=0;
    return mode==7 ? c->reads : 42;
}
#define msleep(x) ((void)0)
#define usleep_range(x,y) ((void)0)
#define read_poll_timeout(fn,v,cond,min,max,prior,p) ((v)=fn(p),(cond)?0:-ETIMEDOUT)
C
sed -n '/^static int ab_measure_id(/,/^}/p' identify.inc >>"$tmp/test.c"
cat >>"$tmp/test.c" <<'C'
int main(void) {
    for(mode=0;mode<=11;mode++){
        struct i2c_client c={0};
        high=low=0;
        pon.level=mode==11;
        ready.level=mode==1;
        int v=ab_measure_id(&c,&pon,&ready);
        if(!mode) assert(v==42 && c.reads==2);
        else assert(v<0);
        assert(high==low && high<=1);
        if(mode==1 || mode==11 || mode==3) assert(!high && !c.reads);
        if(mode!=8 && mode!=11) assert(!pon.level);
    }
    puts("PASS 12 mocked PMIC ID paths including failed shutdown detection");
}
C
cc -Wall -Wextra -Werror -fsanitize=address,undefined -no-pie "$tmp/test.c" -o "$tmp/test"
ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=halt_on_error=1 "$tmp/test"
