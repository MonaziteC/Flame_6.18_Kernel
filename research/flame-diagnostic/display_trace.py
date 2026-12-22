# SPDX-License-Identifier: GPL-2.0-only
"""Instrument the matched engineering build. No access checks/return values change."""
from pathlib import Path

def one(s, old, new):
    if s.count(old) != 1:
        raise ValueError("unexpected Flame source: " + old)
    return s.replace(old, new, 1)

HEADER = r'''
/* Bounded anonymous markers; no process IDs, buffers, labels or user pointers. */
static void flame_display_note(const struct drm_device *dev, unsigned int cmd,
                               const void *data, int result)
{
    static atomic_t ok[8], fail[8];
    unsigned int slot;
    static atomic_t reports[3][8][2];
    unsigned int driver = !strcmp(dev->driver->name, "simpledrm") ? 0 :
                          !strcmp(dev->driver->name, "msm") ? 1 : 2;
    unsigned int op;
    switch (cmd) {
    case DRM_IOCTL_VERSION: op=0; break;
    case DRM_IOCTL_GET_CAP: op=1; break;
    case DRM_IOCTL_SET_CLIENT_CAP: op=2; break;
    case DRM_IOCTL_SET_MASTER: op=3; break;
    case DRM_IOCTL_MODE_GETRESOURCES: op=4; break;
    case DRM_IOCTL_MODE_GETCONNECTOR: op=5; break;
    case DRM_IOCTL_MODE_ATOMIC: op=6; break;
    default: op=7; break;
    }
    if (!atomic_cmpxchg(&reports[driver][op][result<0],0,1))
        pr_info("FL27DRM %u %u %u\n",driver,op,result<0 ? 1U : 0U);
    if (driver) return;
    switch (cmd) {
    case DRM_IOCTL_MODE_GETRESOURCES: slot = 0; break;
    case DRM_IOCTL_MODE_GETCONNECTOR: slot = 1; break;
    case DRM_IOCTL_PRIME_FD_TO_HANDLE: slot = 2; break;
    case DRM_IOCTL_MODE_ADDFB2: slot = 3; break;
    case DRM_IOCTL_MODE_ATOMIC:
        slot = (((const struct drm_mode_atomic *)data)->flags & DRM_MODE_ATOMIC_TEST_ONLY) ? 4 : 5;
        break;
    case DRM_IOCTL_MODE_SETCRTC: slot = 6; break;
    case DRM_IOCTL_MODE_PAGE_FLIP: slot = 7; break;
    default: return;
    }
    if (result < -4095) return;
    if (!atomic_cmpxchg(result < 0 ? &fail[slot] : &ok[slot], 0, 1))
        pr_info("FLGFX1 %u %u\n", slot, result < 0 ? (unsigned int)-result : 0U);
}
'''
def drm(s):
    # ioctl->cmd identifies the canonical descriptor. kdata is now copied and
    # padded to the canonical size; never fetch the userspace argument again.
    mark = '/**\n * drm_ioctl - ioctl callback implementation for DRM drivers'
    s = one(s, mark, HEADER + '\n' + mark)
    mark = 'if (copy_to_user((void __user *)arg, kdata, out_size) != 0)\n\t\tretcode = -EFAULT;'
    return one(s, mark, mark + '\n\tflame_display_note(dev, ioctl->cmd, kdata, retcode);')

def usb(s):
    s = one(s, '    struct kmsg_dump_iter cursor;', '    struct kmsg_dump_iter cursor;\n    unsigned int gfx_ok, gfx_fail, gfx_err[8];')
    mark = '            char *v=strstr(a->raw,"FL20DEV ");'
    s = one(s, mark, '''            char *gfx=strstr(a->raw,"FLGFX1 ");
            if(gfx && sscanf(gfx,"FLGFX1 %u %u",&k,&e)==2 && k<8 && e<4096) {
                if(e) { if(!(a->gfx_fail & (1U<<k))) a->gfx_err[k]=e; a->gfx_fail|=1U<<k; }
                else a->gfx_ok|=1U<<k;
            }
''' + mark)
    # Insert before line terminator, not tied to the build/revision label.
    mark = '    a->used+=scnprintf((char *)req->buf+a->used,8192-a->used," stage='
    return one(s, mark, '''    a->used+=scnprintf((char *)req->buf+a->used,8192-a->used," gfx_ok=%u gfx_fail=%u",a->gfx_ok,a->gfx_fail);
    for(i=0;i<8;i++)
        a->used+=scnprintf((char *)req->buf+a->used,8192-a->used," ge%u=%u",i,a->gfx_err[i]);
''' + mark)

def patch_file(path, kind):
    p = Path(path)
    s = p.read_text()
    p.write_text({'drm': drm, 'usb': usb}[kind](s))
