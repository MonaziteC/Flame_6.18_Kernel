# Pixel 4 首次完整编译 · 2026-12-18

[develop 9a93caa](https://github.com/MonaziteC/Flame_6.18_Kernel/tree/9a93caab061b802ee0ac5d3103855a2b8e57cce4) · [配置检查](https://github.com/MonaziteC/Flame_6.18_Kernel/actions/runs/50135132918) · [完整编译](https://github.com/MonaziteC/Flame_6.18_Kernel/actions/runs/50138366845)

- Android Common Kernel 3dd93d5f1d922d5aa97103f2322c46b724c62e17，定制 arm64 配置。启用 PINCTRL_MSM 和 PHY_QCOM_QMP 后所有要求内建的选项通过检查。
- Ubuntu 24.04 默认 pahole 1.25 在 BTF 生成时达到 4096 个 per-CPU 变量上限。工作流改用校验过源码的 1.30，保留 BTF，链接成功。
- Image、Image.lz4、109 个模块链接记录、DTB 和配置。DTB SHA256 与独立编译一致，详见 [设备树记录](flame-ack-dtb.md)。Actions 产物 17158106082，80316980 字节，留存 7 天。
- 尚未完成 boot v2 封装、板级供电验证、独立 initramfs 引导、PixelOS 数据解密与图形兼容。不可将这些产物直接刷入分区。
