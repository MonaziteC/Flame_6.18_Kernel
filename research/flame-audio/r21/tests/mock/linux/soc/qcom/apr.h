#ifndef TEST_LINUX_APR
#define TEST_LINUX_APR
#include <linux/types.h>
#define APR_HDR_LEN(hdr_len) ((hdr_len)/4)
#define APR_HDR_FIELD(msg_type, hdr_len, ver) (((msg_type & 0x3) << 8) | ((hdr_len & 0xf) << 4) | (ver & 0xf))
#define APR_PKT_VER 0
#define APR_MSG_TYPE_SEQ_CMD 2
#define APR_HDR_SIZE sizeof(struct apr_hdr)
#define APR_SEQ_CMD_HDR_FIELD APR_HDR_FIELD(APR_MSG_TYPE_SEQ_CMD, APR_HDR_LEN(APR_HDR_SIZE), APR_PKT_VER)
struct apr_hdr {
 uint16_t hdr_field, pkt_size;
 uint8_t src_svc, src_domain;
 uint16_t src_port;
 uint8_t dest_svc, dest_domain;
 uint16_t dest_port;
 uint32_t token, opcode;
} __packed;
struct apr_pkt {struct apr_hdr hdr; uint8_t payload[];};
#endif
