# Flame Android GPU checks

This engineering test uses an isolated app surface and its own Vulkan resources. It requires an unlocked, interactive test session on the completed Android product. The source belongs in a separate engineering checkout. Do not include the test in release images.

Stage the shaders and sources using prepare_product.py before building FlameGraphicsTest with Soong. On a lab device run the registered org.flame.gpu/.GpuCheck instrumentation. The expected result includes vk_status=0, ahb_status=0, gles_verified_frames=12, an A640 GLES renderer, and a final result code of -1. Keep the original run output and build identity for manual review. A timeout, activity start failure, missing result, or any other code blocks the test.

The GLES 3 shader draws alternating primary-color triangles and checks the app surface center and corner through PixelCopy on each frame. The Vulkan probe uses a full-screen triangle and a fragment shader that moves a three-color grid through 12 phases. It checks all 49,152 RGBA pixels across 12 fenced submissions. Errors 1–5 concern device selection, 6–12 resources, 13–16 execution, 17 data mismatch and 18–24 pipeline setup.

On the test GLES thread, the Android buffer probe reuses one 127 by 65 RGBA hardware buffer, imports it through EGL, draws a moving boundary and waits for a native fence before checking every pixel with the reported row stride. Status 1–2 indicates context or extension failure, 3–4 allocation or geometry, 5–7 import, 8–11 rendering or synchronization, 12–14 mapping or data. Negative status indicates a timeout or linkage error.

CI executes the Vulkan pipeline on a CPU driver with validation layers. Only Android compilation covers the hardware buffer and app surface paths. None of these tests alone proves KMS import, physical presentation, touch response, protected content support or desktop stability.
