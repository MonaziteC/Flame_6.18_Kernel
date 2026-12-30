#include <stdbool.h>
#include <assert.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <sys/types.h>
typedef uint32_t u32;
#define ARRAY_SIZE(s) (sizeof(s)/sizeof((s)[0]))
#define offsetofend(t,f) (offsetof(t,f)+sizeof(((t *)0)->f))
#define container_of(p,t,f) ((t *)((char *)(p)-offsetof(t,f)))
#define le32_to_cpu(x) (x)
#define SOCINFO_MINOR(x) ((x)&65535u)
#define SOCINFO_MAJOR(x) ((x)>>16)
#define GFP_KERNEL 0
#define sysfs_emit(buf,...) snprintf(buf,4096,__VA_ARGS__)
#define sysfs_attr_init(a) (void)(a)
struct attribute {const char *name; unsigned int mode;};
struct device;
struct device_attribute {struct attribute attr; ssize_t (*show)(struct device *,struct device_attribute *,char *); ssize_t (*store)(struct device *,struct device_attribute *,const char *,size_t);};
struct attribute_group {const char *name; void *is_visible,*bin_attrs; struct attribute **attrs;};
struct soc_device_attribute {const struct attribute_group *custom_attr_group;};
struct device {void *p; int oom,warn;};
#define dev_warn(dev, ...) ((dev)->warn++)
static void *devm_kzalloc(struct device *d,size_t n, int flag) {return d->oom?NULL:(d->p=calloc(1,n));}
/* Layout through v0.6, identical to include/linux/soc/qcom/socinfo.h */
struct socinfo {u32 fmt,id,ver; char build_id[32]; u32 raw_id,raw_ver,hw_plat,plat_ver,accessory_chip,hw_plat_subtype;};
struct device_node {const char *compatible[4];const char *model;};
static struct device_node root;static unsigned int refs;static bool missing_root;
static struct device_node *of_find_node_by_path(const char *p){assert(!strcmp(p,"/"));if(missing_root)return NULL;refs++;return &root;}
static int of_device_is_compatible(struct device_node *d,const char *s){assert(d==&root&&refs);for(unsigned i=0;i<ARRAY_SIZE(d->compatible)&&d->compatible[i];i++)if(!strcmp(d->compatible[i],s))return 1;return 0;}
static int of_property_read_string(struct device_node *d,const char *p,const char **s){assert(!strcmp(p,"model")&&d==&root&&refs);if(!d->model)return -EINVAL;*s=d->model;return 0;}
static void of_node_put(struct device_node *d){assert(d==&root&&refs==1);refs--;}
#include "socinfo-flame-ssc.h"

static char *read_expected(struct attribute_group const *g,unsigned i,const char *name,char*buf)
{
 struct device_attribute *a=container_of(g->attrs[i],struct device_attribute,attr); assert(!strcmp(a->attr.name,name));
 assert(a->attr.mode==0444 && a->show && !a->store);
 assert(a->show(NULL,a,buf)>0); return buf;
}
int main(int argc,char **argv) {
 /* The first positive case must consume the actual shipped DTB properties
  * from fdtget; never replace it with only a mocked "google,flame". */
 assert(argc>=4&&argc<=5);
 root.model=argv[1];
 for (int i=2;i<argc;i++) root.compatible[i-2]=argv[i];
 assert(flame_ssc_machine_matches()&&!refs);
 const struct device_node observed=root;
 root.model="Google Pixel 4 XL";assert(!flame_ssc_machine_matches()&&!refs);root=observed;
 root.model="Google Pixel 40";assert(!flame_ssc_machine_matches()&&!refs);root=observed;
 root.model=NULL;assert(!flame_ssc_machine_matches()&&!refs);root=observed;
 root.compatible[0]="irrelevant,other";assert(!flame_ssc_machine_matches()&&!refs);root=observed;
 missing_root=1;assert(!flame_ssc_machine_matches()&&!refs);missing_root=0;
 root=observed;assert(flame_ssc_machine_matches()&&!refs);
 puts("PASS gate uses actual F18+Coral DTB: Flame only, no unrelated board or missing match, node refs balanced");

 static const unsigned ids[]={0,1,2,3,4,~0u},versions[]={0,0x5001e,0x61e01,~0u};
 static const char *labels[]={"Unknown\n","charm\n","strange\n","strange_2a\n","Invalid\n","Invalid\n"};
 struct attribute hw={.name="hw_platform"};struct attribute *existing[]={&hw,NULL};
 struct attribute_group old={.attrs=existing};unsigned long n=0;char val[4096],expected[30];
 for (unsigned oldpresent=0;oldpresent<=1;oldpresent++)
 for (unsigned minor=0;minor<=8;minor++)
 for (unsigned len=0;len<=sizeof(struct socinfo);len++)
 for (unsigned j=0;j<ARRAY_SIZE(ids);j++)
 for (unsigned k=0;k<ARRAY_SIZE(versions);k++) {
 struct socinfo s={.fmt=minor,.hw_plat=5,.hw_plat_subtype=ids[j],.plat_ver=versions[k]};
 struct device d={0};struct soc_device_attribute a={oldpresent?&old:NULL};
 flame_ssc_register_attrs(&d,&a,&s,len); n++;
 if (len<offsetofend(struct socinfo,hw_plat)||minor<3) {assert(a.custom_attr_group==(oldpresent?&old:NULL) && !d.p);continue;}
 const struct attribute_group *g=a.custom_attr_group;assert(g && d.p);s.plat_ver^=1;s.hw_plat_subtype^=1;
 if (oldpresent) assert(g->attrs[0]==&hw); else assert(!strcmp(read_expected(g,0,"hw_platform",val),"OEM\n"));
 unsigned i=1;
 if (len>=offsetofend(struct socinfo,plat_ver)&&minor>=4) {
  snprintf(expected,sizeof(expected),"%u\n",versions[k]);assert(!strcmp(read_expected(g,i++,"platform_version",val),expected));
 }
 if (len>=offsetofend(struct socinfo,hw_plat_subtype)&&minor>=6) {
  snprintf(expected,sizeof(expected),"%u\n",ids[j]);assert(!strcmp(read_expected(g,i++,"platform_subtype_id",val),expected));
  assert(!strcmp(read_expected(g,i++,"platform_subtype",val),labels[j]));
 }
 assert(!g->attrs[i]);free(d.p);
 }
 struct socinfo s={.fmt=6,.hw_plat=5,.hw_plat_subtype=2,.plat_ver=0x60001};struct device d={0};struct soc_device_attribute a={&old};
 for(unsigned h=0;h<64;h++){if(h==5)continue;s.hw_plat=h;flame_ssc_register_attrs(&d,&a,&s,sizeof(s));assert(a.custom_attr_group==&old&&!d.p);n++;}
 s.hw_plat=5;
 for(unsigned h=1;h<40;h++) {s.fmt=(h<<16)|6;flame_ssc_register_attrs(&d,&a,&s,sizeof(s));assert(a.custom_attr_group==&old&&!d.p);n++;}s.fmt=6;
 d.oom=1;flame_ssc_register_attrs(&d,&a,&s,sizeof(s));assert(d.warn==1&&!d.p&&a.custom_attr_group==&old);n++;d.oom=0;
 struct attribute other={.name="existing"};struct attribute *others[]={&other,NULL},*twice[]={&hw,&other,NULL};
 struct attribute_group foreign[]={ {.attrs=others}, {.name="x",.attrs=existing}, {.attrs=twice}, {.is_visible=(void *)1,.attrs=existing},{.bin_attrs=(void *)1,.attrs=existing},{.attrs=NULL} };
 for(unsigned j=0;j<ARRAY_SIZE(foreign);j++){a.custom_attr_group=&foreign[j];flame_ssc_register_attrs(&d,&a,&s,sizeof(s));assert(a.custom_attr_group==&foreign[j]&&!d.p);n++;}
 printf("PASS %lu cases: bounds/fmt/OEM/outputs/unknown/f2+c2/OOM/immutable/oldattr/foreign groups\n",n);
}
