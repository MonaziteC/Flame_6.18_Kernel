#!/usr/bin/env bash
set -euo pipefail
[[ $(fdtget "$1" / model) == "Google Pixel 4" ]]
[[ $(fdtget "$1" /soc@0/ufshc@1d84000 status) == okay ]]
[[ $(fdtget "$1" /soc@0/usb@a6f8800/usb@a600000 dr_mode) == peripheral ]]
sha256sum "$1"
