#!/usr/bin/env python3
from pathlib import Path
import subprocess,sys,tempfile
scratch=tempfile.TemporaryDirectory(prefix='flame-socinfo-');p=Path(scratch.name)
s=(Path(sys.argv[1])/'drivers/soc/qcom/socinfo.c').read_text(); start=s.index('static const char *const socinfo_hw_platform_names[]'); end=s.index('static int qcom_socinfo_probe(',start)
# Use the actual candidate functions, not a duplicate implementation.
prod=s[start:end]
pre=r'''
#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <sys/types.h>
#include <stdlib.h>
#include <stdarg.h>
typedef uint32_t u32;
#define SOCINFO_MAJOR(x) (((x)>>16)&0xffff)
#define SOCINFO_MINOR(x) ((x)&0xffff)
#define le32_to_cpu(x) (x)
#define ARRAY_SIZE(x) (sizeof(x)/sizeof((x)[0]))
#define offsetofend(t,m) (offsetof(t,m)+sizeof(((t *)0)->m))
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
#define sysfs_attr_init(a) ((void)(a))
struct socinfo { u32 fmt,id,ver; char build_id[32]; u32 raw_id,raw_ver,hw_plat; };
struct device { int dummy; };
struct attribute { const char *name; unsigned mode; };
struct device_attribute { struct attribute attr; ssize_t (*show)(struct device*,struct device_attribute*,char*); void *store; };
struct attribute_group { struct attribute **attrs; };
struct soc_device_attribute { const struct attribute_group *custom_attr_group; };
struct qcom_socinfo { struct soc_device_attribute attr; struct device_attribute hw_platform_attr; struct attribute *hw_platform_attrs[2]; struct attribute_group hw_platform_group; const char *hw_platform_name; };
static ssize_t sysfs_emit(char *buf,const char *fmt,...) { va_list args; va_start(args,fmt); ssize_t r=vsnprintf(buf,4096,fmt,args); va_end(args); return r; }
'''
post=r'''
int main(void) {
  const char *expect[35]={[0]="Unknown",[1]="Surf",[2]="FFA",[3]="Fluid",[4]="SVLTE_FFA",[5]="OEM",[7]="MDM_MTP_NO_DISPLAY",[8]="MTP",[9]="Liquid",[10]="Dragon",[11]="QRD",[13]="HRD",[14]="DTV",[21]="RCM",[23]="STP",[24]="SBC",[25]="ADP",[31]="HDK",[32]="IOT",[34]="IDP"};
  unsigned count=0;
  for(unsigned fmt=0;fmt<64;fmt++) for(unsigned id=0;id<129;id++) {
    struct socinfo info={.fmt=fmt,.hw_plat=id};
    struct qcom_socinfo qs={0};
    socinfo_hw_platform_init(&qs,&info,sizeof(info));
    const char *name=fmt>=3 && id<35 ? expect[id] : NULL;
    if(!name) { assert(!qs.hw_platform_name&&!qs.attr.custom_attr_group); }
    else {
      assert(qs.hw_platform_name && !strcmp(name,qs.hw_platform_name));
      assert(qs.attr.custom_attr_group && qs.attr.custom_attr_group->attrs[0]==&qs.hw_platform_attr.attr);
      assert(!qs.attr.custom_attr_group->attrs[1]&&qs.hw_platform_attr.attr.mode==0444&&!qs.hw_platform_attr.store);
      char b[4096]; assert(qs.hw_platform_attr.show(NULL,&qs.hw_platform_attr,b)==(ssize_t)(strlen(name)+1));
      assert(!strncmp(name,b,strlen(name))&&b[strlen(name)]=='\n'&&b[strlen(name)+1]=='\0');
      info.hw_plat=0xffffffff; /* previously registered identity stays stable */
      assert(qs.hw_platform_attr.show(NULL,&qs.hw_platform_attr,b)==(ssize_t)(strlen(name)+1));
      assert(!strncmp(name,b,strlen(name)));
    } count++;
  }
  for(unsigned n=0;n<offsetofend(struct socinfo,hw_plat);n++) {
    struct socinfo info={.fmt=3,.hw_plat=5};
    assert(!socinfo_hw_platform_name(&info,n)); count++;
  }
  for(unsigned major=1;major<16;major++) {
    struct socinfo info={.fmt=(major<<16)|3,.hw_plat=5};
    assert(!socinfo_hw_platform_name(&info,sizeof(info))); count++;
  }
  struct socinfo bad={.fmt=3,.hw_plat=UINT32_MAX}; assert(!socinfo_hw_platform_name(&bad,sizeof(bad))); count++;
  struct socinfo a={.fmt=3,.hw_plat=5}, b={.fmt=4,.hw_plat=8}; struct qcom_socinfo q1={0},q2={0};
  socinfo_hw_platform_init(&q1,&a,sizeof(a)); socinfo_hw_platform_init(&q2,&b,sizeof(b));
  assert(q1.attr.custom_attr_group!=q2.attr.custom_attr_group);
  char buf[4096]; q1.hw_platform_attr.show(NULL,&q1.hw_platform_attr,buf); assert(!strcmp(buf,"OEM\n"));
  q2.hw_platform_attr.show(NULL,&q2.hw_platform_attr,buf); assert(!strcmp(buf,"MTP\n")); count++;
  puts("PASS actual socinfo source decode, bounded format/metadata, readonly per-instance lifecycle"); printf("cases=%u\n",count);
}
'''
(p/'socinfo-host.c').write_text(pre+prod+post)
subprocess.run(['cc','-std=c11','-Werror','-Wall','-Wextra','-Wno-unused-parameter','-fsanitize=undefined','-fno-sanitize-recover=all',str(p/'socinfo-host.c'),'-o',str(p/'socinfo-host')],check=True)
subprocess.run([str(p/'socinfo-host')],check=True)
