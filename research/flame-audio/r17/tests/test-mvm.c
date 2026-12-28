// SPDX-License-Identifier: GPL-2.0-only
/* Actual candidate source compiled here. Transport, response, device and
 * PD lifetimes below are synthetic and do not access an actual DSP. */
#include <stdio.h>
#include "flame-q6mvm-version.c"
static struct device_node router_np={.compatible="qcom,apr-v2",.channel="apr_audio_svc",.domain=APR_DOMAIN_ADSP};
static struct device_node mvm_np={.compatible="qcom,q6mvm-version",.pd={"avs/audio","msm/adsp/audio_pd"}};
static struct device_driver router_driver={.name="qcom,apr"};
static int opaque_router;
static struct device router={.of_node=&router_np,.driver=&router_driver,.data=&opaque_router};
static struct apr_device mvm={.dev={.parent=&router,.of_node=&mvm_np,.driver=&flame_q6mvm_version_driver.driver},
    .domain_id=APR_DOMAIN_ADSP,.svc_id=APR_SVC_ADSP_MVM,.service_path="msm/adsp/audio_pd",
    .svc={.id=APR_SVC_ADSP_MVM,.pr=&opaque_router}};
static enum { VALID, OK_ONLY, NACK, BAD_LENGTH, BAD_NUL, BAD_CHAR, INVALID_HEADER, CMD_RESPONSE, BAD_TYPE, BAD_WIRE_HEADER, BAD_WIRE_SIZE, BAD_RESERVED, BAD_VERSION, BAD_BASIC, MAX_VERSION, EMPTY_VERSION, DUPLICATE, REMOVE, PDR_LOST, REPROBE, SEND_FAIL, SHORT_SEND, SEND_FAIL_RACE } mode;
static u32 sent_token, previous_token;
static int sent;
static unsigned int actual_status=ADSP_EUNSUPPORTED;
static const char synthetic_version[]="9.1";
static struct apr_resp_pkt reply(u32 token,u32 opcode,void *payload,int bytes)
{
    return (struct apr_resp_pkt){.hdr={.hdr_field=APR_HDR_FIELD(APR_MSG_TYPE_EVENT,APR_HDR_LEN(APR_HDR_SIZE),APR_PKT_VER),.pkt_size=APR_HDR_SIZE+bytes,.token=token,.opcode=opcode,
        .src_domain=APR_DOMAIN_ADSP,.dest_domain=APR_DOMAIN_APPS,
        .src_svc=APR_SVC_ADSP_MVM,.dest_svc=APR_SVC_ADSP_MVM},.payload=payload,.payload_size=bytes};
}
static void dedicated(u32 token)
{
    struct apr_resp_pkt r=reply(token,FLAME_CVD_RSP,(void*)synthetic_version,sizeof(synthetic_version));
    assert(flame_cvd_callback(&mvm,&r)==0);
}
int apr_send_pkt(struct apr_device *a,struct apr_pkt *pkt)
{
    assert(a==&mvm&&router.held&&mvm.dev.held);
    assert(pkt->hdr.pkt_size==20&&pkt->hdr.opcode==FLAME_CVD_GET&&
        pkt->hdr.hdr_field==APR_SEQ_CMD_HDR_FIELD&&!pkt->hdr.src_port&&!pkt->hdr.dest_port);
    assert(pkt->hdr.token>previous_token&&pkt->hdr.token);
    sent_token=pkt->hdr.token;previous_token=sent_token;sent++;
    if(mode==SEND_FAIL_RACE){dedicated(sent_token);return -EIO;}
    if(mode==SEND_FAIL)return -ENOTCONN;
    if(mode==SHORT_SEND)return 19;
    return 20;
}
unsigned long wait_for_completion_timeout(struct completion *p,unsigned long ticks)
{
    struct apr_resp_pkt r;u32 basic[2]={FLAME_CVD_GET,0};
    char no_nul[3]={'x','y','z'}, bad_char[3]={'v','\001',0};
    char wrong_data[32]={0};
    assert(!router.held&&!mvm.dev.held&&ticks==300);
    if(p->done)return 1;
    switch(mode){
    case VALID:
        /* Generic OK must not complete before the specific response. */
        r=reply(sent_token,APR_BASIC_RSP_RESULT,basic,8);
        assert(flame_cvd_callback(&mvm,&r)==0&&!p->done);
        dedicated(sent_token);break;
    case OK_ONLY:
        r=reply(sent_token,APR_BASIC_RSP_RESULT,basic,8);
        assert(flame_cvd_callback(&mvm,&r)==0&&!p->done);break;
    case NACK:
        basic[1]=actual_status;
        r=reply(sent_token,APR_BASIC_RSP_RESULT,basic,8);
        assert(flame_cvd_callback(&mvm,&r)<0&&p->done);break;
    case CMD_RESPONSE:
        r=reply(sent_token,FLAME_CVD_RSP,(void*)synthetic_version,sizeof(synthetic_version));
        r.hdr.hdr_field=APR_HDR_FIELD(APR_MSG_TYPE_CMD_RSP,APR_HDR_LEN(APR_HDR_SIZE),APR_PKT_VER);
        assert(flame_cvd_callback(&mvm,&r)==0&&p->done);break;
    case BAD_TYPE:
    case BAD_WIRE_HEADER:
    case BAD_WIRE_SIZE:
    case BAD_RESERVED:
    case BAD_VERSION:
        r=reply(sent_token,FLAME_CVD_RSP,(void*)synthetic_version,sizeof(synthetic_version));
        if(mode==BAD_TYPE) r.hdr.hdr_field=APR_SEQ_CMD_HDR_FIELD;
        if(mode==BAD_WIRE_HEADER) r.hdr.hdr_field=APR_HDR_FIELD(APR_MSG_TYPE_EVENT,6,0);
        if(mode==BAD_WIRE_SIZE) --r.hdr.pkt_size;
        if(mode==BAD_RESERVED) r.hdr.hdr_field|=0x8000;
        if(mode==BAD_VERSION) ++r.hdr.hdr_field;
        assert(flame_cvd_callback(&mvm,&r)==-EPROTO&&p->done);break;
    case BAD_BASIC:
        r=reply(sent_token,APR_BASIC_RSP_RESULT,basic,4);
        assert(flame_cvd_callback(&mvm,&r)==-EPROTO&&p->done);break;
    case MAX_VERSION:
        memset(wrong_data,'A',30);wrong_data[30]=0;
        r=reply(sent_token,FLAME_CVD_RSP,wrong_data,31);
        assert(flame_cvd_callback(&mvm,&r)==0&&p->done);break;
    case EMPTY_VERSION:
        r=reply(sent_token,FLAME_CVD_RSP,wrong_data,2);
        assert(flame_cvd_callback(&mvm,&r)==-EPROTO&&p->done);break;
    case DUPLICATE:
        dedicated(sent_token); assert(p->done);
        r=reply(sent_token,FLAME_CVD_RSP,no_nul,3);
        assert(flame_cvd_callback(&mvm,&r)==0&&p->done);break;
    case BAD_LENGTH:
        r=reply(sent_token,FLAME_CVD_RSP,wrong_data,sizeof(wrong_data));
        assert(flame_cvd_callback(&mvm,&r)==-EPROTO&&p->done);break;
    case BAD_NUL:
        r=reply(sent_token,FLAME_CVD_RSP,no_nul,sizeof(no_nul));
        assert(flame_cvd_callback(&mvm,&r)==-EPROTO&&p->done);break;
    case BAD_CHAR:
        r=reply(sent_token,FLAME_CVD_RSP,bad_char,sizeof(bad_char));
        assert(flame_cvd_callback(&mvm,&r)==-EPROTO&&p->done);break;
    case INVALID_HEADER:
        dedicated(sent_token-1); assert(!p->done);
        r=reply(sent_token,FLAME_CVD_RSP,(void*)synthetic_version,sizeof(synthetic_version));
        r.hdr.src_domain=3;assert(flame_cvd_callback(&mvm,&r)==0&&!p->done);
        r.hdr.src_domain=APR_DOMAIN_ADSP;r.hdr.src_svc=4;assert(flame_cvd_callback(&mvm,&r)==0&&!p->done);
        r.hdr.src_svc=APR_SVC_ADSP_MVM;r.hdr.dest_port=1;assert(flame_cvd_callback(&mvm,&r)==0&&!p->done);
        r.hdr.dest_port=0;r.hdr.opcode=0;assert(flame_cvd_callback(&mvm,&r)==0&&!p->done);break;
    case PDR_LOST:
        flame_q6mvm_version_driver.service_lost(&mvm);
        dedicated(sent_token);break;
    case REMOVE:
        flame_cvd_remove(&mvm);
        dedicated(sent_token);break;
    case REPROBE:
        flame_cvd_remove(&mvm);
        assert(flame_cvd_probe(&mvm)==0);
        dedicated(sent_token);break;
    default: assert(false);
    }
    return p->done?1:0;
}
static void empty(const struct flame_cvd_version *v)
{
    const struct flame_cvd_version blank={0};
    assert(!memcmp(v,&blank,sizeof(blank)));
}
static int read_version(struct flame_cvd_version *v)
{
    memset(v,0xff,sizeof(*v));
    return flame_q6mvm_version_read(&mvm,&router,v);
}
int main(void)
{
    struct flame_cvd_version v,first;
    /* Correct binding only. No alternate routing or unverified PD. */
    mvm.domain_id=3;assert(flame_cvd_probe(&mvm)==-ENODEV);mvm.domain_id=APR_DOMAIN_ADSP;
    mvm_np.pd[1]="wrong";assert(flame_cvd_probe(&mvm)==-ENODEV);mvm_np.pd[1]="msm/adsp/audio_pd";
    mvm.svc_id=4;assert(flame_cvd_probe(&mvm)==-ENODEV);mvm.svc_id=APR_SVC_ADSP_MVM;
    assert(flame_cvd_probe(&mvm)==0&&flame_cvd_probe(&mvm)==-EBUSY);
    puts("PASS exact normal MVM/audio-PD binding only");
    mode=VALID;assert(read_version(&first)==0&&first.transaction==sent_token&&
      !strcmp(first.version,synthetic_version)&&!flame_q6mvm_version_current(&mvm,&first));
    mode=VALID;assert(read_version(&v)==0&&v.transaction>first.transaction&&
      flame_q6mvm_version_current(&mvm,&first)==-ESTALE);
    puts("PASS actual header-only request, dedicated response and non-reused ticket");
    mode=OK_ONLY;assert(read_version(&v)==-ETIMEDOUT);empty(&v);
    mode=NACK;actual_status=ADSP_EUNSUPPORTED;assert(read_version(&v)==-EOPNOTSUPP);empty(&v);
    actual_status=ADSP_ENOTREADY;assert(read_version(&v)==-EAGAIN);empty(&v);
    puts("PASS generic success cannot invent a version; real NACK errors retained");
    mode=BAD_LENGTH;assert(read_version(&v)==-EPROTO);empty(&v);
    mode=BAD_NUL;assert(read_version(&v)==-EPROTO);empty(&v);
    mode=BAD_CHAR;assert(read_version(&v)==-EPROTO);empty(&v);
    mode=INVALID_HEADER;assert(read_version(&v)==-ETIMEDOUT);empty(&v);
    puts("PASS bounded NUL-terminated response, unrelated opcode, source/port/token rejected");
    mode=CMD_RESPONSE;assert(read_version(&v)==0&&!strcmp(v.version,synthetic_version));
    mode=MAX_VERSION;assert(read_version(&v)==0&&strlen(v.version)==30);
    mode=EMPTY_VERSION;assert(read_version(&v)==-EPROTO);empty(&v);
    mode=DUPLICATE;assert(read_version(&v)==0&&!strcmp(v.version,synthetic_version));
    for(int i=BAD_TYPE;i<=BAD_BASIC;i++){
      mode=i;assert(read_version(&v)==-EPROTO);empty(&v);
    }
    puts("PASS strict actual response envelope/type/length/version/reserved, maximum string, no empty/default, first terminal wins");
    mode=REMOVE;assert(read_version(&v)==-ENODEV);empty(&v);
    assert(read_version(&v)==-ENODEV);empty(&v);
    assert(flame_cvd_probe(&mvm)==0);
    mode=REPROBE;assert(read_version(&v)==-ENODEV);empty(&v);
    mode=VALID;assert(read_version(&v)==0&&v.binding_epoch>first.binding_epoch&&
        v.transaction>first.transaction&&flame_q6mvm_version_current(&mvm,&first)==-ESTALE);
    puts("PASS PD remove/reprobe wakes old query and invalidates prior generation; no stale cache");
    mode=VALID;router.held=true;
    assert(read_version(&v)==-EAGAIN && router.held);empty(&v);router.held=false;
    mvm.dev.held=true;
    assert(read_version(&v)==-EAGAIN && mvm.dev.held && !router.held);empty(&v);mvm.dev.held=false;
    puts("PASS locked router or MVM returns immediately, no teardown inversion");
    assert(mvm.dev.data==&cvd);
    mode=PDR_LOST;assert(read_version(&v)==-ENODEV);empty(&v);
    assert(read_version(&v)==-ENODEV);empty(&v);
    assert(mvm.dev.data==&cvd);
    flame_cvd_remove(&mvm);assert(!mvm.dev.data);
    assert(flame_cvd_probe(&mvm)==0 && mvm.dev.data==&cvd);
    puts("PASS actual PDR lost notification retires transaction before bus remove");
    mode=SEND_FAIL;assert(read_version(&v)==-ENOTCONN);empty(&v);
    mode=SHORT_SEND;assert(read_version(&v)==-EIO);empty(&v);
    mode=SEND_FAIL_RACE;assert(read_version(&v)==-EIO);empty(&v);
    puts("PASS transport errno, short send, callback racing failed send cannot report success");
    cvd.sequence=U32_MAX; mode=VALID;assert(read_version(&v)==-EOVERFLOW);empty(&v);
    flame_cvd_remove(&mvm);
    assert(!cvd_query_lock.held&&!cvd_state_lock.held&&!mvm.dev.held&&!router.held);
    puts("PASS sequence exhaustion and balanced locks, 10 groups total synthetic only");
    return 0;
}
