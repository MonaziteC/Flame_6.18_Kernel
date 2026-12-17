# Flame DTB 初验

[开发提交](https://github.com/MonaziteC/Flame_6.18_Kernel/tree/bff9ea7cefd1249303ae42e37442bf3aa1dba783) 使用 ACK 3dd93d5f1d922d5aa97103f2322c46b724c62e17 的 qcom DTS 和头文件，来源与功能限制见 scripts/README.md。

独立 cpp 和 DTC 1.7.2 重复构建得到相同的 105216 字节 DTB，SHA256 为 667b8ec7068c8da721ed36f610ef53448bf6581e4db0f10bc197bdb2dfc3367d。内核自带 dtc 的输出不要求同一散列。

- fdtget 读回 Google Pixel 4、UFS okay、USB peripheral。将这三项分别改成错误机型、disabled、host 的负例均被拒绝。
- /reserved-memory 下 25 个启用的固定 reg 区间无相互重叠。未与引导程序实际布局核对。
- 默认有 23 个 unique_unit_address、2 个 avoid_unnecessary_addr_size 和 1 个 graph_child_address 告警。用 unique_unit_address_if_enabled 复核未见同时启用的同址节点。未做完整 dt-schema 校验。
- 无可刷写镜像。供电、散热、USB、存储、显示及加密均未实机验证。
