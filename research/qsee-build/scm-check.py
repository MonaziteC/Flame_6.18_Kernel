#!/usr/bin/env python3
# Compile-only link experiment on private copies of the pinned ACK sources.
from pathlib import Path
p = Path("scm-check/qcom_scm-smc.c")
s = p.read_text()
i = s.index("int __scm_smc_call(")
sig = s[i:s.index("\n{", i)]
assert s.count("bool atomic)") == 2
s = s.replace("int __scm_smc_call(", "static int flame_smc_policy(")
s = s.replace("bool atomic)", "bool atomic, bool retry_busy)")
s = s.replace("if (res->a0 == QCOM_SCM_V2_EBUSY) {",
              "if (!retry_busy)\n\t\t\tbreak;\n\t\tif (res->a0 == QCOM_SCM_V2_EBUSY) {")
assert "if (!retry_busy)" in s
s = s.replace("&smc_res, atomic);", "&smc_res, atomic, retry_busy);")
s += "\n" + sig + """
{
    return flame_smc_policy(dev, desc, qcom_convention, res, atomic, true);
}
"""
# Same translation unit for the internal policy helper. No new exported symbols.
s += """
#include "qseecom_scm.h"
int flame_call_once(struct device *, const struct qcom_scm_desc *, struct qcom_scm_res *);
int flame_call_once(struct device *dev, const struct qcom_scm_desc *desc,
                    struct qcom_scm_res *res)
{
    return flame_smc_policy(dev, desc, qcom_scm_convention, res, false, false);
}
"""
p.write_text(s)
p = Path("scm-check/qcom_scm.c")
s = p.read_text()
assert "static int qcom_scm_qseecom_call(" in s
# Compare the actual downstream C ABI without adding an export to ACK.
vendor = Path("scm-check/downstream.c").read_text()
i = vendor.index("int qcom_scm_qseecom_call(")
body = vendor[i:vendor.index("EXPORT_SYMBOL_GPL(qcom_scm_qseecom_call)", i)]
body = body.replace("struct qcom_scm_res res;", """struct qcom_scm_res res = {};

    if (!dev)
        return -ENODEV;
    if (__get_convention() != SMC_CONVENTION_ARM_64)
        return -EOPNOTSUPP;
    if ((desc->arginfo & 0xf) > ARRAY_SIZE(_desc.args))
        return -EINVAL;""")
body = body.replace("qcom_scm_call_noretry(", "flame_call_once(")
assert 'flame_call_once(' in body and 'if (!dev)' in body
s += """
#include "qseecom_scm.h"
int flame_call_once(struct device *, const struct qcom_scm_desc *, struct qcom_scm_res *);
""" + body.expandtabs(4)
p.write_text(s)
