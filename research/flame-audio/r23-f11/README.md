# Pixel 4 Flame R23-F11 TERT TDM SD0

Requested V29r8 audio RAM experiment on the F10 overlay at fc4b8e0 and matching F6 vendor. No release acceptance. The versioned patch is for the F10 ACK tree, which differs from the generic develop DTS. Do not stack it twice.

F10 reached first-period WRITE_DONE on all three observed activations (513, 514, 513) without the previous SMMU fault in the filtered record. Both 513 runs reported paired output unmute and 514 reported right-only unmute. Two complete standby retirements were recorded. This establishes neither nonzero samples nor delivery on physical pins. Type 40 RTAC AUDVOL SET failed with -95 on 513. Its effect is unresolved. The second run reached WRITE_DONE without a recorded type 40 failure. No synthetic success, gain changes or protection changes.

The Floral board TERT RX default state explicitly references tert_mi2s_active, tert_mi2s_sd0_active and tert_mi2s_sd1_active. The corresponding SM8150 pinctrl source assigns GPIO133/134 to the clocks, GPIO135 to SD0 and GPIO131 to SD1. F10 omitted GPIO135. Configure it at 8 mA, bias disabled, as the factory SD0 state specifies. GPIO132 remains the amplifier interrupt. F10 already verifies ASP receive width and SDIN enable before unmute.

Reference Git blobs from the android-msm-coral-4.14-android13 source index:
- arch/arm64/boot/dts/google/sm8150-floral-audio.dtsi 0ce92a9465e011103bcbdd98430ea80f419957d0
- arch/arm64/boot/dts/qcom/sm8150-pinctrl.dtsi 0050fb66b0c0d3159740e61a657e5c611c616f0e

Apply f10-to-f11.patch to the F10 ACK kernel tree with git apply, then build qcom/sm8150-google-flame.dtb with the matching arm64 config. Run python3 build-f11.py F10/2-ram.img sm8150-google-flame.dtb F11/2-ram.img with dtc on PATH. Refresh the kit manifest after repacking. Keep the matching loader. F10 kernel log identifiers remain intentional.

Verified the compiled DTB and final ZIP. Only the sound default state's pin list changes in the sorted DTB comparison. Kernel, ramdisk and loader are byte-identical. F8, F9 and F10 host tests passed. QEMU fixture reached CI PID1 HANDOFF OK using the extracted kernel and ramdisk with its own virtual device tree. It cannot verify TLMM, physical sound, security services or desktop. Optional Windows collector adds live pin list, pinmux and selected AudioFlinger evidence where permissions allow. Windows and phone testing remain outstanding.
