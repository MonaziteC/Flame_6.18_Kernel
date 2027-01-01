# F25 R14 — host and RAM overlay packaging
Target: Pixel 4 (flame), original F25 R13 kernel and installed R13 vendor_b. Offline reproducible packaging; no device commands or device results in this repository. Keep the known R13 kit and all private test inputs locally. No raw images, proprietary assets, ROM dumps, or device logs are distributed by this source tree.

1. Use Python 3.11+ (hashlib.file_digest). The stock repack parser and two independent R13 ABI/BTF auditors are mandatory source inputs, verified by embedded SHA pins. Keep the original R13 Kbuild output and 99 in-tree, 8 external early, 1 manual gate module.
2. Assemble the R14 Venus and read-only Airbrush sources and compare independent digests in review-r13-host.json. Provide a PowerShell Core executable for offline parser/negative tests (target user runs Windows PowerShell).
3. Use new destinations for every output; packers refuse to overwrite.

```sh
python3 -B seal_hosts.py verify-base "$R13_ZIP"
python3 -B peer_check.py "$R13_ZIP" "$VENUS_STAGE" "$AIRBRUSH_STAGE" "$PWSH"
python3 -B seal_hosts.py addon "$R13_ZIP" --venus "$VENUS_STAGE" --airbrush "$AIRBRUSH_STAGE" --review review-r13-host.json --output "$HOST_ZIP"
python3 -B repack_touch.py "$R13_ZIP" "$STOCK_REPACK" "$REVIEW_TOOLS" "$R13_OUT" "$EARLY" "$LATE" \
  --libbpf "$LIBBPF" --candidate "$REVIEWED_FTM5_KO" --sha 7bfabf03b2fb859502eee85d69ba88b3688bcbb5b1dde29b3c84bb7707f83156 --dest "$NEW_RAM_DIR"
python3 -B seal_ram.py "$R13_ZIP" "$NEW_RAM_DIR/evidence.json" "$NEW_RAM_DIR/2-ram.img" "$RAM_ZIP" \
  --audit-sha da06a9a49e7d58b97f217c4de49e02644d63af80f49e9ece4403563d31f9a8de
python3 -B combine.py "$R13_ZIP" "$RAM_ZIP" "$HOST_ZIP" "$PWSH" "$FINAL_ZIP"
```

Native child argument regression (development only): native_argv_fixture.ps1 takes -Kit and -Fixture. Provide four separate, authorized, already-filtered input files in a fresh temporary fixture folder: wake (awake dumpsys line), keyguard (inputRestricted=false), before/after (real suspend_counters key=value output, after contains a failure increase). These private records are not committed. The check does not use a phone, launch a decoder or generate a hardware pass.

Final overlay: 24,025,418 bytes, aa6904d6b8fdaa432dd104c27a3daaa4f9f6ab40093b4d014aa12396af2f6e65, 19 new entries; no R13 filename replaced. RAM a7b37db0e4e8362c559b83537962e9e798e8218de221ef32a13f86d9b989d9ba; CRC and BTF gates cover all 108 modules, 5,837 actual CRCs. Only the drivers/ftm5.ko CPIO record differs; actual hardware PM, decoder and Airbrush identity remain to be tested. Never infer physical success from a package hash or static host test.
