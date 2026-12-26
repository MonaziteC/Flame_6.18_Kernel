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
