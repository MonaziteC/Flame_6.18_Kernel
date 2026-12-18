# Opt-in include only for a separate Android 17 Flame engineering product.
# Include after replacing the stock graphics stanza rather than alongside it.
# Requires the pinned patches in this directory and the V18 simpledrm ABGR fix.
$(call soong_config_set,minigbm,platform,msm)

PRODUCT_PACKAGES += \
    com.android.hardware.graphics.composer.drm_hwcomposer \
    android.hardware.graphics.allocator-service.minigbm \
    mapper.minigbm

# Free the GPU renderer and scanout from assumptions about the DRM card minor.
# The minigbm MSM backend tries DRM render nodes first; KMS goes to simpledrm.
# Hardware Mesa EGL and matching product manifests are configured separately.
PRODUCT_VENDOR_PROPERTIES += \
    vendor.hwc.drm.device=driver:simpledrm \
    vendor.minigbm.debug=nocompression \
    ro.hardware.gralloc=minigbm
