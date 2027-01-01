/* SPDX-License-Identifier: BSD-3-Clause */
#pragma once
#include <v4l2_codec2/components/ComponentStore.h>
namespace android::flame_encoder {
// No modification of existing R15 decoder/store: caller must explicitly use
// one of these in a separately reviewed, immutable boot-time registration.
void appendApprovedPublicEncoders(ComponentStore::Builder&);
void appendNativeQualifiedPrivateEncoders(ComponentStore::Builder&);
}
