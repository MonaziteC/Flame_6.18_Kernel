#ifndef __MOCK_APR_H__
#define __MOCK_APR_H__
#include <linux/types.h>
/* Match the ACK APR public header, no transport or real hardware. */
#define APR_SEQ_CMD_HDR_FIELD 0x0250
#define APR_BASIC_RSP_RESULT 0x000110e8
#define APR_RSP_ACCEPTED 0x000100be
struct apr_hdr {
	uint16_t hdr_field;
	uint16_t pkt_size;
	uint8_t src_svc, src_domain;
	uint16_t src_port;
	uint8_t dest_svc, dest_domain;
	uint16_t dest_port;
	uint32_t token, opcode;
} __packed;
struct aprv2_ibasic_rsp_result_t {
	uint32_t opcode, status;
};
struct apr_pkt { struct apr_hdr hdr; uint8_t payload[]; };
struct apr_resp_pkt {
	struct apr_hdr hdr;
	void *payload;
	int payload_size;
};
#endif

struct device { struct device *parent; };
struct packet_router {int id;};
struct apr_device {
	unsigned short domain_id, svc_id;
	struct {int id;struct packet_router *pr;} svc;
	struct device dev;
};
