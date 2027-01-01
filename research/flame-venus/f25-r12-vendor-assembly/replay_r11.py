"""Rebuild a private F25 R11 vendor from the original R4, R5, R7-R11 archives."""
import hashlib
import os
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import zipfile

SIZE = 941215744
FINAL = 'de743d2b6d080799cecf02640bd499903d28e0b7dfa2b6598604eb2786394419'


def replay(folder, target):
    with tempfile.TemporaryDirectory(dir=target.parent) as work:
        tmp = Path(work) / 'vendor'
        for idx in (4, 5, 7, 8, 9, 10, 11):
            source, = folder.glob(f'Flame-F25-R{idx}-*.zip')
            with zipfile.ZipFile(source) as z:
                if idx == 4:
                    name = 'vendor_Flame_R23-F25-Camera-SSC-R4.img'
                    if z.getinfo(name).file_size != SIZE:
                        raise ValueError('wrong base size')
                    with z.open(name) as src, tmp.open('xb') as dst:
                        shutil.copyfileobj(src, dst, 1048576)
                else:
                    name = 'delta.bin' if idx < 9 else f'Flame-R{idx}/r{idx-1}-to-r{idx}.delta.bin'
                    size = z.getinfo(name).file_size
                    if not 0 < size <= SIZE or size % 4100:
                        raise ValueError('invalid delta length')
                    last = -1
                    with z.open(name) as src, tmp.open('r+b') as dst:
                        for _ in range(size // 4100):
                            offset, payload = struct.unpack('<I4096s', src.read(4100))
                            if offset % 4096 or not last < offset <= SIZE - 4096:
                                raise ValueError('invalid delta offset')
                            dst.seek(offset)
                            dst.write(payload)
                            last = offset
                with tmp.open('rb') as f:
                    digest = hashlib.file_digest(f, 'sha256').hexdigest()
                print(f'R{idx}', digest, flush=True)
                if digest.encode() not in b''.join(z.read(i) for i in z.infolist()
                        if i.filename.lower().endswith(('.ps1','.json','.txt','sums'))
                        and i.file_size < 8000000).lower():
                    raise ValueError('digest missing from package')
        if digest != FINAL:
            raise ValueError('R12 input mismatch')
        os.link(tmp, target)


if __name__ == '__main__':
    replay(Path(sys.argv[1]), Path(sys.argv[2]))
