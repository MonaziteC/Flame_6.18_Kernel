// SPDX-License-Identifier: LGPL-2.1-or-later
#ifndef FLAME_MAPPER5_BRIDGE_H
#define FLAME_MAPPER5_BRIDGE_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
struct native_handle;
struct FlameMapperToken;
struct FlameMapperCpuLayout {
    uint8_t *plane[2];
    uint64_t length[2], stride[2];
    uint32_t width, height, kind, chroma_order;
};
enum { FLAME_MAPPER_NV = 1, FLAME_MAPPER_BLOB = 2 };
enum { FLAME_MAPPER_NV12 = 0, FLAME_MAPPER_NV21 = 1 };
/* Caller has waited on and closed the acquire fence. All output is CPU-write
 * only, non-protected linear memory. Lock success transfers ownership of an
 * opaque token; the raw handle itself remains caller-owned. If the mapper
 * successfully locked before discovering an unusable pointer, lock returns
 * a negative error with an empty layout but **non-null token**. Caller MUST
 * unlock that token and return the actual release fence even on error. */
int flame_mapper5_lock(const struct native_handle *raw, uint32_t width,
                       uint32_t height, uint32_t kind, uint64_t maxBlobBytes,
                       struct FlameMapperToken **token,
                       struct FlameMapperCpuLayout *layout);
/* Always frees the imported handle and token on a non-null token. A returned
 * release fence is owned by the caller and must accompany the result. */
int flame_mapper5_unlock(struct FlameMapperToken *token, int *release_fence);
#ifdef __cplusplus
}
#endif
#endif
