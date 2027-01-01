#!/usr/bin/env python3
"""Offline only. Check Airbrush + Venus on the recovered ACK cold build.
Usage: python3 check_cold.py path/to/sm8150-google-flame.dtb
Never writes a deployable image. This is not an R12 release pin.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

import dt_candidate as dt

COLD = "83b55423ae2fc7552d49988fee9c99f1ad170018205d2ef229bd285aa68fd5ce"
CHECK = Path(__file__).resolve().parents[2] / "flame-airbrush/f25-recovery/check-dtb.sh"


def main(path):
    if not __debug__:
        raise SystemExit("Run without Python optimization")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        base = root / "cold.dtb"
        base.write_bytes(path.read_bytes())
        tree = dt.FDT(base)
        if dt.sha(tree.raw) != COLD:
            raise SystemExit("Unknown cold DTB. Review the new base separately.")
        dt.check_layout(tree)
        source, added = dt.emit(tree, "direct")
        overlay = root / "venus.dtbo"
        result = root / "joint.dtb"
        subprocess.run(["dtc", "-q", "-I", "dts", "-O", "dtb", "-o", overlay],
                       input=source.encode(), check=True)
        subprocess.run(["fdtoverlay", "-i", base, "-o", result, overlay], check=True)
        dt.verify(tree, dt.FDT(result), "direct", added)
        subprocess.run(["bash", CHECK, result], check=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
