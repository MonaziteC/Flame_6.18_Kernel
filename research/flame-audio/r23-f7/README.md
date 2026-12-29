# R23 F7 kernel-only candidate (unreleased)

Apply the patch to the exact previously reconstructed R23 F4 kernel integration tree, after all F4 kernel patches. See BUILD-EVIDENCE.json for individual source pre/post hashes. The ordinary ADM 4164-byte table is sent in two complete V6 record batches (148 and 4016 bytes; APR 184 and 4052), with strict independent ACK and quarantine on failure. The factory diagnostic route is unchanged. Stock normal ADM uses mapped OOB data; this candidate is not a claim of stock-identical transport. Actual remote 4052-byte intent availability remains unverified.

Full internal kernel and 97 module build passed (clang 19.1.7), with unchanged DTB, .config and Module.symvers, and all 420 boot module symbol CRCs verified. This is source archival only; no CI or release. F6 vendor remains unchanged. Android 17 volume group recovery is independently under review, so the kernel candidate is not an end-to-end audio fix and should not be shipped alone. No OEM blobs or raw device logs included.

`python3 tests/test-f7.py <integrated-kernel-tree> <authorized-local-F6-vendor-image>` runs host tests only; no device writes.
