
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdbool.h>
#include <stdint.h>
#define FLAME_CVD_VERSION_BYTES 31
struct flame_cvd_version {uint64_t binding_epoch;uint32_t transaction;char version[FLAME_CVD_VERSION_BYTES];};
#define SNDRV_CTL_ELEM_TYPE_BYTES 4
struct bus_type {int x;}; static struct bus_type aprbus, otherbus;
struct device_node {int refs;};
struct device {const struct bus_type *bus;int refs;};
struct apr_device {struct device dev;};
struct snd_ctl_elem_info {int type;int count;};
struct snd_ctl_elem_value {struct {struct {unsigned char data[512];} bytes;} value;};
struct snd_kcontrol {void *private_data;};
#define snd_kcontrol_chip(k) (k->private_data)
#define to_apr_device(d) ((struct apr_device *)(d))
#define dev_info_ratelimited(d,...) ((void)(d))
#define dev_warn_ratelimited(d,...) ((void)(d))
#define kfree(p) free(p)
static struct device router={.refs=1};
static struct device_node node={.refs=1};
static struct apr_device mvm={.dev={.bus=&aprbus,.refs=1}};
static bool exists=true;
static int read_ret, current_ret, sends, checks;
static void put_device(struct device *d){assert(d->refs>0);--d->refs;}
static void of_node_put(struct device_node*n){assert(n->refs>0);--n->refs;}
static int device_match_of_node(struct device*d,const void*n){(void)d;(void)n;return 1;}
static struct device* device_find_child(struct device *r, const void*n,int(*f)(struct device*,const void*)){
 assert(r==&router&&n==&node&&f);
 if(!exists)return NULL;
 ++mvm.dev.refs;return &mvm.dev;
}
int flame_q6mvm_version_read(struct apr_device *a,struct device *r,struct flame_cvd_version *v){
 assert(a==&mvm&&r==&router); ++sends; memset(v,0,sizeof(*v)); if(read_ret)return read_ret;
 v->binding_epoch=1;v->transaction=sends;memcpy(v->version,"SYNTHETIC",10); return 0;
}
int flame_q6mvm_version_current(struct apr_device *a,const struct flame_cvd_version *v){
 assert(a==&mvm&&v->binding_epoch==1&&v->transaction==(unsigned)sends&&!strcmp(v->version,"SYNTHETIC"));++checks;return current_ret;
}
