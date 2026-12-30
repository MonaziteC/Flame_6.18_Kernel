/* Read-only SELinux policydb xperm query for a concrete source/target/class.
 * No policy mutation, compile or load operation.
 */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <sepol/policydb/policydb.h>
#include <sepol/policydb/avtab.h>
#include <sepol/policydb/hashtab.h>
#include <sepol/policydb/ebitmap.h>
static int match(policydb_t *p,uint16_t concrete,uint16_t rule) {
 return concrete==rule || (concrete && rule && ebitmap_get_bit(&p->type_attr_map[concrete-1],rule-1));
}
int main(int argc,char **argv) {
 if(argc!=5)return 2;
 FILE *f=fopen(argv[1],"rb"); if(!f)return 2;
 policydb_t p; policy_file_t fp; policydb_init(&p); policy_file_init(&fp);
 fp.type=PF_USE_STDIO; fp.fp=f;
 if(policydb_read(&p,&fp,0))return 3;
 fclose(f);
 type_datum_t *s=hashtab_search(p.p_types.table,argv[2]),*t=hashtab_search(p.p_types.table,argv[3]);
 class_datum_t *c=hashtab_search(p.p_classes.table,argv[4]);
 if(!s||!t||!c || s->flavor!=TYPE_TYPE || t->flavor!=TYPE_TYPE)return 4;
 unsigned count=0;
 for(unsigned i=0;i<p.te_avtab.nslot;i++){
  for(avtab_ptr_t n=p.te_avtab.htable[i];n;n=n->next){
   avtab_key_t *k=&n->key;
   if(!(k->specified&AVTAB_XPERMS)||k->target_class!=c->s.value||
       !match(&p,s->s.value,k->source_type)||!match(&p,t->s.value,k->target_type))continue;
   avtab_extended_perms_t *x=n->datum.xperms;
   if(!x)return 5;
   printf("xperm: %s %s %s key=0x%x kind=0x%x driver=0x%x\n",
          p.p_type_val_to_name[k->source_type-1],p.p_type_val_to_name[k->target_type-1],
          argv[4],k->specified,x->specified,x->driver);
   for(unsigned j=0;j<256;j++)if(x->perms[j/32]&(1u<<(j%32)))printf(" %02x",j);
   puts("");count++;
  }
 }
 printf("%s %s %s xperm entries=%u; conditional_rules=%s\n",argv[2],argv[3],argv[4],count,p.cond_list?"present":"none");
 policydb_destroy(&p);return 0;
}
