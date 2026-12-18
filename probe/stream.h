// SPDX-License-Identifier: GPL-2.0-only
static bool selected(const char *s)
{
    static const char *const keys[]={"V18 ","init: ","apexd: ","vold: ","linker: ","Fatal signal","CANNOT LINK","avc:  denied","keymaster","citadel","qsee","spi_geni","898000","surfaceflinger","zygote","Kernel panic","reboot: ","SELinux: ","keystore2","hwservicemanager: ","wait_for_strongbox","composer","graphic","drm:","kgsl","allocator","tombstoned","bootanim","gralloc","adreno","crash_dump","binder: ","qcom_scm","keymint","libEGL","watchdog: "};
    static const char *const exclude[]={"serialno","password","androidboot.","token=","/data/user/","cmdline","bootconfig","imei","imsi","keyblob","credential","secret","Authorization","private_key"};
    unsigned int i;
    for(i=0;i<ARRAY_SIZE(exclude);i++)if(strstr(s,exclude[i]))return false;
    for(i=0;i<ARRAY_SIZE(keys);i++)if(strstr(s,keys[i]))return true;
    return false;
}
static void flame_done(struct usb_ep *ep, struct usb_request *req)
{
    struct f_acm *a=req->context;
    if(!req->status && req->actual==req->length)a->used=0;
    atomic_set_release(&a->busy,0);
}
static void flame_stop(struct f_acm *a)
{
    WRITE_ONCE(a->online,false);
    if(a->port.in->enabled)usb_ep_disable(a->port.in);
    if(a->port.out->enabled)usb_ep_disable(a->port.out);
}
static void flame_pump(struct work_struct *work)
{
    struct f_acm *a=container_of(to_delayed_work(work),struct f_acm,pump);
    struct usb_request *req=a->tx;
    size_t len;
    unsigned int budget=512;
    if(ktime_get_seconds()>=300)return;
    if(!READ_ONCE(a->online)||!(READ_ONCE(a->port_handshake_bits)&USB_CDC_CTRL_DTR)||
       atomic_read_acquire(&a->busy))goto again;
    while(budget-- && a->used<7000 &&
          kmsg_dump_get_line(&a->cursor,false,a->raw,sizeof(a->raw)-1,&len)){
        a->raw[min_t(size_t,len,sizeof(a->raw)-1)]=0;
        if(!selected(a->raw))continue;
        a->raw[strcspn(a->raw,"\r\n")]=0;
        a->used+=scnprintf((char *)req->buf+a->used,8192-a->used,
                           "FLAME18 LIVE %s\r\n",a->raw);
    }
    if(a->used){
        req->length=a->used;
        req->zero=1;
        atomic_set(&a->busy,1);
        if(usb_ep_queue(a->port.in,req,GFP_ATOMIC))atomic_set_release(&a->busy,0);
    }
again:
    schedule_delayed_work(&a->pump,msecs_to_jiffies(25));
}
