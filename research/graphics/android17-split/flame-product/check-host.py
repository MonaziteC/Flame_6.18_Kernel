#!/usr/bin/env python3
"""Check the actual filesystem used by Soong before downloading source."""
import os, platform, shutil, socket, sys, tempfile
from pathlib import Path
top = Path(sys.argv[1]).resolve(strict=True)
errors = []
if sys.version_info < (3, 10):
    errors.append('Python 3.10 or newer is needed')
if platform.system() != 'Linux' or platform.machine() != 'x86_64':
    errors.append('Android host tools need x86_64 Linux')
for name in ['repo','git','git-lfs','curl','meson','ninja','pkg-config','readelf']:
    if not shutil.which(name):
        errors.append(f'missing host tool: {name}')
try:
    with tempfile.TemporaryDirectory(dir=top) as tmp:
        check = Path(tmp) / 'Upper'
        check.touch()
        if (Path(tmp) / 'upper').exists():
            errors.append('checkout needs a case-sensitive filesystem')
        with socket.socket(socket.AF_UNIX) as listener, socket.socket(socket.AF_UNIX) as peer:
            addr = os.path.join(tmp, 'soong.sock')
            listener.settimeout(3)
            peer.settimeout(3)
            listener.bind(addr)
            listener.listen(1)
            peer.connect(addr)
            with listener.accept()[0] as conn:
                conn.settimeout(3)
                peer.sendall(b'x')
                if conn.recv(1) != b'x':
                    errors.append('local socket round trip failed')
except OSError as e:
    errors.append(f'local workspace or UNIX socket check failed: {e}')
free = shutil.disk_usage(top).free / 2**30
print(f'{free:.1f} GiB free at {top}')
if free < 400 and not (top / '.flame-logs/synced').exists():
    print('Warning: a fresh Android source checkout and build may require about 400 GB.')
if errors:
    raise SystemExit('\n'.join(errors))
