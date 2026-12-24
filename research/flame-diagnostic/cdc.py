# SPDX-License-Identifier: GPL-2.0-only
# Build an isolated, transmit-only boot console from the pinned ACK CDC descriptors.
from pathlib import Path
import re
s=Path('phone-src/drivers/usb/gadget/function/f_acm.c').read_text()
def sub(a,b):
    global s
    assert a in s,a
    s=s.replace(a,b)
service_events=Path('research/flame-diagnostic/security_events.h').read_text()
log_filter=Path('research/flame-diagnostic/log_filter.h').read_text()
sub('struct f_acm {',service_events + '\n' + log_filter + '\n' + '''#include <linux/kmsg_dump.h>
#include <linux/timekeeping.h>
struct f_acm {
    struct delayed_work pump;
    struct kmsg_dump_iter cursor;
    struct usb_request *tx;
    atomic_t busy;
    bool online;
    unsigned int used, last_sec, bootph, uok, ufail, ue[4], pmerr, opok, operr, oe[17];
    unsigned int show, showerr, restoreerr;
    unsigned int kmsstep, kmserr, kmsfmt, perm, auditkind;
    unsigned int srcnodes, dstnodes, ssdo, wakeo, drmok, drmerr, denials;
    unsigned int power_mask, first_exit, first_ok, first_err, first_ufs, first_fail, first_dev;
    unsigned int hits[16], calls[9], nr[9], err[9], stage, probeerr, exits[5];
    struct flame_sec_events sec;
    struct flame_log_ring log;
    char raw[1024];''')
sub('static int acm_set_alt',Path('research/flame-diagnostic/bootmarks.h').read_text()+'\n'+Path('research/flame-diagnostic/stream.h').read_text()+'\nstatic int acm_set_alt')
sub('acm->port_handshake_bits = w_value;', 'WRITE_ONCE(acm->port_handshake_bits, w_value);')
sub('gserial_disconnect(&acm->port);','flame_stop(acm);')
sub('gserial_connect(&acm->port, acm->port_num);','''if (usb_ep_enable(acm->port.in)) return -EIO;
        if (usb_ep_enable(acm->port.out)) {usb_ep_disable(acm->port.in);return -EIO;}
        WRITE_ONCE(acm->online,true);''')
sub('acm->notify_req = no_free_ptr(request);','''acm->tx = gs_alloc_req(acm->port.in,8192,GFP_KERNEL);
    if (!acm->tx) {usb_free_all_descriptors(f);return -ENOMEM;}
    acm->tx->context=acm;
    acm->tx->complete=flame_done;
    acm->used=0;
    atomic_set(&acm->busy,0);
    INIT_DELAYED_WORK(&acm->pump,flame_pump);
    kmsg_dump_rewind(&acm->cursor);
    schedule_delayed_work(&acm->pump,HZ);
    acm->notify_req = no_free_ptr(request);''')
sub('acm_string_defs[0].id = 0;', '''WRITE_ONCE(acm->online,false);
    cancel_delayed_work_sync(&acm->pump);
    gs_free_req(acm->port.in,acm->tx);
    acm_string_defs[0].id = 0;''')
s=re.sub(r'static void acm_resume\(.*?static struct usb_function \*acm_alloc_func','static struct usb_function *acm_alloc_func',s,flags=re.S)
s=re.sub(r'^.*port.func.(?:resume|suspend) = .*?;\n','',s,flags=re.M)
sub('gserial_free_line(opts->port_num);','')
i=s.index('static struct usb_function_instance *acm_alloc_instance')
s=s[:i]+s[i:].replace('int ret;','',1)
s=s[:s.index('ret = gserial_alloc_line(')]+s[s.index('config_group_init_type_name(',i):]
sub('DECLARE_USB_FUNCTION_INIT(acm,','DECLARE_USB_FUNCTION_INIT(flamelog,')
sub('func.name = "acm"','func.name = "flamelog"')
Path('ext/flamelog.c').write_text(s)

from display_trace import patch_file
patch_file('ext/flamelog.c','usb')
