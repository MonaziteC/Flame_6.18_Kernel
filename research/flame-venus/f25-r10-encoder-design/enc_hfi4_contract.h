/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef FLAME_ENC_HFI4_CONTRACT_H
#define FLAME_ENC_HFI4_CONTRACT_H
/* Research-only host model. No HFI transaction, device registration or DMA. */
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#define EH4_REQ_BYTES 32u
#define EH4_TYPE_MAX 12u
#define EH4_IN 1u
#define EH4_OUT 2u
#define EH4_OUT2 3u
#define EH4_PERSIST 4u
#define EH4_RECON 9u
#define EH4_FBD_BYTES 76u
#define EH4_FBD_MSG 0x221008u
#define EH4_EOS 0x1u
#define EH4_CORRUPT 0x8u
#define EH4_ENDOFFRAME 0x10u
#define EH4_SYNCFRAME 0x20u
#define EH4_EXTRADATA 0x40u
#define EH4_CODECCONFIG 0x80u
#define EH4_TS_INVALID 0x100u
#define EH4_DROP_FRAME 0x20000000u
/* Explicit trial safety bounds, NOT published hardware capability limits. */
#define EH4_MAX_COUNT 64u
#define EH4_MAX_BUFFER_BYTES (128u * 1024u * 1024u)
#define EH4_MAX_PAYLOAD_TOTAL (128ull * 1024ull * 1024ull)
#define EH4_MAX_EXTERNAL_TOTAL (128ull * 1024ull * 1024ull)
struct eh4_req {
 uint32_t type, size, region, min, min_host, actual, contiguous, alignment;
};
struct eh4_snapshot {
 struct eh4_req req[EH4_TYPE_MAX+1];
 uint32_t present;
};
static inline uint32_t eh4_le32(const uint8_t*p)
{
 return (uint32_t)p[0] | ((uint32_t)p[1]<<8) | ((uint32_t)p[2]<<16) | ((uint32_t)p[3]<<24);
}
/* Called only on payload of a matching, successful, final GET_PROPERTY response.
 * Failure MUST not be converted into a zero/missing optional requirement. A complete
 * frame and session response validation is a separate live transport obligation.
 */
static inline int eh4_parse_snapshot(struct eh4_snapshot*out, const uint8_t*p,
                                     size_t n, int matching_query_succeeded)
{
 struct eh4_snapshot s={0}; size_t i;
 if (!out) return 0;
 memset(out,0,sizeof(*out));
 if (!matching_query_succeeded || !p || !n || n%EH4_REQ_BYTES || n/EH4_REQ_BYTES>EH4_TYPE_MAX) return 0;
 for(i=0;i<n;i+=EH4_REQ_BYTES){
  struct eh4_req r={eh4_le32(p+i),eh4_le32(p+i+4),eh4_le32(p+i+8),eh4_le32(p+i+12),eh4_le32(p+i+16),eh4_le32(p+i+20),eh4_le32(p+i+24),eh4_le32(p+i+28)};
  if (!r.type || r.type>EH4_TYPE_MAX || (s.present & (1u<<r.type))) return 0;
  s.present|=1u<<r.type; s.req[r.type]=r;
 }
 *out=s; return 1;
}
static inline int eh4_has(const struct eh4_snapshot*s, uint32_t type)
{
 return s && type && type<=EH4_TYPE_MAX && (s->present&(1u<<type));
}
static inline int eh4_power2(uint32_t n){return n && !(n&(n-1u));}
static inline int eh4_counts_valid(const struct eh4_req*r)
{
 return r->actual>=r->min && r->actual>=r->min_host && r->actual<=EH4_MAX_COUNT;
}
/* First trial: only exact ordinary one-plane NV12->AVC; no OUTPUT2 or
 * extradata allocation support until that contract is implemented/tested.
 * Missing optional record is not query failure; RECON is bookkeeping only.
 * Nonzero PERSIST is deliberately required for first CP ownership experiment.
 */
static inline int eh4_trial_accept(const struct eh4_snapshot*s, uint32_t in_count,
                                  uint32_t in_capacity, uint32_t out_count,
                                  uint32_t out_capacity, uint64_t *internal_bytes)
{
 uint32_t i; uint64_t total=0;
 if (!internal_bytes) return 0;
 *internal_bytes=0;
 if (!eh4_has(s,EH4_IN)||!eh4_has(s,EH4_OUT)||!eh4_has(s,EH4_PERSIST)) return 0;
 if(in_count>EH4_MAX_COUNT || out_count>EH4_MAX_COUNT ||
    in_capacity>EH4_MAX_BUFFER_BYTES || out_capacity>EH4_MAX_BUFFER_BYTES ||
    (uint64_t)in_count*in_capacity+(uint64_t)out_count*out_capacity>EH4_MAX_EXTERNAL_TOTAL) return 0;
 for(i=1;i<=EH4_TYPE_MAX;i++){
  const struct eh4_req*r; uint64_t rounded, align;
  if (!eh4_has(s,i)) continue;
  r=&s->req[i];
  if(r->type!=i || !eh4_counts_valid(r)) return 0;
  if(i==EH4_RECON) continue; /* no DMA; count bookkeeping as in stock */
  if(i==EH4_OUT2 || i>=10u){if(r->size||r->actual) return 0; continue;}
  if(!r->size || !r->actual){if(r->size||r->actual||i==EH4_IN||i==EH4_OUT||i==EH4_PERSIST) return 0; continue;}
  if(r->size>EH4_MAX_BUFFER_BYTES || (r->alignment&&!eh4_power2(r->alignment))) return 0;
  align=r->alignment>4096u?r->alignment:4096u;
  rounded=((uint64_t)r->size+align-1u)&~(align-1u);
  if(rounded>EH4_MAX_BUFFER_BYTES) return 0;
  if(i==EH4_IN){if(in_count!=r->actual || in_capacity<r->size || in_capacity>EH4_MAX_BUFFER_BYTES) return 0; continue;}
  if(i==EH4_OUT){if(out_count!=r->actual || out_capacity<r->size || out_capacity>EH4_MAX_BUFFER_BYTES) return 0; continue;}
  if(rounded*r->actual>EH4_MAX_PAYLOAD_TOTAL-total) return 0;
  total+=rounded*r->actual;
 }
 *internal_bytes=total; return 1;
}
struct eh4_expected_fbd {
 uint32_t session, address, output_tag, capacity, extra_address;
 int encoder_session, queued;
};
struct eh4_fbd {
 uint32_t offset, length, flags, input_tag, output_tag, picture_type;
 uint64_t timestamp;
};
/* Strict first-trial encoder compressed FBD. Caller must pin the real CAPTURE
 * allocation and lookup the exact queued session/epoch; consume it once only.
 * A malformed reply is an error/quarantine, never a fabricated empty frame.
 * Codec-config and EOS are not counted as encoded picture evidence.
 */
static inline int eh4_parse_fbd(struct eh4_fbd*out,const uint8_t*p,size_t n,
                               const struct eh4_expected_fbd*e)
{
 struct eh4_fbd r={0}; uint32_t alloc,extra;
 if(!out) return 0;
 memset(out,0,sizeof(*out));
 if(!e || !e->encoder_session || !e->queued || !e->session || !e->address || !e->capacity ||
    !p || n!=EH4_FBD_BYTES || eh4_le32(p)!=n || eh4_le32(p+4)!=EH4_FBD_MSG ||
    eh4_le32(p+8)!=e->session || eh4_le32(p+20)!=0 || eh4_le32(p+64)!=e->address ||
    eh4_le32(p+56)!=e->output_tag) return 0;
 r.flags=eh4_le32(p+24); r.offset=eh4_le32(p+40); alloc=eh4_le32(p+44); r.length=eh4_le32(p+48);
 extra=eh4_le32(p+68);
 if((r.flags&(EH4_CORRUPT|EH4_DROP_FRAME)) || !alloc || alloc>e->capacity || r.offset>alloc ||
    r.length>alloc-r.offset || extra!=e->extra_address || (r.flags&EH4_EXTRADATA && !extra) ||
    (!r.length&&(!(r.flags&EH4_EOS)||(r.flags&EH4_CODECCONFIG)))) return 0;
 r.timestamp=((uint64_t)eh4_le32(p+12)<<32)|eh4_le32(p+16);
 r.input_tag=eh4_le32(p+52); r.output_tag=eh4_le32(p+56); r.picture_type=eh4_le32(p+60);
 *out=r; return 1;
}
#endif
