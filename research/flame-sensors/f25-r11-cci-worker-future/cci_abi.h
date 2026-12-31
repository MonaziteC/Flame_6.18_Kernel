/* SPDX-License-Identifier: Apache-2.0
 * Minimal ABI declarations for the actual pinned Coral R10 libqmi_cci.so.
 * These are opaque public C functions, not private C++ object reconstruction.
 * The modern Qualcomm public qmi-framework API documents equivalent callback
 * contracts; legacy function names and 20-byte entry are verified on R10.
 */
#pragma once
#include <cstdint>
namespace flame::cci {
struct qmi_client_struct;
struct qmi_idl_service_object;
using Client=qmi_client_struct*;
using Service=qmi_idl_service_object*;
using Transaction=void*;
struct alignas(4) ServiceInfo { uint8_t bytes[20]; };
static_assert(sizeof(ServiceInfo)==20&&alignof(ServiceInfo)==4);
using Indication=void(*)(Client,unsigned,void*,unsigned,void*);
using Response=void(*)(Client,unsigned,void*,unsigned,void*,int);
using Error=void(*)(Client,int,void*);
using Release=void(*)(void*);
extern "C" {
Service SNS_CLIENT_SVC_get_service_object_internal_v01(int32_t,int32_t,int32_t);
int qmi_client_get_service_list(Service,ServiceInfo*,unsigned*,unsigned*);
int qmi_client_init(ServiceInfo*,Service,Indication,void*,void*,Client*);
int qmi_client_register_error_cb(Client,Error,void*);
int qmi_client_send_raw_msg_async(Client,unsigned,void*,unsigned,void*,unsigned,
                                  Response,void*,Transaction*);
int qmi_client_delete_async_txn(Client,Transaction);
int qmi_client_release_async(Client,Release,void*);
}
} // namespace flame::cci
