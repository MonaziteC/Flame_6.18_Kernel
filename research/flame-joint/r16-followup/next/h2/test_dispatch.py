"""Compile actual guard fragments against the target HFI layouts. No hardware claim."""
from pathlib import Path
import re,sys,subprocess,tempfile
v=Path(sys.argv[1])
src=(v/'hfi_msgs.c').read_text()
header='\n'.join((v/f).read_text() for f in ['hfi_helper.h','hfi_msgs.h','hfi.h'])
def block(s,marker):
    a=s.index(marker)
    i=s.index('{',a);depth=1
    while depth:
        i+=1
        depth+=(s[i]=='{')-(s[i]=='}')
    return s[a:i+1]
def between(a,b):
    x=src.index(a);return src[x:src.index(b,x)]
first=between('u32 minimum = handler->pkt_sz;', 'if (hdr->pkt_type == HFI_MSG_SYS_INIT)')
second=block(src,'if (IS_IRIS1(core) && hdr->pkt_type == HFI_MSG_SESSION_FILL_BUFFER)')
c="""
#include <stdint.h>
#include <assert.h>
#include <stdio.h>
typedef uint32_t u32;
#define IS_IRIS1(core) 1
#define IS_ALIGNED(x,n) ((x)%(n)==0)
#define dev_err_ratelimited(...) ((void)0)
"""
for name in ['HFI_MSG_SESSION_FILL_BUFFER','VIDC_SESSION_TYPE_ENC','VIDC_SESSION_TYPE_DEC']:
    c+=re.search('^#define '+name+r'\s+\w+',header,re.M)[0]+'\n'
for name in ['hfi_pkt_hdr','hfi_session_hdr_pkt','hfi_msg_session_fbd_compressed_pkt','hfi_msg_session_fbd_uncompressed_plane0_pkt']:
    c+=block(header,'struct '+name+' {')+';\n'
c+="""
struct limits {u32 pkt_sz,pkt_sz2;};
struct session {u32 session_type;};
static int allow(struct hfi_pkt_hdr *hdr,struct session *inst, struct limits *handler) {
 {"""+first+""" return 0; }}
 if (hdr->size && hdr->size < handler->pkt_sz && hdr->size < handler->pkt_sz2) return 0;
 if (!inst) return 0;
 """+second+"""
 return 1;
}
int main(void){
 struct limits h={sizeof(struct hfi_msg_session_fbd_uncompressed_plane0_pkt),
                  sizeof(struct hfi_msg_session_fbd_compressed_pkt)};
 struct session e={VIDC_SESSION_TYPE_ENC},d={VIDC_SESSION_TYPE_DEC},bad={42};
 assert(h.pkt_sz2==72 && h.pkt_sz==100);
 for (unsigned i=0;i<=256;i++){
  struct hfi_pkt_hdr p={i,HFI_MSG_SESSION_FILL_BUFFER};
  assert(allow(&p,&e,&h)==(i>=72 && i%4==0));
  assert(allow(&p,&d,&h)==(i>=100 && i%4==0));
  assert(!allow(&p,&bad,&h) && !allow(&p,NULL,&h));
  p.pkt_type=1;
  assert(allow(&p,&e,&h)==(i>=100));
 }
 unsigned size,count=0;
 while(scanf("%u",&size)==1){
  struct hfi_pkt_hdr p={size,HFI_MSG_SESSION_FILL_BUFFER};
  assert(size==76 && allow(&p,&e,&h) && !allow(&p,&d,&h));
  count++;
 }
 assert(count==8);
 printf("257 lengths, 5 contexts, %u observed sizes passed; no payload replay\\n",count);
}
"""
sizes=['76']*8
if len(sys.argv)>2:
    sizes=re.findall(r'short HFI packet 0x221008 size=(\d+) expected>=100',Path(sys.argv[2]).read_text())
    assert sizes==['76']*8
with tempfile.TemporaryDirectory() as td:
    exe=Path(td)/'test'
    subprocess.run(['cc','-std=c11','-Wall','-Werror','-x','c','-','-o',exe],input=c,text=True,check=True)
    subprocess.run([exe],input=' '.join(sizes),text=True,check=True)
