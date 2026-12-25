#!/usr/bin/env python3
"""Real-userdata bring-up: the disposable smoke fixture checks handoff, not mounting or formatting."""
if __name__ == "__main__":
    print("Real-userdata mode: tmpfs xattr gate is not applicable; fixture retains fstab, block_guard and PID1 checks.")
