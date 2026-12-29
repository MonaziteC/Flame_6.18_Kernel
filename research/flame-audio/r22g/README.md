# V29r8 R22g RAM audio experiment

Apply r22f-to-r22g.patch with patch -p1 on the integrated R22f ACK tree from develop 5bcb39b. Verify sha256sum -c R22g.sha256 in the tree. Run python3 test-defer.py sound/soc/qcom/sm8250.c. This test fails on R22f before the fix and passes on R22g. It mocks the prepare result, not the physical hardware.

A named card without PCM42 or either calibration device was observed before HAL startup. This is consistent with ordinary fallback. The original prepare errno is unknown. Propagate -EPROBE_DEFER before successful child binding so suppliers can arrive without prematurely publishing an ordinary card. Preserve post-bind loop protection and hard-error behavior. No change to DSP response acceptance, calibration, amplifier policy or vendor.

Use the R21 CalFix AutoTone host files with python3 upgrade.py HOST_DIR R22F_MANUAL_OBSERVER_PATH before adding the rebuilt RAM kit. Keep the a8edc03c config digest from this build. The host checks the protected card before installation and service stop, and verifies the reconnected UID even if unroot closes the transport.
R22f host suite passed. PowerShell parse, two synthetic accepted routes, six rejected cases and simulated two-cycle playback passed. Android init fixture only. Physical playback, security services, graphics and desktop on this candidate remain unverified. Internal RAM experiment only.
