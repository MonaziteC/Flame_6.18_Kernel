# R11 Camera2 processed proof retarget, source only

No final R11 kernel pin supplied yet. Do not build/install/launch the app now.
After root announces final exact kernel release (read from new output's
include/config/kernel.release and verify final Image release), run:

```
python3 retarget.py --kernel-release-file /verified/newout/include/config/kernel.release --out /new/isolated/R11-camera-source
cd /new/isolated/R11-camera-source
sha256sum -c SOURCE-SHA256SUMS
./build-offline.sh OFFICIAL_SDK_DEPS_DIR PINNED_R8_JAR NEW_OUTPUT_DIR
```

Generator pins the original reviewed R10 source and manifest, requires a literal
ASCII R11 kernel release <=64 bytes and new output, updates only versionCode 2,
versionName 0.2-r11-review and exact expected kernel in application (plus README).
Unchanged Camera2 behavior, YUV acceptance, standard CAMERA consent, package
org.flame.yuvprobe, FlameYuvProof tag and output strings. It does not accept
wildcard kernel IDs or change camera/HAL/RAW/codec behavior. Root should provide
APK exact SHA256 + certificate digest + bytes and validate the final signed
APK before user-approved normal install; no automatic install/launch. An old
R10 test APK cannot replace the R11 package with a different ephemeral signer
without manual uninstall, which is acceptable only if user explicitly chooses;
R10 probe was not shipped. No APK exists from this retarget yet.

One run after native decoder operation is complete and stable, on same boot.
Host verifies exact installed APK, actual package/kernel/digests and stable
process identities. User opens test app manually, taps once and consents, moves
textured object slowly. Log requires one actual BEGIN exact kernel, real
YUV_REAL_FRAME_EVIDENCE_PASS and YUV_CLEANUP_COMPLETE followed by exactly one
YUV_PROOF_PASS cleanup=complete with required real pairs/span/texture/variation;
no stale earlier log, no timeout/UNPROVEN. Preserve CameraService/HAL scoped
logs independent of GCam; no GCam/encoder/RAW success claimed. No publish or
include signing keys, user logs or private artifacts in source repository.
