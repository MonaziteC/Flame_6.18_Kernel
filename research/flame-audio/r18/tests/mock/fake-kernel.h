#ifndef MOCK_KERNEL_H
#define MOCK_KERNEL_H
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include <string.h>
#include <assert.h>
#include <limits.h>
#include <errno.h>
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef uint64_t u64;
#define U32_MAX UINT32_MAX
#define U64_MAX UINT64_MAX
struct completion { bool done; };
struct mutex { bool held; };
typedef struct { bool held; } spinlock_t;
#define DEFINE_MUTEX(n) struct mutex n
#define DEFINE_SPINLOCK(n) spinlock_t n
#define DECLARE_COMPLETION(n) struct completion n
#define spin_lock_irqsave(p, f) do{(f)=0; assert(!(p)->held); (p)->held=true;}while(0)
#define spin_unlock_irqrestore(p, f) do{(void)(f); assert((p)->held); (p)->held=false;}while(0)
static inline void mutex_lock(struct mutex *p){assert(!p->held);p->held=true;}
static inline void mutex_unlock(struct mutex *p){assert(p->held);p->held=false;}
static inline void complete(struct completion *p){p->done=true;}
static inline void reinit_completion(struct completion *p){p->done=false;}
static inline unsigned long msecs_to_jiffies(unsigned long ms){return ms;}
unsigned long wait_for_completion_timeout(struct completion *p,unsigned long ticks);
struct device_node { const char *compatible,*channel,*pd[2]; u32 domain; };
struct device_driver { const char *name;const struct of_device_id *of_match_table; };
struct device { struct device *parent; struct device_node *of_node; struct device_driver *driver; void *data; bool held; };
struct of_device_id { const char *compatible; };
static inline void *dev_get_drvdata(struct device *d){return d->data;}
static inline void dev_set_drvdata(struct device *d,void *data){d->data=data;}
static inline bool device_trylock(struct device *d){if(d->held)return false;if(d->parent)assert(d->parent->held);d->held=true;return true;}
static inline void device_lock(struct device *d){assert(!d->held);if(d->parent)assert(d->parent->held);d->held=true;}
static inline void device_unlock(struct device *d){assert(d->held);d->held=false;}
static inline bool of_device_is_compatible(struct device_node*n,const char*s){return n&&n->compatible&&!strcmp(n->compatible,s);}
static inline int of_property_read_u32(struct device_node*n,const char*s,u32*out){if(!n||strcmp(s,"qcom,domain"))return -EINVAL;*out=n->domain;return 0;}
static inline int of_property_read_string(struct device_node*n,const char*s,const char**out){if(!n||!n->channel||strcmp(s,"qcom,glink-channels"))return -EINVAL;*out=n->channel;return 0;}
static inline int of_property_read_string_index(struct device_node*n,const char*s,int i,const char**out){if(!n||strcmp(s,"qcom,protection-domain")||i<0||i>1||!n->pd[i])return -EINVAL;*out=n->pd[i];return 0;}
static inline int of_property_count_strings(struct device_node*n,const char*s){if(!n||strcmp(s,"qcom,protection-domain"))return -EINVAL;return (n->pd[0]?1:0)+(n->pd[1]?1:0);}
static inline u32 get_unaligned_le32(const void *p){const u8*b=p;return (u32)b[0]|(u32)b[1]<<8|(u32)b[2]<<16|(u32)b[3]<<24;}
#define APR_DOMAIN_ADSP 4
#define APR_DOMAIN_APPS 5
#define APR_SVC_ADSP_MVM 9
#define APR_BASIC_RSP_RESULT 0x000110e8U
struct aprv2_ibasic_rsp_result_t {u32 opcode;u32 status;};
#define pr_warn_ratelimited(...) do { if (0) printf(__VA_ARGS__); } while (0)
#define pr_info_ratelimited(...) do { if (0) printf(__VA_ARGS__); } while (0)
struct kernel_param {int dummy;};
struct kernel_param_ops {int (*get)(char*,const struct kernel_param*);int (*set)(const char*,const struct kernel_param*);};
#define module_param_cb(name,ops,arg,perm) static const struct kernel_param_ops *mock_##name __attribute__((unused))=(ops)

#define APR_PKT_VER 0
#define APR_MSG_TYPE_EVENT 0
#define APR_MSG_TYPE_CMD_RSP 1
#define APR_MSG_TYPE_SEQ_CMD 2
#define APR_MSG_TYPE_NSEQ_CMD 3
#define APR_HDR_LEN(x) ((x)/4)
#define APR_HDR_FIELD(mt,hdr,v) (((mt)<<8)|((hdr)<<4)|(v))
#define APR_HDR_FIELD_MT(h) (((h)&0x300)>>8)
#define APR_SEQ_CMD_HDR_FIELD 0x250
struct apr_hdr {u16 hdr_field,pkt_size;u8 src_svc,src_domain;u16 src_port;u8 dest_svc,dest_domain;u16 dest_port;u32 token,opcode;} __attribute__((packed));
#define APR_HDR_SIZE sizeof(struct apr_hdr)
struct apr_pkt {struct apr_hdr hdr;u8 payload[];};
struct apr_resp_pkt {struct apr_hdr hdr;void *payload;int payload_size;};
struct apr_device {struct device dev;u16 svc_id,domain_id;const char*service_path;struct {int id;void*pr;} svc;};
struct apr_device_id {u16 domain_id,svc_id;};
struct apr_driver {int(*probe)(struct apr_device*);void(*remove)(struct apr_device*);void(*service_lost)(struct apr_device*);int(*callback)(struct apr_device*,struct apr_resp_pkt*);const struct apr_device_id *id_table;struct device_driver driver;};
int apr_send_pkt(struct apr_device *,struct apr_pkt *);
#endif
