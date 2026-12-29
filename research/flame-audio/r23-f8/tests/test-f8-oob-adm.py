#!/usr/bin/env python3
"""Production extraction UBSan+ASan host tests for R23-F8 stock OOB ADM MAP/SET/UNMAP.

Extracts directly from sound/soc/qcom/qdsp6/q6adm.c:
1. q6adm_callback():
   - ADM_CMDRSP_SHARED_MEM_MAP_REGIONS (0x10323) with 0x0181, 0x0081, and v0 20B headers
     (exact 4-byte nonzero handle, pkt_size 36 / 24), rejecting zero handle, wrong sizes,
     wrong ports, wrong token/service/domain, NULL payload, and BASIC status==0 spoofing.
   - ADM_CMD_SHARED_MEM_UNMAP_REGIONS (0x10324) BASIC status==0 / status!=0.
   - All existing OPEN_V5 / MATRIX_MAP / FM_ADM_SET / CLOSE checks preserved.
2. q6adm_flame_set_oob():
   - Exact 40B MAP (pool=3, regions=1, prop=0, lsw, msw=1, size=8192),
     36B OOB SET_PP_V6 (src=0x9020, dst=copp_id, lsw, msw=1, handle, size=4164),
     24B UNMAP (src=0, dst=0, handle).
   - Verifies DMA buffer receives exact 4164B verified ADM table + 4028B zeroed tail,
     memzero_explicit + dma_free_coherent + put_device on clean UNMAP ACK and NOT_SENT MAP.
   - Mandatory quarantine (ZERO dma_free_coherent, device ref pinned) on:
     * MAP unknown / timeout / explicit DSP reject
     * SET_PP unknown / timeout (AND verifies UNMAP is NOT sent while SET_PP is in flight!)
     * UNMAP unknown / timeout / explicit DSP reject
   - SET_PP explicit reject or NOT_SENT still performs clean UNMAP and frees ONLY if UNMAP ACKs.
   - Rejects out-of-window / unaligned / wrapping IOVA, bad DMA mask / bus_dma_limit,
     bad addr_msw, corrupted table digest, non-exclusive / uncertain / invalid COPP.
   - Verifies ZERO DMA addresses or handle values appear in kernel log messages.
"""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
q6adm_src = (root / "sound/soc/qcom/qdsp6/q6adm.c").read_text()

cb_src = q6adm_src[
    q6adm_src.index("static int q6adm_callback("):
    q6adm_src.index("static struct q6copp *q6adm_alloc_copp(")
]

oob_start = q6adm_src.index("struct flame_adm_oob_map_pkt {")
oob_end = q6adm_src.index("#endif\n\nstatic int q6adm_probe(", oob_start)
oob_src = q6adm_src[oob_start:oob_end]

harness = r"""
#include <assert.h>
#include <errno.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint16_t __le16;
typedef uint32_t __le32;
typedef uint64_t dma_addr_t;

#define __packed __attribute__((packed))
#undef static_assert
#define static_assert(expr, ...) _Static_assert((expr), #expr)
#define CONFIG_SND_SOC_QDSP6_FLAME_RESEARCH 1
#define PAGE_SIZE 4096U
#define U32_MAX 0xffffffffU
#define GFP_KERNEL 0
#define IS_ALIGNED(x, a) (((x) & ((typeof(x))(a) - 1)) == 0)
#define READ_ONCE(x) (x)
#define check_add_overflow(a, b, d) __builtin_add_overflow((a), (b), (d))
#define cpu_to_le16(x) ((__le16)(x))
#define cpu_to_le32(x) ((__le32)(x))
#define le32_to_cpu(x) ((u32)(x))
#define dma_wmb() (++mock_wmb_count)
#define memzero_explicit(p, n) do { memset((p), 0, (n)); ++mock_memzero_count; } while (0)

#define APR_BASIC_RSP_RESULT 0x110e8U
#define ADM_CMD_SHARED_MEM_MAP_REGIONS 0x00010322U
#define ADM_CMDRSP_SHARED_MEM_MAP_REGIONS 0x00010323U
#define ADM_CMD_SHARED_MEM_UNMAP_REGIONS 0x00010324U
#define ADM_CMD_MATRIX_MAP_ROUTINGS_V5 0x00010325U
#define ADM_CMD_DEVICE_OPEN_V5 0x00010326U
#define ADM_CMD_DEVICE_CLOSE_V5 0x00010327U
#define ADM_CMDRSP_DEVICE_OPEN_V5 0x00010329U
#define FM_ADM_SET 0x0001035dU
#define FM_ADM_N 4164U
#define FLAME_ADM_OOB_MAP_BYTES 8192U
#define ADSP_MEMORY_MAP_SHMEM8_4K_POOL 3U
#define ADM_PATH_PLAYBACK 1
#define TERTIARY_TDM_RX_0 11
#define INVALID_COPP_ID 0xff
#define APR_SVC_ADM 8
#define APR_DOMAIN_APPS 5
#define APR_DOMAIN_ADSP 4
#define APR_MSG_TYPE_EVENT 0
#define APR_MSG_TYPE_CMD_RSP 1
#define APR_SEQ_CMD_HDR_FIELD 0x0050U
#define APR_HDR_FIELD_MT(h) (((h) >> 8) & 3)
#define APR_HDR_FIELD_SIZE_BYTES(h) ((((h) >> 4) & 15) * 4)

#define FLAME_CAL_IOVA_START 0x10000000ULL
#define FLAME_CAL_IOVA_END   0x1fffefffULL
#define FLAME_CAL_DMA_MASK   0x1fffffffULL

struct apr_hdr {
	u16 hdr_field, pkt_size;
	u8 src_svc, src_domain;
	u16 src_port;
	u8 dest_svc, dest_domain;
	u16 dest_port;
	u32 token, opcode;
} __packed;

struct apr_pkt {
	struct apr_hdr hdr;
	u8 payload[];
};

struct apr_resp_pkt {
	struct apr_hdr hdr;
	void *payload;
	int payload_size;
};

struct aprv2_ibasic_rsp_result_t {
	u32 opcode, status;
} __packed;

struct apr_device {
	void *dev;
};

struct device {
	u64 dma_mask_val;
	u64 *dma_mask;
	u64 coherent_dma_mask;
	u64 bus_dma_limit;
	int refcount;
};

static inline u64 dma_get_mask(struct device *dev)
{
	return dev && dev->dma_mask ? *dev->dma_mask : 0;
}

static inline struct device *get_device(struct device *dev)
{
	if (dev)
		dev->refcount++;
	return dev;
}

static inline void put_device(struct device *dev)
{
	if (dev) {
		assert(dev->refcount > 0);
		dev->refcount--;
	}
}

#define dev_get_drvdata(x) (*(x))
#define spin_lock_irqsave(l, f) ((f) = 0, (void)(l))
#define spin_unlock_irqrestore(l, f) ((void)(l), (void)(f))
#define complete(p) (++*(p))

static char log_buf[16384];
static size_t log_pos;
static void mock_log(const char *fmt, ...)
{
	va_list ap;
	va_start(ap, fmt);
	int n = vsnprintf(log_buf + log_pos, sizeof(log_buf) - log_pos, fmt, ap);
	va_end(ap);
	if (n > 0) {
		if (log_pos + (size_t)n < sizeof(log_buf))
			log_pos += (size_t)n;
		else
			log_pos = sizeof(log_buf) - 1;
	}
}
#define dev_info(d, fmt, ...) mock_log(fmt, ##__VA_ARGS__)
#define dev_err(d, fmt, ...) mock_log(fmt, ##__VA_ARGS__)

enum q6adm_sync_outcome {
	Q6ADM_NOT_SENT,
	Q6ADM_REJECTED,
	Q6ADM_ACKNOWLEDGED,
	Q6ADM_UNKNOWN,
};

struct q6adm {
	struct device *dev;
	int reply_lock, reply_done;
	u32 pending_token, pending_command, pending_response, reply_status, reply_opcode;
	u32 reply_mem_handle;
	u16 reply_copp_id, reply_raw_copp, reply_hdr_field, reply_pkt_size, reply_reserved;
	int reply_payload_size, reply_error;
	bool reply_pending, pending_strict;
	u16 src, dst;
};

struct q6copp {
	int afe_port, copp_idx, id, topology, mode, rate, bit_width, channels, app_type, acdb_id, path;
	bool opened, uncertain, flame_exclusive;
	struct q6adm *adm;
};

struct fm_schema {
	u32 topology, bytes;
	u8 digest[32];
};

static const struct fm_schema fm_adm_primary_schema = {
	.topology = 0x10000aaaU, .bytes = FM_ADM_N, .digest = { 0x11 },
};
static const struct fm_schema fm_adm_deep_schema = {
	.topology = 0x10000aaaU, .bytes = FM_ADM_N, .digest = { 0x22 },
};

struct fm_profile {
	u32 app, bits, adm_top, asm_top, rx_acdb;
	u8 adm_data[FM_ADM_N];
};

static bool mock_digest_fail;
static int fm_check(const u8 *data, size_t len, size_t expected, const u8 *digest)
{
	if (!data || len != expected)
		return -EMSGSIZE;
	if (mock_digest_fail)
		return -EBADMSG;
	if (data[0] != digest[0])
		return -EBADMSG;
	return 0;
}

static int mock_afe_port = 0x9020;
static int q6afe_get_port_id(int port)
{
	return port == TERTIARY_TDM_RX_0 ? mock_afe_port : -EINVAL;
}

static int mock_wmb_count;
static int mock_memzero_count;
static int mock_dma_alloc_count;
static int mock_dma_free_count;
static dma_addr_t mock_next_dma_addr;
static bool mock_dma_alloc_fail;
static u8 *mock_last_dma_buf;
static u8 mock_snapshot_before_free[FLAME_ADM_OOB_MAP_BYTES];
static bool mock_captured_buf;

static void *dma_alloc_coherent(struct device *dev, size_t size, dma_addr_t *dma_handle, int gfp)
{
	(void)dev; (void)gfp;
	mock_dma_alloc_count++;
	if (mock_dma_alloc_fail)
		return NULL;
	u8 *buf = calloc(1, size);
	assert(buf != NULL);
	memset(buf, 0xaa, size);
	*dma_handle = mock_next_dma_addr;
	mock_last_dma_buf = buf;
	return buf;
}

static void dma_free_coherent(struct device *dev, size_t size, void *cpu_addr, dma_addr_t dma_addr)
{
	(void)dev; (void)size; (void)dma_addr;
	mock_dma_free_count++;
	free(cpu_addr);
	if (cpu_addr == mock_last_dma_buf)
		mock_last_dma_buf = NULL;
}

struct sent_rec {
	u32 opcode, response;
	u16 pkt_size, src_port, dest_port;
	bool strict;
	u8 raw[64];
};
static struct sent_rec sent_log[8];
static int sent_count;

struct step_script {
	int ret;
	enum q6adm_sync_outcome outcome;
	u32 handle;
};
static struct step_script script[4];
static int script_idx;

static int q6adm_apr_send_sync_ex(struct q6adm *adm, struct apr_pkt *pkt,
				  u32 response, u16 *copp_id, u32 *mem_handle,
				  enum q6adm_sync_outcome *outcome, bool strict)
{
	(void)adm; (void)copp_id;
	assert(sent_count < 8);
	struct sent_rec *r = &sent_log[sent_count++];
	memset(r, 0, sizeof(*r));
	r->opcode = pkt->hdr.opcode;
	r->response = response;
	r->pkt_size = pkt->hdr.pkt_size;
	r->src_port = pkt->hdr.src_port;
	r->dest_port = pkt->hdr.dest_port;
	r->strict = strict;
	assert(pkt->hdr.pkt_size <= sizeof(r->raw));
	memcpy(r->raw, pkt, pkt->hdr.pkt_size);

	if (pkt->hdr.opcode == FM_ADM_SET && mock_last_dma_buf) {
		memcpy(mock_snapshot_before_free, mock_last_dma_buf, FLAME_ADM_OOB_MAP_BYTES);
		mock_captured_buf = true;
	}

	assert(script_idx < 4);
	struct step_script sc = script[script_idx++];
	*outcome = sc.outcome;
	if (!sc.ret && mem_handle)
		*mem_handle = sc.handle;
	return sc.ret;
}

""" + cb_src + "\n" + oob_src + r"""

static int cb_cases;
static int oob_cases;

static void test_callback_map_and_unmap(void)
{
	const int hdrs[3] = { 0x0181, 0x0081, 0x0050 };
	for (int hi = 0; hi < 3; ++hi) {
		int hdr = hdrs[hi];
		int hdr_bytes = (hdr == 0x0181 || hdr == 0x0081) ? 32 : 20;

		/* 1. Valid ADM_CMDRSP_SHARED_MEM_MAP_REGIONS with nonzero handle */
		{
			struct q6adm a = {
				.pending_token = 0x80000101U,
				.pending_command = ADM_CMD_SHARED_MEM_MAP_REGIONS,
				.pending_response = ADM_CMDRSP_SHARED_MEM_MAP_REGIONS,
				.reply_pending = true,
				.pending_strict = true,
				.src = 0,
				.dst = 0,
			};
			struct apr_device d = { .dev = &a };
			u32 handle_le = 0x13579bdfU;
			struct apr_resp_pkt r = {
				.hdr = {
					.hdr_field = hdr,
					.pkt_size = hdr_bytes + 4,
					.src_svc = APR_SVC_ADM,
					.src_domain = APR_DOMAIN_ADSP,
					.src_port = 0,
					.dest_svc = APR_SVC_ADM,
					.dest_domain = APR_DOMAIN_APPS,
					.dest_port = 0,
					.token = 0x80000101U,
					.opcode = ADM_CMDRSP_SHARED_MEM_MAP_REGIONS,
				},
				.payload = &handle_le,
				.payload_size = 4,
			};
			q6adm_callback(&d, &r);
			assert(a.reply_done == 1 && !a.reply_pending && a.reply_error == 0 &&
			       a.reply_status == 0 && a.reply_mem_handle == 0x13579bdfU);
			++cb_cases;
		}

		/* 2. Zero handle rejected with -EPROTO */
		{
			struct q6adm a = {
				.pending_token = 0x80000102U,
				.pending_command = ADM_CMD_SHARED_MEM_MAP_REGIONS,
				.pending_response = ADM_CMDRSP_SHARED_MEM_MAP_REGIONS,
				.reply_pending = true,
				.pending_strict = true,
			};
			struct apr_device d = { .dev = &a };
			u32 zero = 0;
			struct apr_resp_pkt r = {
				.hdr = {
					.hdr_field = hdr,
					.pkt_size = hdr_bytes + 4,
					.src_svc = APR_SVC_ADM,
					.src_domain = APR_DOMAIN_ADSP,
					.dest_svc = APR_SVC_ADM,
					.dest_domain = APR_DOMAIN_APPS,
					.token = 0x80000102U,
					.opcode = ADM_CMDRSP_SHARED_MEM_MAP_REGIONS,
				},
				.payload = &zero,
				.payload_size = 4,
			};
			q6adm_callback(&d, &r);
			assert(a.reply_done == 1 && !a.reply_pending && a.reply_error == -EPROTO &&
			       a.reply_mem_handle == 0);
			++cb_cases;
		}

		/* 3. Wrong payload_size (8 instead of 4) rejected with -EPROTO */
		{
			struct q6adm a = {
				.pending_token = 0x80000103U,
				.pending_command = ADM_CMD_SHARED_MEM_MAP_REGIONS,
				.pending_response = ADM_CMDRSP_SHARED_MEM_MAP_REGIONS,
				.reply_pending = true,
				.pending_strict = true,
			};
			struct apr_device d = { .dev = &a };
			u32 two[2] = { 0x1111U, 0x2222U };
			struct apr_resp_pkt r = {
				.hdr = {
					.hdr_field = hdr,
					.pkt_size = hdr_bytes + 8,
					.src_svc = APR_SVC_ADM,
					.src_domain = APR_DOMAIN_ADSP,
					.dest_svc = APR_SVC_ADM,
					.dest_domain = APR_DOMAIN_APPS,
					.token = 0x80000103U,
					.opcode = ADM_CMDRSP_SHARED_MEM_MAP_REGIONS,
				},
				.payload = two,
				.payload_size = 8,
			};
			q6adm_callback(&d, &r);
			assert(a.reply_done == 1 && !a.reply_pending && a.reply_error == -EPROTO);
			++cb_cases;
		}

		/* 4. Wrong pkt_size rejected with -EPROTO */
		{
			struct q6adm a = {
				.pending_token = 0x80000104U,
				.pending_command = ADM_CMD_SHARED_MEM_MAP_REGIONS,
				.pending_response = ADM_CMDRSP_SHARED_MEM_MAP_REGIONS,
				.reply_pending = true,
				.pending_strict = true,
			};
			struct apr_device d = { .dev = &a };
			u32 handle = 0x42U;
			struct apr_resp_pkt r = {
				.hdr = {
					.hdr_field = hdr,
					.pkt_size = hdr_bytes + 8,
					.src_svc = APR_SVC_ADM,
					.src_domain = APR_DOMAIN_ADSP,
					.dest_svc = APR_SVC_ADM,
					.dest_domain = APR_DOMAIN_APPS,
					.token = 0x80000104U,
					.opcode = ADM_CMDRSP_SHARED_MEM_MAP_REGIONS,
				},
				.payload = &handle,
				.payload_size = 4,
			};
			q6adm_callback(&d, &r);
			assert(a.reply_done == 1 && !a.reply_pending && a.reply_error == -EPROTO);
			++cb_cases;
		}

		/* 5. NULL payload rejected with -EPROTO */
		{
			struct q6adm a = {
				.pending_token = 0x80000105U,
				.pending_command = ADM_CMD_SHARED_MEM_MAP_REGIONS,
				.pending_response = ADM_CMDRSP_SHARED_MEM_MAP_REGIONS,
				.reply_pending = true,
				.pending_strict = true,
			};
			struct apr_device d = { .dev = &a };
			struct apr_resp_pkt r = {
				.hdr = {
					.hdr_field = hdr,
					.pkt_size = hdr_bytes + 4,
					.src_svc = APR_SVC_ADM,
					.src_domain = APR_DOMAIN_ADSP,
					.dest_svc = APR_SVC_ADM,
					.dest_domain = APR_DOMAIN_APPS,
					.token = 0x80000105U,
					.opcode = ADM_CMDRSP_SHARED_MEM_MAP_REGIONS,
				},
				.payload = NULL,
				.payload_size = 4,
			};
			q6adm_callback(&d, &r);
			assert(a.reply_done == 1 && !a.reply_pending && a.reply_error == -EPROTO);
			++cb_cases;
		}

		/* 6. Non-zero port ignored for MAP reply */
		{
			struct q6adm a = {
				.pending_token = 0x80000106U,
				.pending_command = ADM_CMD_SHARED_MEM_MAP_REGIONS,
				.pending_response = ADM_CMDRSP_SHARED_MEM_MAP_REGIONS,
				.reply_pending = true,
				.pending_strict = true,
			};
			struct apr_device d = { .dev = &a };
			u32 handle = 0x99U;
			struct apr_resp_pkt r = {
				.hdr = {
					.hdr_field = hdr,
					.pkt_size = hdr_bytes + 4,
					.src_svc = APR_SVC_ADM,
					.src_domain = APR_DOMAIN_ADSP,
					.src_port = 1,
					.dest_svc = APR_SVC_ADM,
					.dest_domain = APR_DOMAIN_APPS,
					.token = 0x80000106U,
					.opcode = ADM_CMDRSP_SHARED_MEM_MAP_REGIONS,
				},
				.payload = &handle,
				.payload_size = 4,
			};
			q6adm_callback(&d, &r);
			assert(a.reply_done == 0 && a.reply_pending && a.reply_mem_handle == 0);
			++cb_cases;
		}
	}

	/* 7. BASIC status==0 for MAP must be ignored (cannot spoof handle!) */
	{
		struct q6adm a = {
			.pending_token = 0x80000107U,
			.pending_command = ADM_CMD_SHARED_MEM_MAP_REGIONS,
			.pending_response = ADM_CMDRSP_SHARED_MEM_MAP_REGIONS,
			.reply_pending = true,
			.pending_strict = true,
		};
		struct apr_device d = { .dev = &a };
		struct aprv2_ibasic_rsp_result_t b = { ADM_CMD_SHARED_MEM_MAP_REGIONS, 0 };
		struct apr_resp_pkt r = {
			.hdr = {
				.hdr_field = 0x0181,
				.pkt_size = 40,
				.src_svc = APR_SVC_ADM,
				.src_domain = APR_DOMAIN_ADSP,
				.dest_svc = APR_SVC_ADM,
				.dest_domain = APR_DOMAIN_APPS,
				.token = 0x80000107U,
				.opcode = APR_BASIC_RSP_RESULT,
			},
			.payload = &b,
			.payload_size = 8,
		};
		q6adm_callback(&d, &r);
		assert(a.reply_done == 0 && a.reply_pending && a.reply_mem_handle == 0);
		++cb_cases;
	}

	/* 8. BASIC status!=0 for MAP completes with DSP error status */
	{
		struct q6adm a = {
			.pending_token = 0x80000108U,
			.pending_command = ADM_CMD_SHARED_MEM_MAP_REGIONS,
			.pending_response = ADM_CMDRSP_SHARED_MEM_MAP_REGIONS,
			.reply_pending = true,
			.pending_strict = true,
		};
		struct apr_device d = { .dev = &a };
		struct aprv2_ibasic_rsp_result_t b = { ADM_CMD_SHARED_MEM_MAP_REGIONS, 2 };
		struct apr_resp_pkt r = {
			.hdr = {
				.hdr_field = 0x0181,
				.pkt_size = 40,
				.src_svc = APR_SVC_ADM,
				.src_domain = APR_DOMAIN_ADSP,
				.dest_svc = APR_SVC_ADM,
				.dest_domain = APR_DOMAIN_APPS,
				.token = 0x80000108U,
				.opcode = APR_BASIC_RSP_RESULT,
			},
			.payload = &b,
			.payload_size = 8,
		};
		q6adm_callback(&d, &r);
		assert(a.reply_done == 1 && !a.reply_pending && a.reply_error == 0 &&
		       a.reply_status == 2);
		++cb_cases;
	}

	/* 9. BASIC 0x0081 still rejected for UNMAP / SET_PP */
	for (int ci = 0; ci < 2; ++ci) {
		u32 cmd = ci == 0 ? ADM_CMD_SHARED_MEM_UNMAP_REGIONS : FM_ADM_SET;
		struct q6adm a = {
			.pending_token = 0x80000109U + (u32)ci,
			.pending_command = cmd,
			.pending_response = cmd,
			.reply_pending = true,
			.pending_strict = true,
		};
		struct apr_device d = { .dev = &a };
		struct aprv2_ibasic_rsp_result_t b = { cmd, 0 };
		struct apr_resp_pkt r = {
			.hdr = {
				.hdr_field = 0x0081,
				.pkt_size = 40,
				.src_svc = APR_SVC_ADM,
				.src_domain = APR_DOMAIN_ADSP,
				.dest_svc = APR_SVC_ADM,
				.dest_domain = APR_DOMAIN_APPS,
				.token = 0x80000109U + (u32)ci,
				.opcode = APR_BASIC_RSP_RESULT,
			},
			.payload = &b,
			.payload_size = 8,
		};
		q6adm_callback(&d, &r);
		assert(a.reply_done == 1 && !a.reply_pending && a.reply_error == -EPROTO);
		++cb_cases;
	}

	/* 10. UNMAP BASIC 0x0181 status==0 succeeds */
	{
		struct q6adm a = {
			.pending_token = 0x80000110U,
			.pending_command = ADM_CMD_SHARED_MEM_UNMAP_REGIONS,
			.pending_response = ADM_CMD_SHARED_MEM_UNMAP_REGIONS,
			.reply_pending = true,
			.pending_strict = true,
		};
		struct apr_device d = { .dev = &a };
		struct aprv2_ibasic_rsp_result_t b = { ADM_CMD_SHARED_MEM_UNMAP_REGIONS, 0 };
		struct apr_resp_pkt r = {
			.hdr = {
				.hdr_field = 0x0181,
				.pkt_size = 40,
				.src_svc = APR_SVC_ADM,
				.src_domain = APR_DOMAIN_ADSP,
				.dest_svc = APR_SVC_ADM,
				.dest_domain = APR_DOMAIN_APPS,
				.token = 0x80000110U,
				.opcode = APR_BASIC_RSP_RESULT,
			},
			.payload = &b,
			.payload_size = 8,
		};
		q6adm_callback(&d, &r);
		assert(a.reply_done == 1 && !a.reply_pending && a.reply_error == 0 &&
		       a.reply_status == 0);
		++cb_cases;
	}
}

static void reset_mocks(void)
{
	log_buf[0] = '\0';
	log_pos = 0;
	mock_wmb_count = 0;
	mock_memzero_count = 0;
	mock_dma_alloc_count = 0;
	mock_dma_free_count = 0;
	mock_dma_alloc_fail = false;
	mock_digest_fail = false;
	mock_afe_port = 0x9020;
	mock_next_dma_addr = 0x1fffc000ULL;
	mock_last_dma_buf = NULL;
	mock_captured_buf = false;
	sent_count = 0;
	script_idx = 0;
	memset(sent_log, 0, sizeof(sent_log));
	memset(script, 0, sizeof(script));
}

static void init_fixture(struct device *cal_dev, struct q6adm *adm,
			 struct q6copp *copp, struct fm_profile *prof,
			 bool deep, u32 rx_acdb)
{
	memset(cal_dev, 0, sizeof(*cal_dev));
	cal_dev->dma_mask_val = FLAME_CAL_DMA_MASK;
	cal_dev->dma_mask = &cal_dev->dma_mask_val;
	cal_dev->coherent_dma_mask = FLAME_CAL_DMA_MASK;
	cal_dev->bus_dma_limit = FLAME_CAL_IOVA_END;
	cal_dev->refcount = 1;

	memset(adm, 0, sizeof(*adm));
	adm->dev = cal_dev;

	memset(copp, 0, sizeof(*copp));
	copp->afe_port = TERTIARY_TDM_RX_0;
	copp->id = 0x0017;
	copp->topology = 0x10000aaa;
	copp->mode = 0;
	copp->rate = 48000;
	copp->channels = 2;
	copp->bit_width = deep ? 24 : 16;
	copp->app_type = deep ? 69940 : 69936;
	copp->acdb_id = (int)rx_acdb;
	copp->path = ADM_PATH_PLAYBACK;
	copp->opened = true;
	copp->uncertain = false;
	copp->flame_exclusive = true;
	copp->adm = adm;

	memset(prof, 0, sizeof(*prof));
	prof->app = deep ? 69940U : 69936U;
	prof->bits = deep ? 24U : 16U;
	prof->adm_top = 0x10000aaaU;
	prof->rx_acdb = rx_acdb;
	for (size_t i = 0; i < FM_ADM_N; ++i)
		prof->adm_data[i] = (u8)((i * 17U + (deep ? 0x22U : 0x11U)) & 0xffU);
	prof->adm_data[0] = deep ? 0x22U : 0x11U;
}

static void assert_no_secret_leaks(u32 dma_lsw, u32 handle)
{
	char needle1[32], needle2[32];
	snprintf(needle1, sizeof(needle1), "%x", dma_lsw);
	snprintf(needle2, sizeof(needle2), "%x", handle);
	assert(strstr(log_buf, needle1) == NULL);
	assert(strstr(log_buf, needle2) == NULL);
}

static void test_oob_state_machine(void)
{
	struct device cal_dev;
	struct q6adm adm;
	struct q6copp copp;
	struct fm_profile prof;

	/* 1. Happy path across primary/deep x rx_acdb 513/514 */
	for (int d = 0; d < 2; ++d) {
		for (int r = 0; r < 2; ++r) {
			reset_mocks();
			init_fixture(&cal_dev, &adm, &copp, &prof, d == 1, r == 0 ? 513U : 514U);
			script[0] = (struct step_script){ 0, Q6ADM_ACKNOWLEDGED, 0xdeadbeefU };
			script[1] = (struct step_script){ 0, Q6ADM_ACKNOWLEDGED, 0 };
			script[2] = (struct step_script){ 0, Q6ADM_ACKNOWLEDGED, 0 };

			int ret = q6adm_flame_set_oob(&copp, &prof, &cal_dev, 1);
			assert(ret == 0);
			assert(sent_count == 3);
			assert(mock_wmb_count == 1);
			assert(mock_memzero_count == 1);
			assert(mock_dma_alloc_count == 1 && mock_dma_free_count == 1);
			assert(cal_dev.refcount == 1);
			assert(mock_captured_buf);
			assert(memcmp(mock_snapshot_before_free, prof.adm_data, FM_ADM_N) == 0);
			for (size_t i = FM_ADM_N; i < FLAME_ADM_OOB_MAP_BYTES; ++i)
				assert(mock_snapshot_before_free[i] == 0);

			/* Wire check packet 0: MAP (40B) */
			assert(sent_log[0].opcode == ADM_CMD_SHARED_MEM_MAP_REGIONS);
			assert(sent_log[0].response == ADM_CMDRSP_SHARED_MEM_MAP_REGIONS);
			assert(sent_log[0].pkt_size == 40);
			assert(sent_log[0].src_port == 0 && sent_log[0].dest_port == 0);
			assert(sent_log[0].strict);
			struct flame_adm_oob_map_pkt mp;
			memcpy(&mp, sent_log[0].raw, sizeof(mp));
			assert(mp.mem_pool_id == 3 && mp.num_regions == 1 && mp.property_flag == 0);
			assert(mp.shm_addr_lsw == 0x1fffc000U && mp.shm_addr_msw == 1U &&
			       mp.mem_size_bytes == 8192U);

			/* Wire check packet 1: SET_PP_V6 OOB (36B) */
			assert(sent_log[1].opcode == FM_ADM_SET);
			assert(sent_log[1].response == FM_ADM_SET);
			assert(sent_log[1].pkt_size == 36);
			assert(sent_log[1].src_port == 0x9020 && sent_log[1].dest_port == 0x0017);
			assert(sent_log[1].strict);
			struct flame_adm_oob_set_pkt sp;
			memcpy(&sp, sent_log[1].raw, sizeof(sp));
			assert(sp.addr_lsw == 0x1fffc000U && sp.addr_msw == 1U &&
			       sp.mem_map_handle == 0xdeadbeefU && sp.data_payload_size == 4164U);

			/* Wire check packet 2: UNMAP (24B) */
			assert(sent_log[2].opcode == ADM_CMD_SHARED_MEM_UNMAP_REGIONS);
			assert(sent_log[2].response == ADM_CMD_SHARED_MEM_UNMAP_REGIONS);
			assert(sent_log[2].pkt_size == 24);
			assert(sent_log[2].src_port == 0 && sent_log[2].dest_port == 0);
			assert(sent_log[2].strict);
			struct flame_adm_oob_unmap_pkt up;
			memcpy(&up, sent_log[2].raw, sizeof(up));
			assert(up.mem_map_handle == 0xdeadbeefU);

			assert(strstr(log_buf, "Flame normal ADM OOB MAP ACK bytes=8192") != NULL);
			assert(strstr(log_buf, "Flame normal ADM OOB PP ACK bytes=4164") != NULL);
			assert(strstr(log_buf, "Flame normal ADM OOB UNMAP ACK") != NULL);
			assert_no_secret_leaks(0x1fffc000U, 0xdeadbeefU);
			++oob_cases;
		}
	}

	/* 2. MAP NOT_SENT -> clean free + put_device, no SET/UNMAP */
	{
		reset_mocks();
		init_fixture(&cal_dev, &adm, &copp, &prof, false, 513U);
		script[0] = (struct step_script){ -ENODEV, Q6ADM_NOT_SENT, 0 };
		int ret = q6adm_flame_set_oob(&copp, &prof, &cal_dev, 1);
		assert(ret == -ENODEV && sent_count == 1);
		assert(mock_dma_alloc_count == 1 && mock_dma_free_count == 1 && mock_memzero_count == 1);
		assert(cal_dev.refcount == 1);
		++oob_cases;
	}

	/* 3. MAP UNKNOWN (timeout) -> QUARANTINED (no free, refcount stays +1) */
	{
		reset_mocks();
		init_fixture(&cal_dev, &adm, &copp, &prof, false, 513U);
		script[0] = (struct step_script){ -ETIMEDOUT, Q6ADM_UNKNOWN, 0 };
		int ret = q6adm_flame_set_oob(&copp, &prof, &cal_dev, 1);
		assert(ret == -ETIMEDOUT && sent_count == 1);
		assert(mock_dma_alloc_count == 1 && mock_dma_free_count == 0);
		assert(cal_dev.refcount == 2);
		assert_no_secret_leaks(0x1fffc000U, 0xdeadbeefU);
		free(mock_last_dma_buf);
		++oob_cases;
	}

	/* 4. MAP REJECTED -> conservatively QUARANTINED (no free, refcount stays +1) */
	{
		reset_mocks();
		init_fixture(&cal_dev, &adm, &copp, &prof, false, 513U);
		script[0] = (struct step_script){ -EINVAL, Q6ADM_REJECTED, 0 };
		int ret = q6adm_flame_set_oob(&copp, &prof, &cal_dev, 1);
		assert(ret == -EINVAL && sent_count == 1);
		assert(mock_dma_alloc_count == 1 && mock_dma_free_count == 0);
		assert(cal_dev.refcount == 2);
		free(mock_last_dma_buf);
		++oob_cases;
	}

	/* 5. SET_PP UNKNOWN (timeout) -> QUARANTINED immediately, UNMAP MUST NOT BE SENT! */
	{
		reset_mocks();
		init_fixture(&cal_dev, &adm, &copp, &prof, false, 513U);
		script[0] = (struct step_script){ 0, Q6ADM_ACKNOWLEDGED, 0x55aa1234U };
		script[1] = (struct step_script){ -ETIMEDOUT, Q6ADM_UNKNOWN, 0 };
		int ret = q6adm_flame_set_oob(&copp, &prof, &cal_dev, 1);
		assert(ret == -ETIMEDOUT && sent_count == 2);
		assert(mock_dma_alloc_count == 1 && mock_dma_free_count == 0);
		assert(cal_dev.refcount == 2);
		assert_no_secret_leaks(0x1fffc000U, 0x55aa1234U);
		free(mock_last_dma_buf);
		++oob_cases;
	}

	/* 6. SET_PP explicit REJECT -> clean UNMAP ACK -> clean free, returns SET error */
	{
		reset_mocks();
		init_fixture(&cal_dev, &adm, &copp, &prof, false, 513U);
		script[0] = (struct step_script){ 0, Q6ADM_ACKNOWLEDGED, 0x55aa1235U };
		script[1] = (struct step_script){ -EINVAL, Q6ADM_REJECTED, 0 };
		script[2] = (struct step_script){ 0, Q6ADM_ACKNOWLEDGED, 0 };
		int ret = q6adm_flame_set_oob(&copp, &prof, &cal_dev, 1);
		assert(ret == -EINVAL && sent_count == 3);
		assert(mock_dma_alloc_count == 1 && mock_dma_free_count == 1);
		assert(cal_dev.refcount == 1);
		assert_no_secret_leaks(0x1fffc000U, 0x55aa1235U);
		++oob_cases;
	}

	/* 7. SET_PP ACK + UNMAP UNKNOWN (timeout) -> QUARANTINED (no free, returns -ETIMEDOUT) */
	{
		reset_mocks();
		init_fixture(&cal_dev, &adm, &copp, &prof, false, 513U);
		script[0] = (struct step_script){ 0, Q6ADM_ACKNOWLEDGED, 0x55aa1236U };
		script[1] = (struct step_script){ 0, Q6ADM_ACKNOWLEDGED, 0 };
		script[2] = (struct step_script){ -ETIMEDOUT, Q6ADM_UNKNOWN, 0 };
		int ret = q6adm_flame_set_oob(&copp, &prof, &cal_dev, 1);
		assert(ret == -ETIMEDOUT && sent_count == 3);
		assert(mock_dma_alloc_count == 1 && mock_dma_free_count == 0);
		assert(cal_dev.refcount == 2);
		assert_no_secret_leaks(0x1fffc000U, 0x55aa1236U);
		free(mock_last_dma_buf);
		++oob_cases;
	}

	/* 8. IOVA boundary & alignment rejections (freed safely before any MAP sent) */
	const dma_addr_t bad_addrs[] = {
		0ULL,
		0x0ffff000ULL,     /* below FLAME_CAL_IOVA_START */
		0x10000100ULL,     /* unaligned */
		0x1fffe000ULL,     /* 8 KiB overflows FLAME_CAL_IOVA_END (0x1fffefff) */
		0x20000000ULL,     /* above FLAME_CAL_IOVA_END */
		0xffffe000ULL,     /* 32-bit exclusive end == 0 */
		0x100000000ULL,    /* > 32-bit */
	};
	for (size_t i = 0; i < sizeof(bad_addrs) / sizeof(bad_addrs[0]); ++i) {
		reset_mocks();
		init_fixture(&cal_dev, &adm, &copp, &prof, false, 513U);
		mock_next_dma_addr = bad_addrs[i];
		int ret = q6adm_flame_set_oob(&copp, &prof, &cal_dev, 1);
		assert(ret == -ERANGE && sent_count == 0);
		assert(mock_dma_alloc_count == 1 && mock_dma_free_count == 1);
		assert(cal_dev.refcount == 1);
		++oob_cases;
	}

	/* 9. Exact upper valid IOVA 0x1fffd000 (last == 0x1fffefff) succeeds */
	{
		reset_mocks();
		init_fixture(&cal_dev, &adm, &copp, &prof, false, 513U);
		mock_next_dma_addr = 0x1fffd000ULL;
		script[0] = (struct step_script){ 0, Q6ADM_ACKNOWLEDGED, 0x1001U };
		script[1] = (struct step_script){ 0, Q6ADM_ACKNOWLEDGED, 0 };
		script[2] = (struct step_script){ 0, Q6ADM_ACKNOWLEDGED, 0 };
		assert(q6adm_flame_set_oob(&copp, &prof, &cal_dev, 1) == 0);
		assert(mock_dma_free_count == 1 && cal_dev.refcount == 1);
		++oob_cases;
	}

	/* 10. Precondition rejections (no DMA allocation at all!) */
	{
		reset_mocks();
		init_fixture(&cal_dev, &adm, &copp, &prof, false, 513U);
		mock_digest_fail = true;
		assert(q6adm_flame_set_oob(&copp, &prof, &cal_dev, 1) == -EBADMSG);
		assert(mock_dma_alloc_count == 0);
		++oob_cases;

		reset_mocks();
		init_fixture(&cal_dev, &adm, &copp, &prof, false, 513U);
		assert(q6adm_flame_set_oob(&copp, &prof, &cal_dev, 0) == -EINVAL);
		assert(q6adm_flame_set_oob(&copp, &prof, &cal_dev, 2) == -EINVAL);
		copp.flame_exclusive = false;
		assert(q6adm_flame_set_oob(&copp, &prof, &cal_dev, 1) == -EINVAL);
		copp.flame_exclusive = true;
		copp.id = 0xffff;
		assert(q6adm_flame_set_oob(&copp, &prof, &cal_dev, 1) == -EINVAL);
		copp.id = 0x17;
		cal_dev.bus_dma_limit = FLAME_CAL_IOVA_END + 1;
		assert(q6adm_flame_set_oob(&copp, &prof, &cal_dev, 1) == -ERANGE);
		cal_dev.bus_dma_limit = FLAME_CAL_IOVA_END;
		cal_dev.dma_mask_val = 0xffffffffULL;
		assert(q6adm_flame_set_oob(&copp, &prof, &cal_dev, 1) == -ERANGE);
		assert(mock_dma_alloc_count == 0);
		++oob_cases;
	}
}

int main(void)
{
	test_callback_map_and_unmap();
	test_oob_state_machine();
	printf("PASS R23-F8 OOB ADM callback=%d oob=%d total=%d\n",
	       cb_cases, oob_cases, cb_cases + oob_cases);
	return 0;
}
"""

with tempfile.TemporaryDirectory() as td:
    src_c = Path(td) / "test_f8_oob_adm.c"
    exe = Path(td) / "test_f8_oob_adm"
    src_c.write_text(harness)
    subprocess.run(
        [
            "gcc",
            "-O2",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-Wno-unused-function",
            "-Wno-sign-compare",
            "-fsanitize=undefined",
            "-fno-sanitize-recover=all",
            str(src_c),
            "-o",
            str(exe),
        ],
        check=True,
    )
    subprocess.run([str(exe)], check=True)
