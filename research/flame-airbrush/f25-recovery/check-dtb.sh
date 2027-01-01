#!/bin/bash
set -euo pipefail
dtb=${1:?compiled flame DTB}
pcie=/soc@0/pcie@1c08000
phy=/soc@0/phy@1c0e000
pm=/soc@0/spmi@c440000/pmic@4/gpio@c000
tlmm=/soc@0/pinctrl@3100000
camera=/soc@0/geniqup@ac0000/i2c@a84000/pmic@60
profile=/airbrush-profile
bus=/soc@0/geniqup@cc0000/i2c@c84000
get() { fdtget -t x "$dtb" "$1" "$2"; }
check() { local got; got=$(get "$1" "$2"); [[ $got == "$3" ]] || { echo "Mismatch $1 $2 $got"; exit 1; }; }
[[ $(fdtget "$dtb" "$pm" compatible) == "qcom,pm8150l-gpio qcom,spmi-gpio" ]]
for node in "$pcie" "$phy" "$profile"; do
    [[ $(fdtget "$dtb" "$node" status) == disabled ]]
done
[[ $(fdtget "$dtb" "$bus" status) == okay ]]
check "$pcie" linux,pci-domain 1
smmu=$(get /soc@0/iommu@15000000 phandle)
check "$pcie" iommu-map "0 $smmu 1e00 1 100 $smmu 1e7e 1"
# Any RID mask here must preserve all BDF bits.
if mask=$(get "$pcie" iommu-map-mask 2>/dev/null); then
    [[ $mask == ffff || $mask == ffffffff ]]
fi
check "$pcie" perst-gpios "$(get "$pm" phandle) 2 1"
check "$pcie" ab-ready-gpios "$(get "$pm" phandle) a 0"
check "$pcie" ab-pmic-ready-gpios "$(get "$pm" phandle) b 0"
check "$pcie" ab-fw-patch-gpios "$(get "$pm" phandle) 1 0"
check "$pcie" ab-pon-gpios "$(get "$tlmm" phandle) 1d 0"
check "$camera" enable-gpios "$(get "$tlmm" phandle) 66 0"
check "$pcie" google,abc-profile "$(get "$profile" phandle)"
check "$profile" i2c-bus "$(get "$bus" phandle)"
if get "$profile" google,expected-pmic-id 2>/dev/null || get "$pcie" enable-gpio 2>/dev/null; then exit 1; fi
echo "PASS disabled cold profile, physical GPIO owners and PMIC bus"
