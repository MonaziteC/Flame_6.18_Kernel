# SPDX-License-Identifier: GPL-2.0-only
"""Exercise xHCI hotplug while booting the existing flame fixture. Never write the input disk."""
import json
import os
from pathlib import Path
import re
import select
import subprocess as sp
import sys
import tempfile
import time

image, ramdisk, fixture, log = map(Path, sys.argv[1:])
deadline = time.monotonic() + 220

def wait_for(pattern, count=1):
    while time.monotonic() < deadline:
        if len(re.findall(pattern, log.read_text(errors='replace'))) >= count:
            return
        if child.poll() is not None:
            break
        time.sleep(.1)
    raise RuntimeError(f'expected {pattern} x {count}, inspect {log}')

def call(cmd, **kw):
    child.stdin.write((json.dumps({'execute':cmd, 'arguments':kw})+'\n').encode())
    while True:
        if not select.select([child.stdout],[],[],15)[0]:
            raise TimeoutError('monitor timeout')
        line = child.stdout.readline()
        if not line:
            raise RuntimeError('QEMU monitor closed')
        result = json.loads(line)
        if 'error' in result:
            raise RuntimeError(result['error'])
        if 'return' in result:
            return result['return']

with tempfile.TemporaryDirectory() as tmp:
    drive = Path(tmp)/'hotplug.raw'
    with drive.open('wb') as f:
        f.truncate(8*1024*1024)
    cmd = ['qemu-system-aarch64']
    if os.getenv('D'):
        cmd += ['-L', os.environ['D']+'/share/qemu']
    cmd += ['-machine','virt,gic-version=3','-cpu','max','-smp','2','-m','1536',
            '-nodefaults','-nographic','-no-reboot','-serial','file:'+str(log),'-monitor','none','-nic','none',
            '-qmp','stdio','-device','qemu-xhci,id=xhci',
            '-drive',f'if=none,id=disk,file={fixture},format=raw,snapshot=on',
            '-device','usb-storage,bus=xhci.0,port=1,drive=disk',
            '-blockdev',f'driver=raw,node-name=testdisk,read-only=on,file.driver=file,file.filename={drive}',
            '-kernel',str(image),'-initrd',str(ramdisk),'-append',
            'console=ttyAMA0 printk.devkmsg=on rdinit=/init msm.separate_gpu_kms=1 panic=2']
    log.write_bytes(b'')
    child = sp.Popen(cmd, stdout=sp.PIPE, stdin=sp.PIPE, bufsize=0)
    try:
        wait_for(r'\[sda\] Attached SCSI disk')
        assert 'QMP' in json.loads(child.stdout.readline())
        call('qmp_capabilities')
        for i in (1,2):
            call('device_add',driver='usb-storage',id='plug',bus='xhci.0',port='2',drive='testdisk')
            wait_for('usb 2-2: new SuperSpeed USB device', i)
            wait_for(r'\[sd[b-z]\] Attached SCSI disk', i)
            call('device_del',id='plug')
            wait_for('usb 2-2: USB disconnect',i)
        wait_for('V18 CI PID1 HANDOFF OK')
        if child.wait(timeout=90):
            raise RuntimeError('QEMU exit status')
        if re.search('Kernel panic|BUG:|Oops:|WARNING: CPU:', log.read_text(errors='replace')):
            raise RuntimeError('kernel fault')
        print('PASS: fixture PID1, two SuperSpeed disk attachments and two disconnects')
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()
