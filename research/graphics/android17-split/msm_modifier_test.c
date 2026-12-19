/* Offline regression: run the exact MSM backend; intercept GEM creation only. */
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <xf86drm.h>
#include <drm_fourcc.h>
#include <msm_drm.h>

#include "drv_helpers.h"
#include "drv_priv.h"

extern const struct backend backend_msm;
static unsigned gem_creates;

int __wrap_drmIoctl(int fd, unsigned long request, void *arg)
{
	struct drm_msm_gem_new *gem = arg;
	assert(fd == 123 && request == DRM_IOCTL_MSM_GEM_NEW);
	assert(gem->flags == (MSM_BO_WC | MSM_BO_SCANOUT));
	assert(gem->size >= 1080U * 2280U * 4U);
	gem->handle = 456;
	++gem_creates;
	return 0;
}

static struct bo fresh(struct driver *drv)
{
	return (struct bo) { .drv = drv, .meta = {
		.width = 1080, .height = 2280,
		.format = DRM_FORMAT_ABGR8888, .num_planes = 1,
	}};
}

static void check(struct driver *drv, const uint64_t *requested, uint32_t n,
		  int expected, uint64_t modifier)
{
	struct bo bo = fresh(drv);
	unsigned before = gem_creates;
	assert(backend_msm.bo_create_with_modifiers(&bo, 1080, 2280, DRM_FORMAT_ABGR8888,
						   requested, n) == expected);
	assert(gem_creates == before + (expected == 0));
	if (!expected) {
		assert(bo.handle.u32 == 456 && bo.meta.format_modifier == modifier);
		assert(bo.meta.strides[0] == 4352);
	}
}

int main(void)
{
	struct driver drv = { .fd = 123, .backend = &backend_msm };
	const uint64_t linear[] = { DRM_FORMAT_MOD_LINEAR };
	const uint64_t compressed[] = { DRM_FORMAT_MOD_QCOM_COMPRESSED };
	const uint64_t both[] = { DRM_FORMAT_MOD_QCOM_COMPRESSED, DRM_FORMAT_MOD_LINEAR };
	const uint64_t invalid[] = { DRM_FORMAT_MOD_INVALID };
	check(&drv, linear, 1, 0, DRM_FORMAT_MOD_LINEAR);
	check(&drv, both, 2, 0, DRM_FORMAT_MOD_LINEAR);
	check(&drv, compressed, 1, -EINVAL, 0);
	check(&drv, invalid, 1, -EINVAL, 0);
	check(&drv, NULL, 0, -EINVAL, 0);
	struct bo bo = fresh(&drv);
	drv.combos = drv_array_init(sizeof(struct combination));
	assert(drv.combos && backend_msm.init(&drv) == 0);
	assert(backend_msm.bo_create(&bo, 1080, 2280, DRM_FORMAT_ABGR8888,
				     BO_USE_RENDERING | BO_USE_SCANOUT) == 0);
	assert(bo.meta.format_modifier == DRM_FORMAT_MOD_LINEAR);
	assert(bo.meta.offsets[0] == 0 && bo.meta.strides[0] == 4352);
	assert(bo.meta.total_size == 10027008);
	drv_array_destroy(drv.combos);
	drv.compression = true;
	check(&drv, compressed, 1, 0, DRM_FORMAT_MOD_QCOM_COMPRESSED);
	check(&drv, both, 2, 0, DRM_FORMAT_MOD_QCOM_COMPRESSED);
	check(&drv, linear, 1, 0, DRM_FORMAT_MOD_LINEAR);
	puts("PASS: 9 exact AOSP MSM allocation checks");
}
