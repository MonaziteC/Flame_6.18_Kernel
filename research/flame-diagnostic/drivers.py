# SPDX-License-Identifier: GPL-2.0-only
# Isolated diagnostic build. Preserve all return values and policy checks.
from pathlib import Path
import re
root=Path('phone-src/drivers')
for index,(path,prefix) in enumerate([
 ('misc/flame_security/qseecom/qseecom.c','qseecom'),
 ('misc/flame_security/citadel-spi.c','citadel'),
 ('gpu/drm/drm_ioctl.c','drm'),
 ('gpu/drm/drm_file.c','drm')]):
    p=root/path
    s=p.read_text()
    for op in (['open','ioctl'] if index<2 else [['ioctl'],['open']][index-2]):
        name=prefix+'_'+op
        m=re.search(r'(?m)^(?:static\s+)?(?:long|int)\s+'+name+r'\s*\([^;{}]*\)\s*\{',s)
        assert m,name
        end=s.index('\n}',m.end())+2
        sig=m.group()[:-1]
        args='inode, file' if op=='open' else 'file, cmd, arg'
        params='struct inode *inode, struct file *file' if op=='open' else 'struct file *file, unsigned int cmd, unsigned long arg'
        signature=sig[:sig.index('(')]+'('+params+')'
        inner='static '+s[m.start():end].removeprefix('static ').replace(name+'(',name+'_v20_impl(',1)
        key=min(index,2)*2+int(op=='ioctl')
        body='''
%s
{
    static atomic_t seen = ATOMIC_INIT(0);
    static atomic_t errors = ATOMIC_INIT(0);
    long result = %s_v20_impl(%s);
    if ((result < 0 && atomic_inc_return(&errors) <= 32) ||
        (result >= 0 && atomic_inc_return(&seen) <= 2))
        pr_info("FL20DEV %d %%u %%u\\n", %s,
                result < 0 && result >= -4095 ? (unsigned int)-result : 0U);
    return result;
}
'''%(signature,name,args,key,'0U' if op=='open' else '(unsigned int)_IOC_NR(cmd)')
        s=s[:m.start()]+inner+'\n'+body+s[end:]
    p.write_text(s)
