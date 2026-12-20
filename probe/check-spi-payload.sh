#!/usr/bin/env bash
# Check the packaged SPI provider chain; does not select the controller's mode.
set -euo pipefail
dtb=${1:?V18 DTB path required}
drivers=${2:?ramdisk driver directory required}
export LC_ALL=C
die() { printf 'V18 SPI payload: %s\n' "$*" >&2; exit 1; }
get() { fdtget -t "$1" "$dtb" "$2" "$3"; }
active() {
    fdtget -p "$dtb" "$1" >/dev/null || die "missing node $1"
    case "$(fdtget -t s -d okay "$dtb" "$1" status)" in
      ok|okay) ;;
      *) die "disabled node $1" ;;
    esac
}

wrapper=/soc@0/geniqup@8c0000
spi=$wrapper/spi@898000
peripheral=$spi/citadel@0
dma=/soc@0/dma-controller@800000
for node in "$wrapper" "$spi" "$peripheral" "$dma"; do active "$node"; done
[[ $(get s "$wrapper" compatible) == qcom,geni-se-qup ]] || die 'unexpected QUP wrapper'
[[ $(get s "$spi" compatible) == qcom,geni-spi ]] || die 'unexpected SPI controller'
[[ $(get s "$peripheral" compatible) == google,citadel && $(get x "$peripheral" reg) == 0 ]] || die 'missing SPI chip-select 0 binding'
[[ $(get s "$dma" compatible) == 'qcom,sm8150-gpi-dma qcom,sdm845-gpi-dma' ]] || die 'unexpected GPI DMA provider'
[[ $(get x "$dma" '#dma-cells') == 3 ]] || die 'unexpected GPI DMA specifier width'
provider=$(get x "$dma" phandle)
[[ $(get s "$spi" dma-names) == 'tx rx' && $(get x "$spi" dmas) == "$provider 0 6 1 $provider 1 6 1" ]] || die 'SE6 TX/RX not bound to GPI DMA0'

module() {
    local path=$drivers/$1.ko header info
    [[ -s $path ]] || die "missing module $1"
    header=$(readelf -h "$path") || die "invalid module $1"
    [[ $header =~ Machine:[[:space:]]*AArch64 && $header =~ Type:[[:space:]]*REL ]] || die "$1 is not an Arm64 kernel module"
    info=$(readelf -p .modinfo "$path" | sed -nE 's/^[[:space:]]*\[[[:space:]]*[[:xdigit:]]+\][[:space:]]*//p') || die "cannot read module metadata for $1"
    grep -Fx "name=$2" <<<"$info" >/dev/null && grep -Fx "alias=of:N*T*C$3" <<<"$info" >/dev/null || die "wrong module or incompatible modalias: $1"
}
if [[ ${FLAME_SECURITY_BUILTIN:-0} = 1 ]]; then
    for ko in gpi spi-geni-qcom citadel-spi; do test ! -e "$drivers/$ko.ko"; done
    cmp "$dtb" artifacts/engineering.dtb
    cmp kernel/artifacts/Image artifacts/Image
    grep -Fx CONFIG_QCOM_GPI_DMA=y artifacts/flame.config
    grep -Fx CONFIG_SPI_QCOM_GENI=y artifacts/flame.config
    grep -E ' [Tt] citadel_probe$' artifacts/linked.txt
    grep -E ' [Tt] qseecom_probe$' artifacts/linked.txt
    grep -E ' [Tt] flame_ion_register$' artifacts/linked.txt
    echo 'Flame SPI and security drivers are built into the matched kernel'
    exit 0
fi
module gpi gpi qcom,sm8150-gpi-dma
module spi-geni-qcom spi_geni_qcom qcom,geni-spi
module citadel-spi citadel_spi google,citadel
printf 'V18 SPI payload: SE6 wiring and all three Arm64 modules verified\n'
