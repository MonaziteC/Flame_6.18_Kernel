# R13 host-only suspend argv correction

The delivered R13 joint test stopped before any Venus gate attempt because
the existing strict Windows argument helper rejects embedded double quotes.
The fixed suspend-counter command uses only fixed shell words and the
fixed, whitespace-free list of counter names. All SYSFS reads, error
checks, manual suspend sequencing, one-boot gates and later hardware
tests remain unchanged. No kernel, vendor, device policy or ABI alteration.

The stage generator reproduces the fixed runner byte-for-byte with the
original R13 inputs and unchanged Common/candidate pins.

- Original test SHA-256: 21ce8cbe631b194e5321e8c6a506d8a9814abf074b6026fffeddd9453d81c9b3
- Fixed test SHA-256: 6b49fa438fe5ad4f4c039a1549d02f33c6fc8c3348580ae1b58d7e419700ff5c

The standalone fixed script can reside alongside the original in the same
R13 kit. The actual PowerShell parser and Windows-style process argument
transport were exercised on Linux with the original and fixed functions:
the original rejects the quoted command; the fixed command round trips and
parses synthetic suspend counters; nonzero SLPI crash counts still reject.
This is a host-only regression test, not new phone-side evidence.
