#!/usr/bin/env bash
set -euo pipefail
[[ $(fdtget "$1" / model) == "Google Pixel 4" ]]
[[ $(fdtget "$1" /soc@0/ufshc@1d84000 status) == okay ]]
[[ $(fdtget "$1" /soc@0/usb@a6f8800/usb@a600000 dr_mode) == peripheral ]]
sha256sum "$1"

for node in gpu@2c00000 gmu@2c6a000; do
  [[ $(fdtget "$1" "/soc@0/$node" status) == okay ]]
done
[[ $(fdtget "$1" /soc@0/gpu@2c00000/zap-shader firmware-name) == qcom/sm8150/google/flame/a640_zap.mdt ]]
[[ $(fdtget "$1" /soc@0/display-subsystem@ae00000 status) == okay ]]

# QUP2 SE3 UART and WCN3990 power / pinctrl wiring.
bluetooth=/soc@0/geniqup@cc0000/serial@c8c000
[[ $(fdtget "$1" "$bluetooth" status) == okay ]]
[[ $(fdtget "$1" "$bluetooth/bluetooth" compatible) == qcom,wcn3990-bt ]]
[[ $(fdtget "$1" "$bluetooth/bluetooth" status) == okay ]]
for supply in vddio vddxo vddrf vddch0; do
  fdtget -tx "$1" "$bluetooth/bluetooth" "$supply-supply" >/dev/null
done
for node in interconnect@18321000 cpufreq@18323000; do
  [[ $(fdtget -d okay "$1" "/soc@0/$node" status) == okay ]]
done
venus=/soc@0/video-codec@aa00000
[[ $(fdtget "$1" "$venus" status) == disabled ]]
[[ $(fdtget "$1" "$venus" compatible) == qcom,sm8150-venus ]]
[[ $(fdtget "$1" "$venus" firmware-name) == venus.mdt ]]
[[ $(fdtget -tx "$1" "$venus" reg) == '0 aa00000 0 100000' ]]
[[ $(fdtget "$1" "$venus" power-domain-names) == 'venus vcodec0 vcodec1 mx mmcx' ]]
[[ $(fdtget "$1" "$venus/video-decoder" compatible) == venus-decoder ]]
smmu=/soc@0/iommu@15000000
ph=$(fdtget -tx "$1" "$smmu" phandle)
[[ $(fdtget -tx "$1" "$venus" iommus) == "$ph 2300 60 $ph 2304 60 $ph 2301 4 $ph 2303 20" ]]
if fdtget "$1" "$smmu" qcom,skip-init >/dev/null 2>&1; then exit 1; fi
for opp in $(fdtget -l "$1" "$venus/opp-table"); do
  votes=$(fdtget -tx "$1" "$venus/opp-table/$opp" required-opps)
  [[ $(wc -w <<< "$votes") == 2 ]]
done
