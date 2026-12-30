# Lab only: explicitly inherit AFTER the existing Flame chre settings.
# The unmodified PixelOS chre_daemon_msm module selects the named DSP shared
# library at link time. No effect on vendor.sensors, system/framework or APKs.
$(call soong_config_set,chre,chre_daemon_dsp_library,//vendor/flame/experimental/oslo_sdsprpc:libflame_chre_sdsp)
PRODUCT_SOONG_NAMESPACES += vendor/flame/experimental/oslo_sdsprpc
# Build only. Service definition below is intentionally NOT copied/activated.
PRODUCT_PACKAGES += flame_sscrpcd
