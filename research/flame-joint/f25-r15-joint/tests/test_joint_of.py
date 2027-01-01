#!/usr/bin/env python3
"""Independent source-extracted OF predicate fixture, not concurrency test.
Usage: python3 test_of_guard.py path/to/current/lease.c
"""
from pathlib import Path
import tempfile,subprocess,sys
s=Path(sys.argv[1]).read_text()
src=s[s.index('static bool frozen_match('):s.index('/* Only manual sysfs unbind')]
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
struct device_node root={"/",NULL},soc={"/soc@0",&root},qup={QUP,&soc},se={SE,&qup},id={ID,&se},spmi={SPMI,&soc},pm={PM,&spmi},gpio={GPIO,&pm},tl={TLMM,&soc},pcie={"/soc@0/pcie@1c08000",&soc},phy={"/soc@0/phy@1c0e000",&soc},profile={"/airbrush-profile",&root},gcc={"/soc@0/clock-controller@100000",&soc},gpi={"/soc@0/dma-controller@c00000",&soc},smmu={"/soc@0/iommu@15000000",&soc},rsc={"/soc@0/rsc@18200000",&soc},rclk={"/soc@0/rsc@18200000/clock-controller",&rsc},gic={"/soc@0/interrupt-controller@17a00000",&soc},pdc={"/soc@0/interrupt-controller@b220000",&soc},clocks={"/clocks",&root},sleep={"/clocks/sleep-clk",&clocks},xo={"/clocks/xo-board",&clocks},psci={"/psci",&root},pdom={"/psci/power-domain-cpu-cluster0",&psci},spise={QUP "/spi@c84000",&qup},venus={"/soc@0/video-codec@aa00000",&soc},camera={"/soc@0/camss@ac65000",&soc},touch={"/soc@0/geniqup@cc0000/spi@c8c000",&qup};
static struct device_node *nodes[]={&root,&soc,&qup,&se,&id,&spmi,&pm,&gpio,&tl,&pcie,&phy,&profile,&gcc,&gpi,&smmu,&rsc,&rclk,&gic,&pdc,&clocks,&sleep,&xo,&psci,&pdom,&spise,&venus,&camera,&touch};
static struct device_node *of_find_node_by_path(const char*p){for(unsigned i=0;i<ARRAY_SIZE(nodes);++i)if(!strcmp(p,nodes[i]->full_name))return nodes[i];return NULL;}
static void of_node_put(struct device_node*p){}
static bool enabled=true;
static bool variant(void){return enabled;}
static const char*kbasename(const char*s){const char *x=strrchr(s,'/');return x?x+1:s;}
'''
tests=r'''
int main(void){
  for(unsigned i=0;i<25;++i) {if(!flame_abc_of_frozen(nodes[i]))printf("missing %s\n",nodes[i]->full_name);assert(flame_abc_of_frozen(nodes[i]));}
  assert(flame_abc_of_frozen(&venus));
  struct device_node vchild={"decoder",&venus};assert(flame_abc_of_frozen(&vchild));
  venus_claimed=true;assert(!flame_abc_of_frozen(&venus));assert(!flame_abc_of_frozen(&vchild));
  assert(!flame_abc_of_frozen(&camera));assert(!flame_abc_of_frozen(&touch));
  struct device_node newchild={"new",&se};assert(flame_abc_of_frozen(&newchild));
  struct device_node newgrp={"newgroup",&tl};assert(flame_abc_of_frozen(&newgrp));
  struct device_node dupse={"i2c@c84000",&qup};assert(flame_abc_of_frozen(&dupse));
  struct device_node dupsechild={"new",&dupse};assert(flame_abc_of_frozen(&dupsechild));
  enabled=false;for(unsigned i=0;i<ARRAY_SIZE(nodes);++i)assert(!flame_abc_of_frozen(nodes[i]));
  puts("PASS: actual OF predicate, 25 protected direct nodes + 4 child/duplicate, Venus blocked until claim; Camera/touch unaffected, normal boot unaffected. Structural mocked OF test, not concurrency proof.");
}
'''
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp)/'test.c';p.write_text(header+src+tests);subprocess.run(['cc','-std=c11','-Wall','-Werror',str(p),'-o',str(p.with_suffix(''))],check=True);subprocess.run([str(p.with_suffix(''))],check=True)
