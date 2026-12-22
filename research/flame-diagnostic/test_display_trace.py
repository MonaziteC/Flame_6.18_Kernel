# SPDX-License-Identifier: GPL-2.0-only
"""Host regression for exact helper C + build-time source anchors; no phone required."""
from pathlib import Path
import os, subprocess, tempfile, unittest
from display_trace import HEADER, drm, usb

class Gfx(unittest.TestCase):
    def test_event_gate(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            src = r'''
#include <string.h>
#include <assert.h>
#include <stdio.h>
typedef int atomic_t;
static int atomic_cmpxchg(int *p, int old, int v){int r=*p;if(r==old)*p=v;return r;}
struct drm_driver { const char *name; }; struct drm_device { const struct drm_driver *driver; };
struct drm_mode_atomic { unsigned int flags; };
enum {DRM_IOCTL_MODE_GETRESOURCES=1, DRM_IOCTL_MODE_GETCONNECTOR, DRM_IOCTL_PRIME_FD_TO_HANDLE,
      DRM_IOCTL_MODE_ADDFB2, DRM_IOCTL_MODE_ATOMIC, DRM_IOCTL_MODE_SETCRTC, DRM_IOCTL_MODE_PAGE_FLIP,
      DRM_IOCTL_VERSION, DRM_IOCTL_GET_CAP, DRM_IOCTL_SET_CLIENT_CAP, DRM_IOCTL_SET_MASTER};
#define DRM_MODE_ATOMIC_TEST_ONLY 256
static unsigned int out[40][2], count;
static unsigned int masks[2];
#define pr_info(fmt,...) do {unsigned int a[]={__VA_ARGS__,0}; \
    if(!strncmp(fmt,"FL27DRM ",8)){assert(a[0]<3 && a[1]<8 && a[2]<2); \
        unsigned int bit=1U<<(8*a[0]+a[1]);assert(!(masks[a[2]]&bit));masks[a[2]]|=bit;} \
    else {out[count][0]=a[0];out[count++][1]=a[1];}}while (0)
''' + HEADER + r'''
int main(void){
    const struct drm_driver d0={"msm"},d1={"simpledrm"};
    const struct drm_device other={&d0},display={&d1};
    struct drm_mode_atomic flags={DRM_MODE_ATOMIC_TEST_ONLY};
    flame_display_note(&other,DRM_IOCTL_MODE_ATOMIC,&flags,0);
    flame_display_note(&display,0,NULL,0);
    flame_display_note(&display,DRM_IOCTL_MODE_ADDFB2,NULL,-5000);
    assert(count==0);
    for(unsigned int cmd=1;cmd<=7;cmd++){
        int slot = cmd<=4 ? (int)cmd-1 : (int)cmd;
        if(cmd==DRM_IOCTL_MODE_ATOMIC){
            for(int i=0;i<2;i++)flame_display_note(&display,cmd,&flags,0);
            assert(out[count-1][0]==4 && out[count-1][1]==0);
            flags.flags=0;
        }
        unsigned int n=count;
        for(int i=0;i<2;i++)flame_display_note(&display,cmd,&flags,0);
        flame_display_note(&display,cmd,&flags,-22);
        flame_display_note(&display,cmd,&flags,-13);
        assert(count==n+2 && out[n][0]==(unsigned int)slot && out[n][1]==0 &&
               out[n+1][0]==(unsigned int)slot && out[n+1][1]==22);
    }
    for(unsigned int cmd=DRM_IOCTL_VERSION;cmd<=DRM_IOCTL_SET_MASTER;cmd++){
        flame_display_note(&display,cmd,NULL,0);
        flame_display_note(&display,cmd,NULL,0);
    }
    assert(masks[0]==(255U|(1U<<14)) && masks[1]==240U);
    assert(count==15);
    return 0;
}'''
            (d/'t.c').write_text(src)
            subprocess.run([os.getenv('CC','cc'),'-std=c11','-Wall','-Wextra','-Werror',str(d/'t.c'),'-o',str(d/'t')],check=True)
            subprocess.run([str(d/'t')],check=True)

    def test_usb_shape(self):
        stream = Path(__file__).with_name('stream.h').read_text()
        fixture = 'struct fields {\n    struct kmsg_dump_iter cursor;\n};\n' + stream
        patched = usb(fixture)
        self.assertIn('gfx_ok=%u gfx_fail=%u', patched)
        self.assertLess(patched.index('gfx_ok=%u'),patched.index('" stage='))
        self.assertIn('k<8 && e<4096',patched)
        with self.assertRaises(ValueError): usb(fixture+fixture)
        with self.assertRaises(ValueError): drm('unknown kernel shape')

if __name__ == '__main__':
    unittest.main()
