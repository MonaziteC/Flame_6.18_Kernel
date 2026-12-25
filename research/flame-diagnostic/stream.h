// SPDX-License-Identifier: GPL-2.0-only
#include <linux/sched/signal.h>
static char runid[37];
module_param_string(runid,runid,sizeof(runid),0);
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
static bool flame_stk_match(const struct task_struct *leader,
                            const struct task_struct *t, const char *comm)
{
    char st = task_state_to_char(t);
    if (t == leader || st == 'D' || st == 'R')
        return true;
    return !strncmp(comm, "watchdog", 8) ||
           !strncmp(comm, "android.bg", 10) ||
           !strncmp(comm, "android.ui", 10) ||
           !strncmp(comm, "android.display", 15) ||
           !strncmp(comm, "android.anim", 12) ||
           !strncmp(comm, "PackageManager", 14) ||
           !strncmp(comm, "ActivityManager", 15);
}
static void flame_dump_hang(u64 now)
{
    struct task_struct *task, *t;
    int artd_pid = 0, dex_pid = 0, inst_pid = 0, ui_pid = 0, sys_pid = 0;
    unsigned int logged = 0;

    rcu_read_lock();
    for_each_process(task) {
        char pcomm[TASK_COMM_LEN];
        if (READ_ONCE(task->exit_state))
            continue;
        get_task_comm(pcomm, task);
        if (!strcmp(pcomm, "system_server")) {
            sys_pid = task_pid_nr(task);
            for_each_thread(task, t) {
                char tcomm[TASK_COMM_LEN];
                if (logged >= 16)
                    break;
                get_task_comm(tcomm, t);
                if (!flame_stk_match(task, t, tcomm))
                    continue;
                pr_notice("FL29STK t=%llu tid=%d comm=%.16s st=%c ut=%llu st_ms=%llu\n",
                          now, task_pid_nr(t), tcomm, task_state_to_char(t),
                          (unsigned long long)(READ_ONCE(t->utime) / 1000000ULL),
                          (unsigned long long)(READ_ONCE(t->stime) / 1000000ULL));
                logged++;
            }
        } else if (!strcmp(pcomm, "artd")) {
            artd_pid = task_pid_nr(task);
        } else if (!strncmp(pcomm, "dex2oat", 7)) {
            dex_pid = task_pid_nr(task);
        } else if (!strcmp(pcomm, "installd")) {
            inst_pid = task_pid_nr(task);
        } else if (!strncmp(pcomm, "com.android.sys", 15)) {
            ui_pid = task_pid_nr(task);
        }
    }
    rcu_read_unlock();
    pr_notice("FL29STK t=%llu procs sys=%d artd=%d dex2oat=%d installd=%d sysui=%d\n",
              now, sys_pid, artd_pid, dex_pid, inst_pid, ui_pid);
}
static void flame_pump(struct work_struct *work)
{
    struct f_acm *a=container_of(to_delayed_work(work),struct f_acm,pump);
    struct usb_request *req=a->tx;
    static const char *const names[]={"ueventd","apexd","servicemanager","surfaceflinger","zygote64","zygote","system_server","bootanimation","keystore2","qseecomd","citadeld","wait_for_strong","hwservicemanage","vold"};
    static const char *const labels[]={"uev","apex","sm","sf","z64","z32","sys","anim","ks","qsee","cit","wait","hws","vold"};
    static const char *const marks[]={"V18 PID1 exec ","init second stage started","Service 'vendor.hwcomposer-2-4'","Service 'surfaceflinger'","CANNOT LINK EXECUTABLE","Fatal signal","Received sys.powerctl","V18EVENT run=","KeymasterDevice/default","Strongbox","/dev/qseecom","/dev/citadel","/dev/kgsl","/dev/dri","/dev/ion","/data failed"};
    int ids[ARRAY_SIZE(names)]={};
    struct task_struct *task;
    size_t len;
    unsigned int i,budget=4096;
    u64 now=ktime_get_seconds();
    if(now>=300)return;
    while(budget-- && kmsg_dump_get_line(&a->cursor,false,a->raw,sizeof(a->raw)-1,&len)){
        a->raw[min_t(size_t,len,sizeof(a->raw)-1)]=0;
        a->bootph |= flame_boot_observe(a->raw);
        flame_sec_observe(&a->sec,a->raw);
        flame_log_observe(&a->log,a->raw);
        {
            static const char *const services[]={"Service 'vendor.hwcomposer-2-4'","Service 'surfaceflinger'","Service 'vendor.qseecomd'","Service 'keymaster-4-0'","Service 'vendor.keymaster-4-1-citadel'"};
            unsigned int k,n,e;
            char *v=strstr(a->raw,"FL20DEV ");
            if(v && sscanf(v,"FL20DEV %u %u %u",&k,&n,&e)==3 && k<9 && e<4096 &&
               (k==8 ? (n==0 || n==0x2285 || n==0x2288 || n==0x5388) : n<256)){
                a->calls[k]++;
                if(e && !a->err[k]){a->err[k]=e;a->nr[k]=n;}
            }
            v=strstr(a->raw,"FL29SHOW ");
            if(v && sscanf(v,"FL29SHOW %u %u %u",&k,&n,&e)==3 && k<=6 && n<4096 && e<4096){
                a->show=k; a->showerr=n; a->restoreerr=e;
            }
            v=strstr(a->raw,"FL28KMS ");
            if(v && sscanf(v,"FL28KMS %u %u %u",&k,&n,&e)==3 && k<10 && n<4096 && e<3){
                a->kmsstep=k; a->kmserr=n; a->kmsfmt=e;
            }
            v=strstr(a->raw,"FL28PERM ");
            if(v && sscanf(v,"FL28PERM %u %u",&k,&n)==2 && k<3 && n<4)
                a->perm |= 1U<<(4*k+n);
            v=strstr(a->raw,"FL27NODE ");
            if(v && sscanf(v,"FL27NODE %u %u",&k,&n)==2 && k<4 && n<4){
                a->srcnodes=k; a->dstnodes=n;
            }
            v=strstr(a->raw,"FL27MODE ");
            if(v && sscanf(v,"FL27MODE %u %u",&k,&n)==2 && n<3){
                if(k==0)a->ssdo|=1U<<n;
                if(k==5)a->wakeo|=1U<<n;
            }
            v=strstr(a->raw,"FL27DRM ");
            if(v && sscanf(v,"FL27DRM %u %u %u",&k,&n,&e)==3 && k<3 && n<8 && e<2){
                if(e)a->drmerr|=1U<<(8*k+n);
                else a->drmok|=1U<<(8*k+n);
            }
            if(strstr(a->raw,"avc:") && strstr(a->raw,"denied") && strstr(a->raw,"qseecomd")){
                static const char *const types[]={"tclass=blk_file","tclass=chr_file","tclass=dir","tclass=file","tclass=capability","permissive=0","permissive=1","sysfs_wake_lock","block_device","dac_override","tclass=property_service","tclass=binder","tclass=service_manager","tclass=hwservice_manager","tclass=unix_stream_socket","tclass=unix_dgram_socket"};
                for(i=0;i<ARRAY_SIZE(types);i++)
                    if(strstr(a->raw,types[i]))a->auditkind|=1U<<i;
                a->denials|=1U;
                if(strstr(a->raw,"wake_lock"))a->denials|=2U;
                if(strstr(a->raw,"ssd"))a->denials|=4U;
                if(strstr(a->raw,"ion_device"))a->denials|=8U;
                if(strstr(a->raw,"qseecom_device"))a->denials|=16U;
            }
            v=strstr(a->raw,"FL26POWER ");
            if(v && sscanf(v,"FL26POWER %u",&n)==1 && n<8)a->power_mask=n;
            v=strstr(a->raw,"FL25PM ");
            if(v && sscanf(v,"FL25PM %u",&e)==1 && e<4096)a->pmerr=e;
            v=strstr(a->raw,"FL25OP ");
            if(v && sscanf(v,"FL25OP %u %u",&k,&e)==2 && k<17 && e<4096){
                if(e){a->operr |= 1U<<k; if(!a->oe[k])a->oe[k]=e;}
                else a->opok |= 1U<<k;
            }
            v=strstr(a->raw,"FL24U ");
            if(v && sscanf(v,"FL24U %u %u",&k,&e)==2 && k<4 && e<4096){
                if(e){a->ufail |= 1U<<k; if(!a->ue[k])a->ue[k]=e;}
                else a->uok |= 1U<<k;
            }
            v=strstr(a->raw,"FL21PROBE ");
            if(v && sscanf(v,"FL21PROBE %u %u",&k,&e)==2 && k<=12 && e<4096){
                a->stage=k;
                a->probeerr=e;
            }
            for(i=0;i<ARRAY_SIZE(services);i++){
                if(!strstr(a->raw,services[i]))continue;
                v=strstr(a->raw,"received signal ");
                if(v && sscanf(v,"received signal %u",&n)==1 && n<128)a->exits[i]=128+n;
                if(strstr(a->raw,"received signal SIGABRT")||strstr(a->raw,"received SIGABRT"))a->exits[i]=134;
                if(strstr(a->raw,"received signal SIGSEGV")||strstr(a->raw,"received SIGSEGV"))a->exits[i]=139;
                if(strstr(a->raw,"received signal SIGKILL")||strstr(a->raw,"received SIGKILL"))a->exits[i]=137;
                if(strstr(a->raw,"received SIGTERM"))a->exits[i]=143;
                if(strstr(a->raw,"received SIGBUS"))a->exits[i]=135;
                v=strstr(a->raw,"exited with status ");
                if(v && sscanf(v,"exited with status %u",&n)==1 && n<256)a->exits[i]=256+n;
                if(i==2 && a->exits[i] && !a->first_exit){
                    a->first_exit=a->exits[i];
                    a->first_ok=a->opok;
                    a->first_err=a->operr;
                    a->first_ufs=a->uok;
                    a->first_fail=a->ufail;
                    a->first_dev=a->calls[0];
                }
            }
        }
        for(i=0;i<ARRAY_SIZE(marks);i++)
            if(strstr(a->raw,marks[i]))a->hits[i]++;
    }
    if(!READ_ONCE(a->online)||!(READ_ONCE(a->port_handshake_bits)&USB_CDC_CTRL_DTR)||
       atomic_read_acquire(&a->busy))goto again;
    if(a->last_sec!=(unsigned int)now+1U){
        a->last_sec=(unsigned int)now+1U;
        rcu_read_lock();
        for_each_process(task){
            char name[TASK_COMM_LEN];
            if(READ_ONCE(task->exit_state))continue;
            get_task_comm(name,task);
            for(i=0;i<ARRAY_SIZE(names);i++)
                if(!strcmp(name,names[i]))ids[i]=task_pid_nr(task);
        }
        rcu_read_unlock();
        if (ids[6] && ids[7]) {
            static u8 stk_done;
            if (now >= 125 && !(stk_done & 1)) { stk_done |= 1; flame_dump_hang(now); }
            else if (now >= 165 && !(stk_done & 2)) { stk_done |= 2; flame_dump_hang(now); }
            else if (now >= 205 && !(stk_done & 4)) { stk_done |= 4; flame_dump_hang(now); }
        }
        a->used=scnprintf(req->buf,8192,"FLAME29 run=%s t=%llu",runid,now);
        for(i=0;i<ARRAY_SIZE(names);i++)
            a->used+=scnprintf((char *)req->buf+a->used,8192-a->used," %s=%d",labels[i],ids[i]);
        for(i=0;i<ARRAY_SIZE(marks);i++)
            a->used+=scnprintf((char *)req->buf+a->used,8192-a->used," m%u=%u",i,a->hits[i]);
        for(i=0;i<9;i++)
            a->used+=scnprintf((char *)req->buf+a->used,8192-a->used," c%u=%u n%u=%u e%u=%u",i,a->calls[i],i,a->nr[i],i,a->err[i]);
        for(i=0;i<5;i++)
            a->used+=scnprintf((char *)req->buf+a->used,8192-a->used," x%u=%u",i,a->exits[i]);
        for(i=0;i<3;i++)
            a->used+=scnprintf((char *)req->buf+a->used,8192-a->used,
                " st%u=%u sn%u=%u se%u=%u",i,a->sec.starts[i],i,a->sec.unknown[i],i,a->sec.endings[i]);
        a->used+=scnprintf((char *)req->buf+a->used,8192-a->used,
            " kd=%u kb=%u",a->sec.default_refs,a->sec.strongbox_refs);
        a->used+=scnprintf((char *)req->buf+a->used,8192-a->used," stage=%u pe=%u bph=%u uok=%u ufail=%u ue0=%u ue1=%u ue2=%u ue3=%u",a->stage,a->probeerr,a->bootph,a->uok,a->ufail,a->ue[0],a->ue[1],a->ue[2],a->ue[3]);
        a->used+=scnprintf((char *)req->buf+a->used,8192-a->used," pmerr=%u opok=%u operr=%u",a->pmerr,a->opok,a->operr);
        a->used+=scnprintf((char *)req->buf+a->used,8192-a->used,
            " pwr=%u fx=%u fok=%u ferr=%u fu=%u ff=%u fc=%u",
            a->power_mask,a->first_exit,a->first_ok,a->first_err,a->first_ufs,a->first_fail,a->first_dev);
        a->used+=scnprintf((char *)req->buf+a->used,8192-a->used,
            " srcnodes=%u dstnodes=%u ssdo=%u wakeo=%u drmok=%u drmerr=%u avc=%u",
            a->srcnodes,a->dstnodes,a->ssdo,a->wakeo,a->drmok,a->drmerr,a->denials);
        a->used+=scnprintf((char *)req->buf+a->used,8192-a->used,
            " kmsstep=%u kmserr=%u kmsfmt=%u perm=%u auditkind=%u",
            a->kmsstep,a->kmserr,a->kmsfmt,a->perm,a->auditkind);
        a->used+=scnprintf((char *)req->buf+a->used,8192-a->used,
            " show=%u showerr=%u restoreerr=%u",a->show,a->showerr,a->restoreerr);
        for(i=0;i<17;i++)
            a->used+=scnprintf((char *)req->buf+a->used,8192-a->used," oe%u=%u",i,a->oe[i]);
        a->used+=scnprintf((char *)req->buf+a->used,8192-a->used,"\r\n");
        if(a->used<8192)
            a->used+=flame_log_drain(&a->log,(char *)req->buf+a->used,8192-a->used);
    }else if(a->log.count){
        a->used=flame_log_drain(&a->log,(char *)req->buf,8192);
    }else{
        a->used=0;
    }
    if(a->used){
        req->length=a->used;
        req->zero=1;
        atomic_set(&a->busy,1);
        if(usb_ep_queue(a->port.in,req,GFP_ATOMIC))atomic_set_release(&a->busy,0);
    }
again:
    schedule_delayed_work(&a->pump,msecs_to_jiffies(200));
}
