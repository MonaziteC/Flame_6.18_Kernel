# Future optional identity-only provider lifetime / electrical proof

Status-only is the only R13 release recommendation. This is a technical
design note, not a test command or authorization to activate anything.

## Reachability and electrical gap

The existing built-in recovery PCI driver registers at subsys_initcall,
after the ACK PCI bus's postcore_initcall. Its driver attribute groups are
registered even if no PCI device was claimed; disabled host/PHY/profile
are deliberate preconditions. OF path lookup and named GPIO lookup need
not bind the disabled consumer node. The disabled platform host, however,
does **not** execute the normal device pinctrl default-select path.

Original Google Floral SM8150 source at
`6ef255005ceaae118d35fba8585de7ba1d4d5efb`
(`arch/arm64/boot/dts/qcom/sm8150-floral-airbrush.dtsi`) specifies TLMM29
PON GPIO 2mA/bias-disable, and PM8150L GPIO11 READY normal function, input,
bias-disable, VIN1 (1.8V). Both PON and READY must be inactive initially.
TLMM GPIO102 is camera power, not an Airbrush enable. PERST is distinct
PM8150L GPIO2 active-low; FW PATCH is distinct GPIO1. The identity-only
operation must not enable cold enumeration, PERST release, CLKREQ/refclock,
firmware patch, PCIe/PHY or output rails.

F25 shipping config has DEBUG_FS and DEBUG_FS_ALLOW_ALL, but that does
not prove debugfs is mounted or readable. If already readable, targeted
read-only status offers partial corroboration from ACK
`drivers/pinctrl/qcom/pinctrl-msm.c` and
`drivers/pinctrl/qcom/pinctrl-spmi-gpio.c`:
TLMM GPIO29 debug prints real control and IO register values (output mode
reports the output latch, not measured pad voltage); PMIC GPIO11 debug
reads EN_CTL and RT_STS live but prints direction/function/VIN/bias
from cached driver pad state. The generic PMIC pinconf getter also uses
cached pad state. Neither that debugfs output nor the DT properties alone
establish live physical config. Do not mount debugfs, perform raw
unreviewed register accesses/discovery or broadly dump PMIC regmap registers
that might include read-sensitive state. No automatic GPIO hog.

A separate boot DTB is a possible future identity-only variant if coupled
to a reviewed dedicated driver: keep host/PHY/profile disabled, remove
the old PCI host's manual-ID marker so direct legacy write is rejected,
and add a dedicated identity platform node with **named manual-only**
PON/READY states (no init/default state and no pin changes at probe).
Explicit authorized one-shot entry must first establish actual ownership
and inactive PON; configure only these pins with the reviewed stock
settings, check return and readback as applicable. TLMM pinmux is strict;
normal GPIO request already selects GPIO mux; use config-only state for
its bias/drive to avoid double mux ownership. PMIC input needs the actual
normal function/VIN/bias state; that GPIO provider lacks a set_config
callback, so calling generic gpiod_set_config is not proof of configuration.
Review claim/state ordering and partial rollback explicitly.

The F25 original symvers has pinctrl_get/lookup_state/select_state/put,
fwnode_gpiod_get_index, gpiod_get_value_cansleep, gpiod_direction_output,
i2c_get_adapter_by_fwnode, i2c_new_dummy_device, i2c_smbus_read_byte_data,
platform registration symbols exported. CONFIG_MODULES and MODVERSIONS=y;
OF_OVERLAY is disabled. Thus a separately matched and legitimately signed
module + separate DTB boot might avoid a full kernel rebuild **in
principle**. It is not qualified now; exact final release module CRC,
vermagic, signature enforcement, existing SELinux and physical electrical
sequencing must all be established; no bypass.

## Provider removal and bounded active transaction

The present identity source obtains i2c_get_adapter_by_fwnode through
of_get_i2c_adapter_by_node, creates a dummy client, then puts its adapter
reference before the two accesses. In ACK i2c_del_adapter, clients may
be unregistered during adapter teardown before waiting for adapter device
release completion. A dummy reference/registration or adapter device
reference alone is therefore **not** a proof that provider unbind/removal
cannot race active use. GPIO provider module references and requested
descriptors also do not prove the GPIO device cannot be unbound. This
is particularly relevant because F25 uses an existing external GENI I2C
module. Retaining logical claims on the fault path does not resolve
these provider lifecycle hazards.

A future driver must implement and test an actual bounded active-provider
lease. Candidate design for engineering review:
establish exact provider controller devices through verified OF identities;
take temporary references, serialize against their actual bound-driver
remove path, and revalidate the same provider/adapter/descriptor identities
immediately before an operation. Prove lock ordering against the actual
device core (controller-parent device locks if appropriate), child/dummy
registration and removal, PM callbacks, gpio/pinctrl requests and I2C
transfers using real source and concurrency/fault tests. Reject any
unbound/replaced provider and ambiguous state. Release all bounded device
references and locks after the operation. This is an open design, not an
implemented or verified lock recipe; no blind mutex insertion.

Never hold an adapter device reference or controller/GPIO device locks
indefinitely after uncertain power-down: i2c_del_adapter waits for device
release and permanent ref retention can deadlock unbind. Instead persistent
fault quarantine needs a deliberately reviewed provider-removal/lease design
that rules out unbind/removal for the particular physical experiment.
Module ref alone is not sufficient. Consider only a separate built-in or
leased-provider identity build with fixed DT, explicit non-removable
provider contract and no dynamic removal; verify no regression to normal
camera/audio/GENI functionality, and preserve known working shipping
external GENI baseline. Until these lifecycle and electrical gates close,
keep identity status-only even though the new offline quarantine fixture
has passed.
