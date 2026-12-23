# Flame Android GPU checks

This engineering test uses an isolated app surface and its own Vulkan resources. It requires an unlocked, interactive test session on the completed Android product. The source belongs in a separate engineering checkout. Do not include the test in release images.

Build FlameGraphicsTest with Soong. On a lab device run the registered org.flame.gpu/.GpuCheck instrumentation. The expected result includes vk_status=0, gles_verified_frames=12, an A640 GLES renderer, and a final result code of -1. Keep the original run output and build identity for manual review. A timeout, activity start failure, missing result, or any other code blocks the test.

The GLES 3 shader draws alternating primary-color triangles and checks the app surface center and corner through PixelCopy on each frame. The Vulkan probe uses the A640 graphics queue to clear a device-local RGBA image, copy it to host-visible staging memory, check a fence, and compare every channel over 12 submissions. Vulkan errors 1–5 concern device selection, 6–12 resources, 13–16 execution, and 17 data mismatch. This is a transfer test. Vulkan shader draw, swapchain presentation, physical display, input and system compositor stability require additional live validation.

The CI host run uses a separate CPU fixture for transfer semantics. It cannot satisfy either hardware requirement. The device code always requires an integrated A640-class device.
