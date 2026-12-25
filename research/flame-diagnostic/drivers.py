# SPDX-License-Identifier: GPL-2.0-only
# Isolated diagnostic build. Preserve all return values and policy checks.
from pathlib import Path
import re
root=Path('phone-src/drivers')
for index,(path,prefix) in enumerate([
 ('misc/flame_security/qseecom/qseecom.c','qseecom'),
 ('misc/flame_security/citadel-spi.c','citadel'),
 ('gpu/drm/drm_ioctl.c','drm'),
 ('gpu/drm/drm_file.c','drm'), ('scsi/sg.c','sg')]):
    p=root/path
    s=p.read_text()
    if index in (0, 1):
        s=s.replace('#include <linux/', '#include <linux/delay.h>\n#include <linux/timekeeping.h>\n#include <linux/', 1)
    for op in (['open','ioctl'] if index in (0,1,4) else [['ioctl'],['open']][index-2]):
        name=prefix+'_'+op
        m=re.search(r'(?m)^(?:static\s+)?(?:long|int)\s+'+name+r'\s*\([^;{}]*\)\s*\{',s)
        assert m,name
        end=s.index('\n}',m.end())+2
        sig=m.group()[:-1]
        args='inode, file' if op=='open' else 'file, cmd, arg'
        params='struct inode *inode, struct file *file' if op=='open' else 'struct file *file, unsigned int cmd, unsigned long arg'
        signature=sig[:sig.index('(')]+'('+params+')'
        inner='static '+s[m.start():end].removeprefix('static ').replace(name+'(',name+'_v20_impl(',1)
        key=(7 if index==4 else min(index,2)*2)+int(op=='ioctl')
        # SG_IO and SG_GET_KEEP_ORPHAN are Linux SCSI uapi; 0x5388 is
        # the Android UFS vendor query command. Observe its identity only.
        # Do not read arg, issue a command, or publish unrecognised cmd values.
        number='0U' if op=='open' else '(unsigned int)_IOC_NR(cmd)'
        if key==8:
            number='((cmd == SG_IO || cmd == SG_GET_KEEP_ORPHAN || cmd == 0x5388U) ? cmd : 0U)'
        err_cond='result < 0'
        extra_err=''
        if key==1:
            err_cond='result < 0 && !(_IOC_NR(cmd) == 15 && result == -EEXIST)'
            extra_err='\n        if (result < 0)\n            pr_err("QSEECOM: ioctl nr=%u rc=%ld\\n", (unsigned int)_IOC_NR(cmd), result);'
        pre_trace=''
        post_trace=''
        if key in (1, 3):
            pre_trace=(
                '\n    static atomic_t late_pre = ATOMIC_INIT(0);'
                '\n    bool traced = false;'
                '\n    if (ktime_get_seconds() >= 150 && atomic_inc_return(&late_pre) <= 32) {'
                '\n        traced = true;'
                f'\n        pr_emerg("V18 PRE key={key} pid=%d comm=%.16s nr=%u\\n",'
                '\n                 current->pid, current->comm, (unsigned int)_IOC_NR(cmd));'
                '\n        msleep(250);'
                '\n    }'
            )
            post_trace=(
                '\n    if (traced)'
                f'\n        pr_emerg("V18 POST key={key} pid=%d nr=%u rc=%ld\\n",'
                '\n                 current->pid, (unsigned int)_IOC_NR(cmd), result);'
            )
        body='''
%s
{
    static atomic_t seen = ATOMIC_INIT(0);
    static atomic_t errors = ATOMIC_INIT(0);%s
    long result = %s_v20_impl(%s);%s
    if (%d && !strcmp(current->comm,"flame-kms"))
        return result;
    if (((%s) && atomic_inc_return(&errors) <= 32) ||
        (result >= 0 && atomic_inc_return(&seen) <= 2)) {
        pr_info("FL20DEV %d %%u %%u\\n", %s,
                result < 0 && result >= -4095 ? (unsigned int)-result : 0U);%s
    }
    return result;
}
'''%(signature,pre_trace,name,args,post_trace,int(key in (4,5)),err_cond,key,number,extra_err)
        s=s[:m.start()]+inner+'\n'+body+s[end:]
    p.write_text(s)

# V21: retain the pinned QSEE pools. Only the ordinary, single-bit
# downstream SYSTEM heap is delegated to the native DMA heap.
p=root/'misc/flame_security/flame-ion.c'
s=p.read_text()
def change(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
change('#include <linux/mm.h>', '''#include <linux/mm.h>
#include <linux/dma-heap.h>
#include <uapi/linux/dma-heap.h>
#include <linux/security.h>
#include <linux/device.h>''')
change('{ "qsecom_ta", 4, 19, {} }','{ "qsecom_ta", 4, 19, {} }, { "system", 0, 25, {} }')
sig='static struct dma_buf *allocate(const struct flame_allocation *req)'
change(sig,r'''static struct dma_buf *flame_system_alloc(const struct flame_allocation *req)
{
    struct dma_heap *heap;
    struct file *file;
    struct dma_buf *buf;
    int rc;
    if (!req->len || req->len > SZ_64M || req->flags > 1)
        return ERR_PTR(-EINVAL);
    heap = dma_heap_find(req->flags ? "system" : "system-uncached");
    if (IS_ERR_OR_NULL(heap))
        return ERR_PTR(-ENODEV);
    file = filp_open(req->flags ? "/dev/dma_heap/system" :
                     "/dev/dma_heap/system-uncached", O_RDONLY|O_NOFOLLOW|O_NONBLOCK, 0);
    if (IS_ERR(file)) {
        buf = ERR_CAST(file);
        goto done;
    }
    rc = -ENODEV;
    if (S_ISCHR(file_inode(file)->i_mode) &&
        file_inode(file)->i_rdev == dma_heap_get_dev(heap)->devt)
        rc = security_file_ioctl(file, DMA_HEAP_IOCTL_ALLOC, 0);
    buf = rc ? ERR_PTR(rc) : dma_heap_buffer_alloc(heap, req->len, O_RDWR|O_CLOEXEC, 0);
    fput(file);
done:
    dma_heap_put(heap);
    return buf;
}
''' +sig)
change('    if (!flame_request_ok(req->mask, req->flags, req->len))',r'''    if (req->mask == BIT(25)) {
        static atomic_t samples = ATOMIC_INIT(0);
        buf = flame_system_alloc(req);
        if (atomic_inc_return(&samples) <= 16)
            pr_info("FL20DEV 6 25 %u\n", IS_ERR(buf) ? (unsigned int)-PTR_ERR(buf) : 0U);
        return buf;
    }
    if (!flame_request_ok(req->mask, req->flags, req->len))''')
# Diagnostic RAM boot runs against unmodified stock /vendor libion.so, which
# opens /dev/ion O_RDONLY. Keep SELinux open/read/ioctl and DAC enforcement
# intact while permitting read-only descriptors to issue ION_IOC_ALLOC.
change('''        if (!(file->f_mode & FMODE_WRITE))
            return -EACCES;''', '''        if (!(file->f_mode & (FMODE_READ | FMODE_WRITE)))
            return -EACCES;''')
change('''        if (IS_ERR(buf))
            return PTR_ERR(buf);''', r'''        if (IS_ERR(buf)) {
            static atomic_t ion_errs = ATOMIC_INIT(0);
            if (atomic_inc_return(&ion_errs) <= 16)
                pr_err("FLAME-ION: alloc failed mask=0x%x flags=0x%x len=%llu rc=%ld\n",
                       (unsigned int)req.mask, (unsigned int)req.flags,
                       (unsigned long long)req.len, PTR_ERR(buf));
            return PTR_ERR(buf);
        }''')
p.write_text(s)
p=root/'misc/flame_security/qseecom/qseecom.c'
s=p.read_text()
a=s.index('static int qseecom_probe(')
b=s.index('exit_deinit_bus:',a)
z=s[a:b]
for i,name in enumerate(['flame_board_ready','qseecom_init_control','qseecom_init_dev','qseecom_parse_dt','qseecom_retrieve_ce_data','qseecom_init_clk','qseecom_init_bus','qseecom_send_app_region','qseecom_create_kthreads','qseecom_create_device','flame_ion_register'],1):
    pattern=r'rc = '+name+r'\([^;]*\);'
    z,n=re.subn(pattern,lambda m:m.group()+f'\n    pr_info("FL21PROBE {i} %u\\n", rc < 0 ? (unsigned int)-rc : 0U);',z)
    assert n==1,name
z=z.replace('if (IS_ERR(flame_pool))',r'''if (IS_ERR(flame_pool))
        pr_info("FL21PROBE 12 %u\n", (unsigned int)-PTR_ERR(flame_pool));
    if (IS_ERR(flame_pool))''')
p.write_text(s[:a]+z+s[b:])

from display_trace import patch_file
patch_file('phone-src/drivers/gpu/drm/drm_ioctl.c','drm')
p=root/'gpu/drm/drm_ioctl.c'
s=p.read_text()
marker='flame_display_note(dev, ioctl->cmd, kdata, retcode);'
assert s.count(marker)==1
p.write_text(s.replace(marker,'if (strcmp(current->comm, "flame-kms"))\n\t\t'+marker))

p=root/'ufs/core/ufshcd.c'
s=p.read_text()
anchor='static const struct scsi_host_template ufshcd_driver_template = {'
assert s.count(anchor)==1 and '.ioctl\t' not in s[s.index(anchor):].split('};',1)[0]
p.write_text(s.replace(anchor,Path(__file__).with_name('ufs-read.h').read_text()+'\n'+anchor+'''
    .ioctl = flame_ufs_ioctl,
#ifdef CONFIG_COMPAT
    .compat_ioctl = flame_ufs_ioctl,
#endif'''))

# Observe only fixed startup endpoints for the vendor daemon. No strings,
# file descriptors, data, or arbitrary path hashes are logged.
p=Path('phone-src/fs/open.c')
s=p.read_text()
pos=s.index('static int do_sys_openat2(')
end=s.index('putname(tmp);',pos)
assert 'do_filp_open(dfd, tmp, &op)' in s[pos:end]
s=s[:end]+r'''if (unlikely((!strncmp(tmp->name, "/dev/", 5) || !strcmp(current->comm, "qseecomd")) &&
                 ktime_get_seconds() < 180 && strcmp(current->comm,"flame-kms"))) {
        static const char *const names[] = {
            "/dev/block/bootdevice/by-name/ssd",
            "/dev/block/platform/msm_sdcc.1/by-name/ssd",
            "/dev/disk/by-partlabel/ssd",
            "/dev/qseecom", "/dev/ion", "/sys/power/wake_lock",
            "/system/etc/rpmb_sec_parti.cfg", "/dev/block/bootdevice",
            "/vendor/lib64/librpmb.so", "/vendor/lib64/libssd.so",
            "/vendor/lib64/libdrmfs.so", "/vendor/lib64/libdrmtime.so",
            "/dev/dri/card0", "/dev/dri/renderD128", "/dev/kgsl-3d0",
            "/dev/dma_heap/system", "/dev/dma_heap/system-uncached"
        };
        static atomic_t count[ARRAY_SIZE(names)][2];
        unsigned int i;
        for (i=!strcmp(current->comm,"qseecomd") ? 0 : 12; i<ARRAY_SIZE(names); i++) {
            if (strcmp(tmp->name, names[i]))
                continue;
            if (atomic_inc_return(&count[i][fd<0]) <= 3) {
                if (i == 0 || i == 5)
                    pr_info("FL27MODE %u %u\n",i, (unsigned int)(op.open_flag & O_ACCMODE));
                pr_info("FL25OP %u %u\n", i, fd<0 ? (unsigned int)-fd : 0U);
            }
            break;
        }
    }
    '''+s[end:]
p.write_text(s)

# Attribute denied inode access by stage and file type. No path, UID,
# credentials or security contexts leave the kernel. Keep the exact rc.
p=Path('phone-src/fs/namei.c')
s=p.read_text()
start=s.index('int inode_permission(')
end=s.index('EXPORT_SYMBOL(inode_permission);',start)
part=s[start:end]
helper=r'''static int flame_perm_result(struct inode *inode, int rc, unsigned int stage)
{
    static atomic_t seen[3][4];
    unsigned int type;
    if (likely(rc != -EACCES && rc != -EPERM))
        return rc;
    if (strcmp(current->comm,"qseecomd") || ktime_get_seconds() >= 180)
        return rc;
    type = S_ISBLK(inode->i_mode) ? 0 : S_ISCHR(inode->i_mode) ? 1 :
           S_ISDIR(inode->i_mode) ? 2 : 3;
    if (atomic_inc_return(&seen[stage][type]) <= 2)
        pr_info("FL28PERM %u %u\n", stage, type);
    return rc;
}
'''
for i,fn in enumerate(['do_inode_permission(idmap, inode, mask)','devcgroup_inode_permission(inode, mask)']):
    anchor='retval = '+fn+';'
    assert part.count(anchor)==1
    part=part.replace(anchor,'retval = flame_perm_result(inode, '+fn+', '+str(i)+');')
anchor='return security_inode_permission(inode, mask);'
assert part.count(anchor)==1
part=part.replace(anchor,'return flame_perm_result(inode, security_inode_permission(inode, mask), 2);')
doc=s.rfind('/**',0,start)
assert 0 < start-doc < 2000
p.write_text(s[:doc]+helper+s[doc:start]+part+s[end:])

# Floral's shipped ueventd and file_contexts use /platform/soc/ for the
# real UFS controller. Give the top-level OF platform bus its board name
# at registration, before any of its children are enumerated.
p=root/'of/platform.c'
s=p.read_text()
start=s.index('struct platform_device *of_device_alloc(')
end=s.index('EXPORT_SYMBOL(of_device_alloc);',start)
body=s[start:end]
marker='if (bus_id)'
assert body.count(marker)==1
body=body.replace(marker,'''if (!bus_id && np->parent && !np->parent->parent &&
	    of_node_name_eq(np, "soc") &&
	    of_machine_is_compatible("google,floral-sm8150"))
		bus_id = "soc";

	'''+marker)
p.write_text(s[:start]+body+s[end:])
