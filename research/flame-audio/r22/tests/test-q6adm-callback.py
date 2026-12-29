#!/usr/bin/env python3
"""Production q6adm_callback extraction UBSan test (R22f).

Verifies strict ADM reply parsing directly against sound/soc/qcom/qdsp6/q6adm.c:
- Non-zero open.reserved padding in ADM_CMDRSP_DEVICE_OPEN_V5 is accepted (matching
  upstream Linux and stock Pixel 4 q6adm) while recording reply_reserved.
- Dedicated ADM_CMDRSP_DEVICE_OPEN_V5 accepts OEM EVENT (0x0081) alongside CMD_RSP
  (0x0181) with exact 40-byte packet / 8-byte payload; non-OPEN commands still
  reject 0x0081.
- INVALID_COPP_ID (0xff) and 0xffff are rejected with -EPROTO without leaking
  reply_copp_id.
- All peer, token, service, domain, reversed port, size, NULL payload, and duplicate
  reply checks remain enforced.
"""
from pathlib import Path
import subprocess
import sys
import tempfile

src = (Path(sys.argv[1]) / "sound/soc/qcom/qdsp6/q6adm.c").read_text()
cb = src[src.index("static int q6adm_callback("):src.index("static struct q6copp *q6adm_alloc_copp(")]

pre = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef uint16_t u16;
typedef uint32_t u32;
typedef uint8_t u8;

#define __packed __attribute__((packed))
#define APR_BASIC_RSP_RESULT 0x110e8
#define ADM_CMDRSP_DEVICE_OPEN_V5 0x10329
#define ADM_CMD_DEVICE_OPEN_V5 0x10326
#define ADM_CMD_DEVICE_CLOSE_V5 0x10327
#define ADM_CMD_MATRIX_MAP_ROUTINGS_V5 0x10325
#define FM_ADM_SET 0x1035d
#define APR_SVC_ADM 8
#define APR_DOMAIN_APPS 5
#define APR_DOMAIN_ADSP 4
#define APR_MSG_TYPE_EVENT 0
#define APR_MSG_TYPE_CMD_RSP 1
#define APR_HDR_FIELD_MT(h) (((h) >> 8) & 3)
#define APR_HDR_FIELD_SIZE_BYTES(h) ((((h) >> 4) & 15) * 4)
#define INVALID_COPP_ID 0xff
#define CONFIG_SND_SOC_QDSP6_FLAME_RESEARCH 1

struct apr_hdr {
	u16 hdr_field, pkt_size;
	u8 src_svc, src_domain;
	u16 src_port;
	u8 dest_svc, dest_domain;
	u16 dest_port;
	u32 token, opcode;
} __packed;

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

#define dev_get_drvdata(x) (*(x))
#define spin_lock_irqsave(l, f) ((f) = 0, (void)(l))
#define spin_unlock_irqrestore(l, f) ((void)(l), (void)(f))
#define complete(p) (++*(p))

struct q6adm {
	int reply_lock, reply_done;
	u32 pending_token, pending_command, pending_response, reply_status, reply_opcode;
	u16 reply_copp_id, reply_raw_copp, reply_hdr_field, reply_pkt_size, reply_reserved;
	int reply_payload_size, reply_error;
	bool reply_pending, pending_strict;
	u16 src, dst;
};
"""

post = r"""
static int cases;

static void run_case(int cmd, int hdr, int mode)
{
	struct q6adm a = {
		.pending_token = 0x8000004f,
		.pending_command = cmd,
		.pending_response = cmd == ADM_CMD_DEVICE_OPEN_V5 ? ADM_CMDRSP_DEVICE_OPEN_V5 : cmd,
		.reply_pending = true,
		.pending_strict = true,
		.src = 0x33,
		.dst = 0x42,
		.reply_copp_id = INVALID_COPP_ID,
	};
	struct apr_device d = { .dev = &a };
	struct apr_resp_pkt r = {
		.hdr = {
			.hdr_field = hdr,
			.pkt_size = ((hdr == 0x0181 || hdr == 0x0081) ? 32 : 20) + 8,
			.src_svc = 8,
			.src_domain = 4,
			.src_port = 0x42,
			.dest_svc = 8,
			.dest_domain = 5,
			.dest_port = 0x33,
			.token = 0x8000004f,
			.opcode = cmd == ADM_CMD_DEVICE_OPEN_V5 ? ADM_CMDRSP_DEVICE_OPEN_V5 : APR_BASIC_RSP_RESULT,
		},
		.payload_size = 8,
	};
	u32 p[2] = {
		cmd == ADM_CMD_DEVICE_OPEN_V5 ? 0 : (u32)cmd,
		cmd == ADM_CMD_DEVICE_OPEN_V5 ? 0x17 : 0,
	};
	r.payload = p;

	int expect = 1;
	bool err = false;

	switch (mode) {
	case 0:
		break;
	case 1:
		r.hdr.token++;
		expect = 0;
		break;
	case 2:
		r.hdr.src_svc++;
		expect = 0;
		break;
	case 3:
		r.hdr.dest_svc++;
		expect = 0;
		break;
	case 4:
		r.hdr.src_domain++;
		expect = 0;
		break;
	case 5:
		r.hdr.dest_domain++;
		expect = 0;
		break;
	case 6:
		r.hdr.src_port++;
		expect = 0;
		break;
	case 7:
		r.hdr.dest_port++;
		expect = 0;
		break;
	case 8:
		r.hdr.hdr_field = (hdr & ~0x300) | 0x200;
		expect = 0;
		break;
	case 9:
		r.hdr.hdr_field = (hdr & ~0x300) | 0x300;
		expect = 0;
		break;
	case 10:
		r.hdr.opcode = 0x1111;
		expect = 0;
		break;
	case 11:
		r.payload_size = 7;
		r.hdr.pkt_size--;
		err = true;
		break;
	case 12:
		r.payload_size = 9;
		r.hdr.pkt_size++;
		err = true;
		break;
	case 13:
		r.hdr.pkt_size++;
		err = true;
		break;
	case 14:
		r.payload = NULL;
		err = true;
		break;
	case 15:
		if (cmd == ADM_CMD_DEVICE_OPEN_V5) {
			r.hdr.opcode = APR_BASIC_RSP_RESULT;
			p[0] = cmd;
			p[1] = 0;
			expect = 0;
		} else {
			p[0]++;
			expect = 0;
		}
		break;
	case 16:
		if (cmd == ADM_CMD_DEVICE_OPEN_V5) {
			p[1] = 0xff;
			err = true;
		} else {
			p[1] = 7;
		}
		break;
	case 17:
		if (cmd == ADM_CMD_DEVICE_OPEN_V5) {
			/* Non-zero ADSP reserved padding in upper 16 bits must succeed. */
			p[1] = 0xdead0017U;
		} else {
			r.hdr.opcode = ADM_CMDRSP_DEVICE_OPEN_V5;
			expect = 0;
		}
		break;
	case 18:
		r.hdr.hdr_field = 0x0180;
		r.hdr.pkt_size = 40;
		err = true;
		break;
	case 19:
		r.hdr.hdr_field = 0x0182;
		r.hdr.pkt_size = 40;
		err = true;
		break;
	case 20:
		r.hdr.hdr_field = 0x0081;
		r.hdr.pkt_size = 40;
		/* Dedicated OPEN_V5 accepts OEM EVENT 0x0081; BASIC still rejects it. */
		if (cmd != ADM_CMD_DEVICE_OPEN_V5)
			err = true;
		break;
	case 21:
		r.hdr.hdr_field = 0x1181;
		r.hdr.pkt_size = 40;
		err = true;
		break;
	case 22:
		r.hdr.hdr_field = 0x0171;
		r.hdr.pkt_size = 36;
		err = true;
		break;
	case 23:
		r.hdr.hdr_field = 0x0191;
		r.hdr.pkt_size = 44;
		err = true;
		break;
	case 24:
		r.hdr.hdr_field = 0x0181;
		r.hdr.pkt_size = 36;
		r.payload_size = 4;
		err = true;
		break;
	case 25:
		if (cmd == ADM_CMD_DEVICE_OPEN_V5) {
			p[1] = 0x0000ffffU;
			err = true;
		} else {
			p[1] = 0;
		}
		break;
	}

	assert(q6adm_callback(&d, &r) == 0);
	assert(a.reply_done == expect);
	assert(a.reply_pending == !expect);
	assert(a.reply_error == (err ? -EPROTO : 0));
	if (expect && !err && cmd == ADM_CMD_DEVICE_OPEN_V5) {
		assert(a.reply_copp_id == 0x17);
		if (mode == 17)
			assert(a.reply_reserved == 0xdead);
	}
	if (err && cmd == ADM_CMD_DEVICE_OPEN_V5)
		assert(a.reply_copp_id == INVALID_COPP_ID);
	if (expect && !err && cmd != ADM_CMD_DEVICE_OPEN_V5)
		assert(a.reply_status == (mode == 16 ? 7U : 0U));
	/* Duplicate delivery after completion must be ignored. */
	q6adm_callback(&d, &r);
	assert(a.reply_done == expect);
	cases++;
}

int main(void)
{
	int cmds[] = {
		ADM_CMD_DEVICE_OPEN_V5,
		ADM_CMD_DEVICE_CLOSE_V5,
		ADM_CMD_MATRIX_MAP_ROUTINGS_V5,
		FM_ADM_SET,
	};
	int hdrs[] = { 0x0150, 0x0050, 0x0181 };

	for (unsigned i = 0; i < 4; i++)
		for (unsigned j = 0; j < 3; j++)
			for (int k = 0; k < 26; k++)
				run_case(cmds[i], hdrs[j], k);
	printf("PASS %d R22f strict q6adm_callback UBSan cases (reserved padding + 0x0081 OPEN_V5 + error/peer guards).\n",
	       cases);
	return 0;
}
"""

with tempfile.TemporaryDirectory(prefix="flame-r22f-adm-test-") as td:
    cfile = Path(td) / "test.c"
    exe = Path(td) / "test"
    cfile.write_text(pre + "\n" + cb + "\n" + post)
    subprocess.run(
        ["cc", "-Wall", "-Werror", "-fsanitize=undefined", "-fno-sanitize-recover=all", str(cfile), "-o", str(exe)],
        check=True,
    )
    subprocess.run([str(exe)], check=True)
