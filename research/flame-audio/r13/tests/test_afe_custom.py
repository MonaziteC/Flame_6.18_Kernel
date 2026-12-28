#!/usr/bin/env python3
"""Actual AFE24 decoder/lease functions with host-only fault injection.
No vendor data, real fd, device, or DSP traffic. Digest-success is an
explicit mock SHA return, used only to prove that even verification stops.
"""
from pathlib import Path
import sys,tempfile,subprocess
assert len(sys.argv)==2, "usage: test_afe_custom.py <candidate source root>"
d=Path(sys.argv[1])/'sound/soc/qcom/qdsp6'
def noincludes(s):
    return '\n'.join(x for x in s.splitlines() if not x.startswith('#include '))
headers=['flame-cal-metadata.h','flame-audio-cal-uapi.h','flame-audio-cal-ledger.h','flame-afe-custom-lease.h']
pre=r'''
#include <stdint.h>
#include <stdbool.h>
#include <stdlib.h>
#include <assert.h>
#include <stdio.h>
#include <errno.h>
#include <string.h>
#include <sys/ioctl.h>
typedef int32_t s32; typedef uint64_t u64; typedef uint8_t u8;
#define SHA256_DIGEST_SIZE 32
#define GFP_KERNEL 0
#define DMA_FROM_DEVICE 1
#define static_assert _Static_assert
struct mutex{int held;};
#define lockdep_assert_held(l) assert((l)->held)
struct apr_device {int id;};
struct dma_buf {size_t extent;int refs,ordinary,begins,ends,vmaps,vunmaps,begin_error,map_error,end_error,iomem,nullmap;u8 data[4096];};
struct iosys_map {void *vaddr;bool is_iomem;};
static bool flame_audio_system_uncached_buffer(struct dma_buf*b,size_t*extent){if(!b||!b->ordinary)return false;*extent=b->extent;return true;}
static void get_dma_buf(struct dma_buf*b){b->refs++;}
static void dma_buf_put(struct dma_buf*b){assert(b->refs>0);b->refs--;}
static int dma_buf_begin_cpu_access(struct dma_buf*b,int dir){assert(dir==DMA_FROM_DEVICE);b->begins++;return b->begin_error;}
static int dma_buf_end_cpu_access(struct dma_buf*b,int dir){assert(dir==DMA_FROM_DEVICE);b->ends++;return b->end_error;}
static int dma_buf_vmap_unlocked(struct dma_buf*b,struct iosys_map*m){if(b->map_error)return b->map_error;b->vmaps++;m->vaddr=b->nullmap?NULL:b->data;m->is_iomem=b->iomem;return 0;}
static void dma_buf_vunmap_unlocked(struct dma_buf*b,struct iosys_map*m){(void)m;b->vunmaps++;}
static bool iosys_map_is_null(struct iosys_map*m){return !m->vaddr;}
static void iosys_map_memcpy_from(void*dst,struct iosys_map*m,size_t offset,size_t len){assert(m->vaddr&&!m->is_iomem&&offset==0&&len==1964);memcpy(dst,m->vaddr,len);}
#define kmalloc(n,g) malloc(n)
#define kfree_sensitive(p) free(p)
static bool mock_good_digest;
static void sha256(const u8*p,size_t n,u8*result){
 static const u8 expected[32]={0x7a,0xb4,0xb5,0x91,0x9f,0x11,0x6b,0x0e,0xe4,0x30,0x12,0x9f,0x52,0x82,0xc4,0xb8,0xdc,0x64,0x05,0xcc,0x28,0xbc,0xbd,0x99,0x2e,0x96,0x08,0x43,0x7b,0xf5,0xc5,0xff};
 assert(p&&n==1964);memset(result,0,32);if(mock_good_digest)memcpy(result,expected,32);
}
'''
# Avoid fake include dependency from host; extract exact production headers.
h='\n'.join(noincludes((d/n).read_text()) for n in headers)
# Ledger header uses struct forward declarations only; include definitions above.
meta=noincludes((d/'flame-cal-metadata.c').read_text())
uapi=noincludes((d/'flame-audio-cal-uapi.c').read_text())
lease=noincludes((d/'flame-afe-custom-lease.c').read_text())
assert 'dma_buf_attach(' not in lease and 'dma_buf_map_attachment(' not in lease and 'apr_send' not in lease
q=(d/'q6afe.c').read_text()
for name in ('q6afe_flame_apply_topology_common_with_hw_delay','q6afe_flame_static_prepare'):
 s=q[q.index('int '+name+'('):]
 assert s.index('flame_afe_topology_provider_ack(')<s.index('afe_apr_send_pkt_handle_locked(')
post=r'''
static void uapi_tests(void) {
 struct flame_audio_cal_request r;
 int32_t v[8]={32,0,24,16,0,0,1964,17};
 assert(flame_audio_cal_decode_request(FLAME_CAL_SET,v,32,&r)==0);
 assert(r.type==24&&r.afe.type==24&&r.afe.kind==FLAME_CAL_MAPPED_DATA&&r.afe.payload_bytes==1964);
 assert(flame_audio_cal_decode_request(FLAME_CAL_SET,v,31,&r)<0);
 for (int i=0;i<8;i++){
  int32_t old=v[i];v[i]=(i==7)?-1:old+1;
  assert(flame_audio_cal_decode_request(FLAME_CAL_SET,v,32,&r)<0);
  v[i]=old;
 }
 v[6]=0;
 assert(flame_audio_cal_decode_request(FLAME_CAL_ALLOC,v,32,&r)==0);
 assert(flame_audio_cal_decode_request(FLAME_CAL_DEALLOC,v,32,&r)==0&&r.fd==-1);
 puts("PASS 12 actual type24 UAPI cases");
}
static void lease_tests(void){
 struct mutex lk={1};struct apr_device afe={4},other={4};
 struct dma_buf b={.extent=4096,.ordinary=1},wrong={.extent=4096,.ordinary=1};
 struct flame_afe_custom_lease l={0};int owner=1,another=2;
 struct flame_audio_cal_registration reg={.object=&b,.session_epoch=1,.type=24,.number=0,.body_version=0,.extent=4096};
 struct flame_audio_cal_request r={.op=FLAME_CAL_SET,.type=24,.buffer_number=0,.extent=1964,.fd=-1,
  .afe={.type=24,.kind=FLAME_CAL_MAPPED_DATA,.buffer_number=0,.payload_bytes=1964,.dma_buf_fd=-1}};
 assert(flame_afe_custom_open(&l,&lk,&owner,1,10,&afe)==0);
 assert(flame_afe_custom_open(&l,&lk,&owner,1,10,&afe)==-EBUSY);
 assert(flame_afe_custom_adopt(&l,&another,1,&reg)==-ESTALE&&!b.refs);
 reg.type=39;assert(flame_afe_custom_adopt(&l,&owner,1,&reg)==-EACCES&&!b.refs);reg.type=24;
 b.ordinary=0;assert(flame_afe_custom_adopt(&l,&owner,1,&reg)==-EACCES);b.ordinary=1;
 assert(flame_afe_custom_adopt(&l,&owner,1,&reg)==0&&b.refs==1);
 assert(flame_afe_custom_adopt(&l,&owner,1,&reg)==-EBUSY&&b.refs==1);
 assert(flame_afe_custom_set(&l,&owner,1,11,&afe,&r,&b)==-ESTALE);
 assert(flame_afe_custom_set(&l,&owner,1,10,&other,&r,&b)==-ESTALE);
 assert(flame_afe_custom_set(&l,&owner,1,10,&afe,&r,&wrong)==-EACCES);
 r.extent=1304;assert(flame_afe_custom_set(&l,&owner,1,10,&afe,&r,&b)==-EACCES);r.extent=1964;
 assert(!b.begins&&!l.verified);
 assert(flame_afe_custom_fallback_selected(&afe)==-EOPNOTSUPP);
 assert(flame_afe_topology_require_ack(&l,&owner,1,10,&afe)==-EOPNOTSUPP);
 assert(flame_afe_custom_set(&l,&owner,1,10,&afe,&r,&b)==-EKEYREJECTED&&!l.verified);
 mock_good_digest=true;
 b.begin_error=-EIO;assert(flame_afe_custom_set(&l,&owner,1,10,&afe,&r,&b)==-EIO);b.begin_error=0;
 b.map_error=-ENOMEM;assert(flame_afe_custom_set(&l,&owner,1,10,&afe,&r,&b)==-ENOMEM);b.map_error=0;
 b.iomem=1;assert(flame_afe_custom_set(&l,&owner,1,10,&afe,&r,&b)==-EOPNOTSUPP&&!l.verified);b.iomem=0;
 b.nullmap=1;assert(flame_afe_custom_set(&l,&owner,1,10,&afe,&r,&b)==-EIO&&!l.verified);b.nullmap=0;
 b.end_error=-EIO;assert(flame_afe_custom_set(&l,&owner,1,10,&afe,&r,&b)==-EIO&&!l.verified);b.end_error=0;
 assert(flame_afe_custom_set(&l,&owner,1,10,&afe,&r,&b)==-EOPNOTSUPP&&l.verified);
 assert(flame_afe_topology_require_ack(&l,&owner,1,10,&afe)==-EOPNOTSUPP);
 assert(flame_afe_custom_revalidate(&l,&owner,1,&reg)==0&&!l.verified);
 assert(b.vmaps==b.vunmaps&&b.begins==b.ends+1);
 flame_afe_custom_invalidate(&l,&owner,1);
 assert(flame_afe_custom_set(&l,&owner,1,10,&afe,&r,&b)==-ESTALE);
 r.op=FLAME_CAL_DEALLOC;assert(flame_afe_custom_dealloc(&l,&owner,1,&r)==0&&!b.refs);
 assert(flame_afe_custom_close(&l,&owner,1)==0);
 assert(flame_afe_custom_open(&l,&lk,&owner,1,11,&afe)==-EBUSY);
 assert(flame_afe_custom_open(&l,&lk,&owner,2,11,&afe)==0);
 assert(flame_afe_custom_close(&l,&owner,2)==0);
 puts("PASS 29 actual AFE24 provenance/lifetime/gate cases (injected hash match never ACK)");
}
int main(void){uapi_tests();lease_tests();}
'''
with tempfile.TemporaryDirectory(prefix='r13-afe24-') as t:
 p=Path(t)/'test.c';p.write_text(pre+h+meta+uapi+lease+post)
 subprocess.run(['cc','-std=gnu11','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all',str(p),'-o',str(Path(t)/'test')],check=True)
 subprocess.run([str(Path(t)/'test')],check=True)
