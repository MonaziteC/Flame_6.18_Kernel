static void zeroes(const struct snd_ctl_elem_value *v){
 for(int i=0;i<FLAME_CVD_VERSION_BYTES;i++)assert(!v->value.bytes.data[i]);
 assert(v->value.bytes.data[FLAME_CVD_VERSION_BYTES]==0xee);
}
int main(void){
 struct flame_cvd_ctl*c=malloc(sizeof(*c));assert(c);c->router=&router;c->mvm_node=&node;
 struct snd_kcontrol ctl={.private_data=c};struct snd_ctl_elem_info info={0};
 struct snd_ctl_elem_value v;
 assert(flame_cvd_info(&ctl,&info)==0&&info.type==SNDRV_CTL_ELEM_TYPE_BYTES&&info.count==31);
 memset(&v,0xee,sizeof(v));assert(flame_cvd_get(&ctl,&v)==0&&!strcmp((char*)v.value.bytes.data,"SYNTHETIC")&&sends==1&&checks==1&&mvm.dev.refs==1);
 for(int i=10;i<31;i++)assert(!v.value.bytes.data[i]);
 assert(v.value.bytes.data[31]==0xee);
 exists=false;memset(&v,0xee,sizeof(v));assert(flame_cvd_get(&ctl,&v)==-ENODEV);zeroes(&v);assert(sends==1);
 exists=true;mvm.dev.bus=&otherbus;memset(&v,0xee,sizeof(v));assert(flame_cvd_get(&ctl,&v)==-ENODEV);zeroes(&v);assert(sends==1&&mvm.dev.refs==1);
 mvm.dev.bus=&aprbus;read_ret=-ETIMEDOUT;memset(&v,0xee,sizeof(v));assert(flame_cvd_get(&ctl,&v)==-ETIMEDOUT);zeroes(&v);assert(sends==2&&checks==1&&mvm.dev.refs==1);
 read_ret=0;current_ret=-ESTALE;memset(&v,0xee,sizeof(v));assert(flame_cvd_get(&ctl,&v)==-ESTALE);zeroes(&v);assert(sends==3&&checks==2&&mvm.dev.refs==1);
 current_ret=0;memset(&v,0xee,sizeof(v));assert(flame_cvd_get(&ctl,&v)==0&&sends==4&&checks==3);
 flame_cvd_free(&ctl);assert(!router.refs&&!node.refs&&mvm.dev.refs==1);
 puts("PASS 7 card getter/info/free cases: actual control functions; exact 31 bytes, no write/default on missing child/wrong bus/failed GET/stale epoch, refs released.");
 return 0;
}
