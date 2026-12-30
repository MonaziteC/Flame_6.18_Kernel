#!/usr/bin/env python3
# Test the exact candidate predicates by compiling their bodies against stubbed
# OF/resource and effective platform bind state. Hardware isn't simulated.
import argparse,pathlib,re,subprocess,tempfile
P=pathlib.Path(__file__).resolve().parent
parser=argparse.ArgumentParser();parser.add_argument('--source',type=pathlib.Path,required=True,help='Patched candidate qcom_q6v5_pas.c');args=parser.parse_args();s=args.source.read_text()
def exact(name):
    match=re.search(r'^static (?:bool|umode_t) '+name+r'\([^\n]*\n(?:[^{\n]*\n)*?\{.*?^\}',s,re.M|re.S)
    # Anchor function by exact declaration, and terminate at top-level brace.
    start=s.index('static '+('umode_t ' if name.endswith('visible') else 'bool ')+name+'(')
    end=s.index('\n}',start)+2
    return s[start:end]
h=r'''
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
typedef unsigned umode_t;
struct device_node {int x;};
struct resource {uint64_t start,end;};
struct rproc {bool auto_boot;};
struct qcom_pas {struct rproc *rproc; int pas_id;};
struct device {struct device_node *of_node;void *driver_data;};
struct attribute {umode_t mode;};
struct kobject {struct device *dev;};
static struct device_node root,node,*of_root=&root;
static bool flame_slpi_manual_boot,root_ok,soc_ok,node_ok,address_ok,model_ok;
static const char *model_value;
static struct resource resource_value;
static void *dev_get_drvdata(struct device *d){return d->driver_data;}
static struct device *kobj_to_dev(struct kobject *k){return k->dev;}
static bool of_machine_is_compatible(const char *s){return !strcmp(s,"google,floral-sm8150")?root_ok:!strcmp(s,"qcom,sm8150")?soc_ok:false;}
static int of_property_read_string(struct device_node *n,const char *k,const char **out){assert(n==&root&&!strcmp(k,"model"));if(!model_ok)return -1; *out=model_value; return 0;}
static bool of_device_is_compatible(struct device_node *n,const char *s){return n==&node&&node_ok&&!strcmp(s,"qcom,sm8150-slpi-pas");}
static int of_address_to_resource(struct device_node *n,int v,struct resource *out){assert(n==&node&&v==0); if(!address_ok)return -1;*out=resource_value;return 0;}
static uint64_t resource_size(const struct resource *r){return r->end-r->start+1;}
'''
body=r'''
struct rproc proc;struct qcom_pas pas={&proc,12};struct device dev={&node,&pas};struct attribute attr={0444};struct kobject ko={&dev};
static void good(void){
 flame_slpi_manual_boot=root_ok=soc_ok=node_ok=address_ok=model_ok=true;
 model_value="Google Pixel 4";resource_value=(struct resource){0x05c00000,0x05c03fff};
 proc.auto_boot=false;pas.rproc=&proc;pas.pas_id=12;dev.of_node=&node;dev.driver_data=&pas;
}
static int ntest;
static void check(bool gate,bool active,const char *name){
 assert(qcom_pas_flame_slpi_manual(&dev)==gate);
 assert(qcom_pas_flame_slpi_manual_active(&dev)==active);
 assert(qcom_pas_attr_is_visible(&ko,&attr,0)==(active?0444:0));
 printf("PASS %02d %s\n",++ntest,name);
}
int main(void){
 good();check(true,true,"exact explicit Flame+SLPI+effective manual");
 good();flame_slpi_manual_boot=false;check(false,false,"normal boot unchanged");
 good();root_ok=false;check(false,false,"other SM8150 root");
 good();soc_ok=false;check(false,false,"other SoC");
 good();model_ok=false;check(false,false,"missing model");
 good();model_value="Google Pixel 4 XL";check(false,false,"Coral XL excluded");
 good();model_value="Google Pixel 4 ";check(false,false,"nonexact model excluded");
 good();node_ok=false;check(false,false,"ADSP/CDSP/modem/non-SLPI node");
 good();dev.of_node=NULL;check(false,false,"no matching OF node");
 good();address_ok=false;check(false,false,"failed address translation");
 good();resource_value.start++;check(false,false,"wrong translated physical address");
 good();resource_value.end++;check(false,false,"wrong translated MMIO size");
 good();proc.auto_boot=true;check(true,false,"boot argument alone not effective state");
 good();pas.pas_id=1;check(true,false,"wrong descriptor PAS ID");
 good();pas.rproc=NULL;check(true,false,"no bound rproc");
 good();dev.driver_data=NULL;check(true,false,"no successful probe data");
 printf("SLPI guard negatives and attribute visibility PASS: %d\n",ntest);
 return 0;
}
'''
with tempfile.TemporaryDirectory(dir=P) as d:
    src=pathlib.Path(d)/'gate.c'; exe=pathlib.Path(d)/'gate'
    src.write_text(h+'\n'.join(exact(n) for n in ('qcom_pas_flame_slpi_manual','qcom_pas_flame_slpi_manual_active','qcom_pas_attr_is_visible'))+body)
    subprocess.run(['cc','-std=c11','-O2','-Wall','-Wextra','-Werror','-Wno-unused-parameter',str(src),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
