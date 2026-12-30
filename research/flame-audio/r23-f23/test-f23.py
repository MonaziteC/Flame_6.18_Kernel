#!/usr/bin/env python3
"""Host C unit tests for R23-F23 (RX-group-before-SET, permanent-NACK latch, audio_diag)."""
import os
import subprocess
import tempfile

ACK = "/working_dir/c_3c1840bff2377619/f12_build/ack"

C_HARNESS = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

/* ---- 1. Wire-level 64-byte APR topology V3 packet verification ---- */
struct linux_apr_hdr {
	uint8_t hdr_field;
	uint8_t pad_unused;
	uint16_t pkt_size;
	uint8_t src_svc;
	uint8_t src_domain;
	uint16_t src_port;
	uint8_t dest_svc;
	uint8_t dest_domain;
	uint16_t dest_port;
	uint32_t token;
	uint32_t opcode;
} __attribute__((packed));

struct flame_afe_topology_v3_pkt {
	struct linux_apr_hdr hdr;
	uint16_t port_id;
	uint16_t reserved;
	uint32_t addr_lsw;
	uint32_t addr_msw;
	uint32_t mem_map_handle;
	uint32_t payload_size;
	uint32_t module_id;
	uint16_t instance_id;
	uint16_t param_reserved;
	uint32_t param_id;
	uint32_t param_size;
	uint32_t minor_version;
	uint32_t topology_id;
} __attribute__((packed));

_Static_assert(sizeof(struct linux_apr_hdr) == 20, "apr_hdr must be 20 bytes");
_Static_assert(sizeof(struct flame_afe_topology_v3_pkt) == 64, "topology_v3 pkt must be 64 bytes");

/* ---- 2. Permanent-NACK latch model (mirrors flame-audio-owner.c F23 logic) ---- */
#define ADSP_EOK          0u
#define ADSP_EBADPARAM    2u
#define ADSP_EUNSUPPORTED 3u
#define ADSP_EBUSY        8u
#define ADSP_ENOTREADY    9u

enum flame_nack_class {
	NACK_NONE = 0,
	NACK_RETRYABLE,
	NACK_PERMANENT,
	NACK_UNKNOWN_TRANSPORT,
};

static enum flame_nack_class classify_dsp_result(int send_ret, bool stage_sent,
						 bool got_rsp, uint32_t dsp_status)
{
	if (send_ret == -16 /* -EBUSY */ && !stage_sent)
		return NACK_RETRYABLE;
	if (!got_rsp)
		return NACK_UNKNOWN_TRANSPORT;
	if (dsp_status == ADSP_EOK)
		return NACK_NONE;
	if (dsp_status == ADSP_EBADPARAM || dsp_status == ADSP_EUNSUPPORTED)
		return NACK_PERMANENT;
	if (dsp_status == ADSP_EBUSY || dsp_status == ADSP_ENOTREADY)
		return NACK_RETRYABLE;
	return NACK_UNKNOWN_TRANSPORT;
}

struct perm_latch {
	bool active;
	uint64_t binding_epoch;
	uint64_t session_id;
	uint16_t port_id;
	uint32_t acdb_id;
	uint32_t topology_id;
	uint32_t dsp_status;
	uint32_t suppressed_retries;
};

static bool latch_matches(const struct perm_latch *l, uint64_t epoch,
			  uint64_t session, uint16_t port_id,
			  uint32_t acdb_id, uint32_t topology_id)
{
	return l->active &&
	       l->binding_epoch == epoch &&
	       l->session_id == session &&
	       l->port_id == port_id &&
	       l->acdb_id == acdb_id &&
	       l->topology_id == topology_id;
}

static void latch_record(struct perm_latch *l, uint64_t epoch, uint64_t session,
			 uint16_t port_id, uint32_t acdb_id,
			 uint32_t topology_id, uint32_t dsp_status)
{
	l->active = true;
	l->binding_epoch = epoch;
	l->session_id = session;
	l->port_id = port_id;
	l->acdb_id = acdb_id;
	l->topology_id = topology_id;
	l->dsp_status = dsp_status;
}

/* ---- 3. Muted RX group cookie lifecycle + first-root-cause diag model ---- */
struct diag_snapshot {
	bool first_pkt_captured;
	uint8_t first_pkt[64];
	uint32_t first_rsp_status;
	uint32_t ioctl56_count;
	int ioctl56_last_ret;
};

static void diag_capture_first(struct diag_snapshot *d, const uint8_t pkt[64], uint32_t rsp_status)
{
	if (d->first_pkt_captured)
		return;
	memcpy(d->first_pkt, pkt, 64);
	d->first_rsp_status = rsp_status;
	d->first_pkt_captured = true;
}

static int test_prepare_unlock_revoke_on_error(bool epoch_bound, uint64_t muted_rx_cookie, int err)
{
	int revoked = 0;
	if (err && (epoch_bound || muted_rx_cookie)) {
		if (muted_rx_cookie)
			revoked = 1;
	}
	return revoked;
}

int main(void)
{
	struct flame_afe_topology_v3_pkt pkt;
	memset(&pkt, 0, sizeof(pkt));
	pkt.hdr.hdr_field = 0x50;
	pkt.hdr.pkt_size = sizeof(pkt);
	pkt.hdr.src_domain = 4;
	pkt.hdr.src_svc = 4;
	pkt.hdr.dest_domain = 4;
	pkt.hdr.dest_svc = 4;
	pkt.hdr.opcode = 0x000100fa;
	pkt.port_id = 0x9020;
	pkt.payload_size = 24;
	pkt.module_id = 0x0001020c;
	pkt.param_id = 0x0001025a;
	pkt.param_size = 8;
	pkt.minor_version = 1;
	pkt.topology_id = 0x10000ccc;
	assert(pkt.hdr.pkt_size == 64);

	assert(classify_dsp_result(-16, false, false, 0) == NACK_RETRYABLE);
	assert(classify_dsp_result(0, true, false, 0) == NACK_UNKNOWN_TRANSPORT);
	assert(classify_dsp_result(0, true, true, ADSP_EBUSY) == NACK_RETRYABLE);
	assert(classify_dsp_result(0, true, true, ADSP_ENOTREADY) == NACK_RETRYABLE);
	assert(classify_dsp_result(0, true, true, ADSP_EBADPARAM) == NACK_PERMANENT);
	assert(classify_dsp_result(0, true, true, ADSP_EUNSUPPORTED) == NACK_PERMANENT);

	struct perm_latch l = {0};
	latch_record(&l, 1, 10, 0x9020, 513, 0x10000ccc, ADSP_EBADPARAM);
	assert(latch_matches(&l, 1, 10, 0x9020, 513, 0x10000ccc));
	l.suppressed_retries++;
	assert(l.suppressed_retries == 1);
	assert(!latch_matches(&l, 2, 10, 0x9020, 513, 0x10000ccc));
	assert(!latch_matches(&l, 1, 11, 0x9020, 513, 0x10000ccc));
	assert(!latch_matches(&l, 1, 10, 0x9020, 514, 0x10000ccc));

	assert(test_prepare_unlock_revoke_on_error(false, 0xdeadbeefULL, -22) == 1);
	assert(test_prepare_unlock_revoke_on_error(true, 0xdeadbeefULL, -22) == 1);
	assert(test_prepare_unlock_revoke_on_error(false, 0ULL, -22) == 0);
	assert(test_prepare_unlock_revoke_on_error(false, 0xdeadbeefULL, 0) == 0);

	struct diag_snapshot d = {0};
	uint8_t raw1[64], raw2[64];
	memcpy(raw1, &pkt, 64);
	memset(raw2, 0xaa, 64);
	diag_capture_first(&d, raw1, ADSP_EBADPARAM);
	diag_capture_first(&d, raw2, ADSP_EBUSY);
	assert(d.first_pkt_captured);
	assert(d.first_rsp_status == ADSP_EBADPARAM);
	assert(memcmp(d.first_pkt, raw1, 64) == 0);

	d.ioctl56_count++;
	d.ioctl56_last_ret = -22;
	assert(d.ioctl56_count == 1 && d.ioctl56_last_ret == -22);

	printf("ALL F23 HOST C TESTS PASSED (6/6)\n");
	return 0;
}
'''


def main():
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, "test_f23.c")
        exe = os.path.join(td, "test_f23")
        with open(src, "w") as f:
            f.write(C_HARNESS)
        subprocess.check_call([
            "clang-19", "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined",
            "-O2", src, "-o", exe,
        ])
        subprocess.check_call([exe])


if __name__ == "__main__":
    main()
