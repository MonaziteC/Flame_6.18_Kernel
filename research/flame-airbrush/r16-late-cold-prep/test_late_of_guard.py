#!/usr/bin/env python3
"""Independent source-extracted OF predicate fixture, not concurrency test.
Usage: python3 test_of_guard.py path/to/current/lease.c
"""
from pathlib import Path
import tempfile,subprocess,sys
s=Path(sys.argv[1]).read_text()
src=s[s.index('bool flame_abc_variant_enabled('):s.index('/* Only manual sysfs unbind')]
header=r'''
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
#define QUP "/soc@0/geniqup@cc0000"
#define VENUS "/soc@0/video-codec@aa00000"
#define READ_ONCE(x) (x)
static bool venus_claimed;
#define SE QUP "/i2c@c84000"
#define ID SE "/s2mpg01-id@66"
#define SPMI "/soc@0/spmi@c440000"
#define PM SPMI "/pmic@4"
#define GPIO PM "/gpio@c000"
#define TLMM "/soc@0/pinctrl@3100000"
#define ARRAY_SIZE(x) (sizeof(x)/sizeof(x[0]))
struct device_node {const char*full_name;struct device_node *parent;};
struct device_node root={"/",NULL},soc={"/soc@0",&root},qup={QUP,&soc},se={SE,&qup},id={ID,&se},spmi={SPMI,&soc},pm={PM,&spmi},gpio={GPIO,&pm},tl={TLMM,&soc},pcie={"/soc@0/pcie@1c08000",&soc},phy={"/soc@0/phy@1c0e000",&soc},profile={"/airbrush-profile",&root},gcc={"/soc@0/clock-controller@100000",&soc},gpi={"/soc@0/dma-controller@c00000",&soc},smmu={"/soc@0/iommu@15000000",&soc},rsc={"/soc@0/rsc@18200000",&soc},rclk={"/soc@0/rsc@18200000/clock-controller",&rsc},gic={"/soc@0/interrupt-controller@17a00000",&soc},pdc={"/soc@0/interrupt-controller@b220000",&soc},clocks={"/clocks",&root},sleep={"/clocks/sleep-clk",&clocks},xo={"/clocks/xo-board",&clocks},psci={"/psci",&root},pdom={"/psci/power-domain-cpu-cluster0",&psci},spise={QUP "/spi@c84000",&qup},venus={"/soc@0/video-codec@aa00000",&soc},camera={"/soc@0/camss@ac65000",&soc},touch={"/soc@0/geniqup@cc0000/spi@c8c000",&qup},qup2={"/soc@0/geniqup@ac0000",&soc},spi9={"/soc@0/geniqup@ac0000/spi@a84000",&qup2},uart9={"/soc@0/geniqup@ac0000/serial@a84000",&qup2},spi15={QUP "/spi@c94000",&qup},other={"/soc@0/geniqup@ac0000/spi@a88000",&qup2};
static struct device_node *nodes[]={&root,&soc,&qup,&se,&id,&spmi,&pm,&gpio,&tl,&pcie,&phy,&profile,&gcc,&gpi,&smmu,&rsc,&rclk,&gic,&pdc,&clocks,&sleep,&xo,&psci,&pdom,&spise,&qup2,&spi9,&uart9,&spi15,&venus,&camera,&touch,&other};
static struct device_node *of_find_node_by_path(const char*p){for(unsigned i=0;i<ARRAY_SIZE(nodes);++i)if(!strcmp(p,nodes[i]->full_name))return nodes[i];return NULL;}
static void of_node_put(struct device_node*p){}
static bool enabled=true,board=true,matching=true,active_se=true;
static const char *status="disabled";
static int of_property_read_string(struct device_node*n,const char*k,const char**v){if(n==&id&&!strcmp(k,"status")){*v=status;return 0;}return -1;}
static bool of_device_is_available(struct device_node*n){return n==&se&&active_se;}
static bool of_property_read_bool(struct device_node*n,const char*k){return n==&se&&enabled&&!strcmp(k,"google,flame-abc-late-id");}
static bool of_device_is_compatible(struct device_node*n,const char*k){return n==&id&&matching&&!strcmp(k,"google,flame-s2mpg01-cold-id");}
static bool of_machine_is_compatible(const char*k){return board&&!strcmp(k,"google,floral-sm8150");}
static const char*kbasename(const char*s){const char *x=strrchr(s,'/');return x?x+1:s;}
'''
tests=r'''
int main(void){
  assert(flame_abc_variant_enabled());for(unsigned i=0;i<29;++i) {if(!flame_abc_of_frozen(nodes[i]))printf("missing %s\n",nodes[i]->full_name);assert(flame_abc_of_frozen(nodes[i]));}
  assert(flame_abc_of_frozen(&venus));
  struct device_node vchild={"decoder",&venus};assert(flame_abc_of_frozen(&vchild));
  venus_claimed=true;assert(!flame_abc_of_frozen(&venus));assert(!flame_abc_of_frozen(&vchild));
  assert(!flame_abc_of_frozen(&camera));assert(!flame_abc_of_frozen(&touch));assert(!flame_abc_of_frozen(&other));
  struct device_node newchild={"new",&se};assert(flame_abc_of_frozen(&newchild));
  struct device_node newgrp={"newgroup",&tl};assert(flame_abc_of_frozen(&newgrp));
  struct device_node dupse={"i2c@c84000",&qup};assert(flame_abc_of_frozen(&dupse));
  struct device_node dupsechild={"new",&dupse};assert(flame_abc_of_frozen(&dupsechild));
  status="okay";assert(!flame_abc_variant_enabled());status="reserved";assert(!flame_abc_variant_enabled());status="disabled";
  active_se=false;assert(!flame_abc_variant_enabled());active_se=true;
  matching=false;assert(!flame_abc_variant_enabled());matching=true;
  board=false;assert(!flame_abc_variant_enabled());board=true;
  enabled=false;for(unsigned i=0;i<ARRAY_SIZE(nodes);++i)assert(!flame_abc_of_frozen(nodes[i]));
  puts("PASS: actual OF predicate, 29 protected direct nodes + 4 child/duplicate, exact disabled-template variant, Venus blocked until claim; Camera/touch unaffected, normal boot unaffected. Structural mocked OF test, not concurrency proof.");
}
'''
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp)/'test.c';p.write_text(header+src+tests);subprocess.run(['cc','-std=c11','-Wall','-Werror',str(p),'-o',str(p.with_suffix(''))],check=True);subprocess.run([str(p.with_suffix(''))],check=True)
