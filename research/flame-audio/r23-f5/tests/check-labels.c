#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sepol/policydb/policydb.h>
#include <sepol/policydb/hashtab.h>
#include <sepol/policydb/ebitmap.h>
#define CK(x) do{if(!(x)){fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#x);return 1;}}while(0)
static const char *paths[]={
"/module/snd_soc_sm8250/parameters/flame_r9_stage",
"/module/snd_soc_sm8250/parameters/flame_r9_errno",
"/module/flame_audio_owner/parameters/normal_init",
"/devices/platform/sound/sound/card0/id",
"/devices/platform/sound/sound/card0/controlC0/dev",
"/devices/platform/sound/sound/card0/pcmC0D42c/dev",
"/devices/platform/sound/misc/msm_audio_cal/dev",
"/devices/platform/sound/misc/msm_cirrus_playback/dev"};
int main(int argc,char**argv) {
CK(argc==2); FILE*f=fopen(argv[1],"rb");CK(f);fseek(f,0,SEEK_END);long n=ftell(f);rewind(f);char*b=malloc(n);CK(b);CK(fread(b,1,n,f)==(size_t)n);fclose(f);
policydb_t p;CK(!policydb_init(&p));CK(!policydb_from_image(NULL,b,n,&p));free(b);
type_datum_t *init=hashtab_search(p.p_types.table,"init"),*dev=hashtab_search(p.p_types.table,"device"),*pid=hashtab_search(p.p_types.table,"vendor_flame_audio_hal_pidfile");
class_datum_t *fc=hashtab_search(p.p_classes.table,"file");
CK(init&&dev&&pid&&fc);
filename_trans_key_t key={.ttype=dev->s.value,.tclass=fc->s.value,.name="flame-audio-hal-owner.pid"};
filename_trans_datum_t*d=hashtab_search(p.filename_trans,(void*)&key); CK(d);
int found=0;
for(;d;d=d->next) if(ebitmap_get_bit(&d->stypes,init->s.value-1)){CK(d->otype==pid->s.value);++found;}
CK(found==1);puts("PASS actual policy binary: init+device+file+exact filename -> vendor_flame_audio_hal_pidfile");
unsigned mask=0;
for(genfs_t*g=p.genfs;g;g=g->next) if(!strcmp(g->fstype,"sysfs"))for(ocontext_t*o=g->head;o;o=o->next) {
const char *type=p.p_type_val_to_name[o->context[0].type-1];
if(!strcmp(type,"vendor_flame_audio_card_meta")){
unsigned i;for(i=0;i<sizeof(paths)/sizeof(paths[0]);++i)if(!strcmp(o->u.name,paths[i]))break;
CK(i<sizeof(paths)/sizeof(paths[0]));CK(!(mask&(1u<<i)));mask|=1u<<i;printf("PASS exact %s %s\n",o->u.name,type);}
}
CK(mask==255); policydb_destroy(&p);return 0;
}
