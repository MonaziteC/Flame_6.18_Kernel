# R9 Windows source-only staging
Do not package or execute this directory. Source Common.ps1 contains the
literal unfinalized SHA anchor. It rejects every path to build, restore, boot
or flash before opening any device tool.

Root only, after independently reviewing the actual final RAM/loader:
1. Copy Common.ps1, Flash.ps1, Boot.ps1, the four CMD wrappers and
   README-WINDOWS.txt into the separate final Flame-R9 staging directory.
2. Put the exact r7-to-r9.delta.bin and r8-to-r9.delta.bin from
   f25-r9-vendor2/result/ in that directory. Put the final reviewed
   1-loader.img and 2-ram.img in its kit/ directory.
3. Record the ACTUAL new kernel release and independently verified final RAM
   SHA and byte size from the boot repack verification. Do not derive trust
   from an unreviewed candidate. Invoke the separate source-only finalizer:

    python3 f25-r9-windows2/finalize_lock.py --package /path/to/final-staging/Flame-R9 --kernel-release '<actual-final-R9-kernel-release>' --ram-sha256 '<verified-final-2-ram.img-SHA256>' --ram-bytes '<exact-final-2-ram.img-byte-size>'

Finalizer rejects incorrect delta and original loader SHA/length, old R7 RAM,
unfinalized release, missing wrappers or lock collisions. Writes ONLY
release-lock.json and replaces the single literal SHA anchor in the staged
Common.ps1. It never modifies source template or boot files. Rehash all final
files in release SHA256SUMS after finalizer, including Windows scripts and
release-lock.json. The template JSON, Python finalizer and this integration
note are source artifacts, not needed on the phone/user Windows package.

The JSON's exact digest is pinned in the staged script, which verifies its
schema, known R7/R8/R9 vendor and delta hashes, original exact loader and
final new RAM. It verifies each immutable artifact via held FileStream
read-only locks. No public signing claim; users trust the complete delivered
archive and root's published/downloaded SHA, not an arbitrary paired file/lock.
No device testing here. No Windows PowerShell runtime is installed in the Linux
research environment; source review and synthetic lock checks do not imply
actual Windows or phone execution. No proprietary inputs, logs or device
serial inventory is shipped by this source directory.
