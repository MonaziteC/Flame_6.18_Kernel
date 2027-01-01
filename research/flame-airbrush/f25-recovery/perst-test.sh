#!/bin/bash
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
cat >"$tmp/test.c" <<'C'
// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
struct gpio_desc {int level; bool active_low;};
struct qcom_pcie_port {struct gpio_desc *reset;};
struct ports {int len; struct qcom_pcie_port *p;};
struct qcom_pcie {bool abc; struct ports ports;};
#define list_is_singular(x) ((x)->len==1)
#define list_first_entry(x,type,member) ((x)->p)
static int calls, reads, sleeps, generic, mode;
static void qcom_ep_reset_assert(struct qcom_pcie *p) {assert(!p->abc);generic=1;}
static void qcom_ep_reset_deassert(struct qcom_pcie *p) {assert(!p->abc);generic=2;}
static bool gpiod_is_active_low(struct gpio_desc *p){return p->active_low;}
static int gpiod_set_value_cansleep(struct gpio_desc *p,bool v){
 calls++;
 if(mode!=2) p->level=v;
 return mode==1 ? -EIO : 0;
}
static int gpiod_get_value_cansleep(struct gpio_desc *p){reads++;return mode==3 ? -EIO : p->level;}
#define PCIE_T_PVPERL_MS 100
#define PERST_DELAY_US 1000
static void msleep(int ms){assert(ms==100);sleeps++;}
static void usleep_range(int a,int b){assert(a==PERST_DELAY_US && b==a+500);}
C
sed -n '/^+static int floral_set_perst(/,/^+}/s/^+//p' 0001-floral-host.patch >>"$tmp/test.c"
cat >>"$tmp/test.c" <<'C'
int main(void){
 struct gpio_desc pin={0};struct qcom_pcie_port port={&pin};
 struct qcom_pcie p={.abc=false,.ports={1,&port}};
 int n=0;
 for(int v=0;v<2;v++){
  p.abc=false;calls=reads=generic=0;
  assert(!floral_set_perst(&p,v) && generic==(v?1:2) && !calls && !reads);n++;
  p.abc=true;
  p.ports.len=0;assert(floral_set_perst(&p,v)==-ENODEV);n++;
  p.ports.len=2;assert(floral_set_perst(&p,v)==-ENODEV);n++;
  p.ports.len=1;port.reset=NULL;assert(floral_set_perst(&p,v)==-EINVAL);n++;
  port.reset=&pin;pin.active_low=false;assert(floral_set_perst(&p,v)==-EINVAL);n++;
  assert(!calls && !reads);
  pin.active_low=true;
  for(mode=0;mode<4;mode++){
   calls=reads=sleeps=0;pin.level=!v;
   assert(floral_set_perst(&p,v)==(mode ? -EIO : 0));n++;
   assert(calls==1 && reads==(mode!=1) && sleeps==!v);
  }
 }
 printf("PASS %d PERST assertion/release paths (generic untouched)\n",n);
}
C
cc -Wall -Wextra -Werror -fsanitize=address,undefined -no-pie "$tmp/test.c" -o "$tmp/test"
ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=halt_on_error=1 "$tmp/test"
