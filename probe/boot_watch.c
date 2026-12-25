// SPDX-License-Identifier: GPL-2.0-only
// Only report an existing restart request. Never arm or stop the watchdog.
#include <linux/module.h>
#include <linux/reboot.h>
#include <linux/kmsg_dump.h>
#include <linux/panic_notifier.h>
#include <linux/delay.h>
#include <linux/timekeeping.h>
#include <linux/sched.h>
#include <linux/string.h>
#include <linux/kprobes.h>
#include <linux/atomic.h>

#include <linux/sched/signal.h>
#include <linux/workqueue.h>

// Do not write to a userspace tty from a kworker. Policy and USB ownership
// transfer to Android at handoff. Retain only fixed-format states for the
// already-configured kernel console/pstore; there is no new transport.
static char runid[37];
module_param_string(runid,runid,sizeof(runid),0);

#if defined(CONFIG_KRETPROBES) && defined(CONFIG_ARM64)
struct bpf_probe_data {
    unsigned int cmd;
    bool is_netd;
};
static atomic_t bpf_logs = ATOMIC_INIT(0);
static bool bpf_krp_ok;
static int bpf_entry(struct kretprobe_instance *ri, struct pt_regs *regs)
{
    struct bpf_probe_data *d = (struct bpf_probe_data *)ri->data;
    const struct pt_regs *uregs;
    bool is_netd = !strncmp(current->comm, "netd", 4);
    if (!is_netd && strncmp(current->comm, "bpfloader", 9) &&
        strncmp(current->comm, "NetBpfLoad", 10))
        return 1;
    uregs = (const struct pt_regs *)regs->regs[0];
    if (!uregs)
        return 1;
    d->cmd = (unsigned int)uregs->regs[0];
    d->is_netd = is_netd;
    return 0;
}
static int bpf_ret(struct kretprobe_instance *ri, struct pt_regs *regs)
{
    struct bpf_probe_data *d = (struct bpf_probe_data *)ri->data;
    long rc = (long)regs_return_value(regs);
    if ((rc < 0 || d->is_netd) && atomic_inc_return(&bpf_logs) <= 48)
        pr_warn("V18 bpf comm=%.16s pid=%d cmd=%u rc=%ld\n",
                current->comm, current->pid, d->cmd, rc);
    return 0;
}
static struct kretprobe bpf_krp = {
    .kp.symbol_name = "__arm64_sys_bpf",
    .entry_handler = bpf_entry,
    .handler = bpf_ret,
    .data_size = sizeof(struct bpf_probe_data),
    .maxactive = 16,
};
#endif

static void reasons(void)
{
    static char msg[1024], saved[6][240];
    static unsigned int n;
    static bool frozen;
    static struct kmsg_dump_iter it;
    static bool started;
    size_t len;
    unsigned int i,limit=8192;
    if(!started){ kmsg_dump_rewind(&it); started=true; }
    while(!frozen && limit-- && kmsg_dump_get_line(&it,false,msg,sizeof(msg)-1,&len)){
        msg[min_t(size_t,len,sizeof(msg)-1)]=0;
        if(strstr(msg,"V18 ")||strstr(msg,"serialno")||strstr(msg,"androidboot.")||
           strstr(msg,"password")||strstr(msg,"token=")||strstr(msg,"/data/user/"))continue;
        if(!strstr(msg,"init: ")&&!strstr(msg,"apexd: ")&&!strstr(msg,"CANNOT LINK")&&!strstr(msg,"Fatal signal"))continue;
        frozen=strstr(msg,"shutdown_command")||strstr(msg,"Clear action queue")||
               strstr(msg,"Received sys.powerctl")||strstr(msg,"after shutdown");
        if(!frozen&&!strstr(msg,"failed")&&!strstr(msg,"exited")&&!strstr(msg,"signal")&&
           !strstr(msg,"reboot")&&!strstr(msg,"CANNOT LINK")&&!strstr(msg,"Fatal"))continue;
        msg[strcspn(msg,"\r\n")]=0;
        strscpy(saved[n++%6],msg,sizeof(saved[0]));
    }
    if(frozen)for(i=n>6?n-6:0;i<n;i++)pr_warn("V18 cause %s\n",saved[i%6]);
}
static void check_services(struct work_struct *work);
static DECLARE_DELAYED_WORK(service_work,check_services);
static void check_services(struct work_struct *work)
{
    struct task_struct *task;
    static const char * const names[]={"ueventd","apexd","servicemanager","surfaceflinger","zygote64","zygote","system_server","bootanimation"};
    int pid[ARRAY_SIZE(names)]={};
    unsigned int i;
    u64 now=ktime_get_seconds();
    reasons();
    rcu_read_lock();
    for_each_process(task){
        char name[TASK_COMM_LEN];
        if(READ_ONCE(task->exit_state))continue;
        get_task_comm(name,task);
        for(i=0;i<ARRAY_SIZE(names);i++)
            if(!strcmp(name,names[i]))pid[i]=task_pid_nr(task);
    }
    rcu_read_unlock();
    pr_notice("V18 t=%llu ueventd=%d apexd=%d sm=%d sf=%d z64=%d z32=%d system_server=%d bootanim=%d\n",
              now,pid[0],pid[1],pid[2],pid[3],pid[4],pid[5],pid[6],pid[7]);
    if(runid[0])
        pr_notice("V18STATE run=%s t=%llu uev=%u apex=%u sm=%u sf=%u z64=%u z32=%u sys=%u anim=%u\n",
                  runid,now,!!pid[0],!!pid[1],!!pid[2],!!pid[3],
                  !!pid[4],!!pid[5],!!pid[6],!!pid[7]);
    if(now<240)schedule_delayed_work(&service_work,10*HZ);
}

#define KEEP 8
static char history[KEEP][241], line[1024];
static bool seen_normal_restart;
static int on_restart(struct notifier_block *nb,unsigned long event,void *arg)
{
    struct kmsg_dump_iter iter = {};
    unsigned int n=0, count=0, i;
    size_t len;
    bool stopping=false;
    bool second=false, handed=false;
    u64 now=ktime_get_seconds();
    seen_normal_restart = true;
    if(now>300)
        return NOTIFY_DONE;
    kmsg_dump_rewind(&iter);
    while(count++<32768 && kmsg_dump_get_line(&iter,false,line,sizeof(line)-1,&len)){
        line[min_t(size_t,len,sizeof(line)-1)]=0;
        if(strstr(line,"V18 PID1 exec ")) handed=true;
        if(!handed) continue;
        if(strstr(line,"init second stage started")) second=true;
        if(strstr(line,"Clear action queue and start shutdown")||strstr(line,"Reboot ending"))stopping=true;
        if(stopping&&n)continue;
        if(!strstr(line,"init: ")&&!strstr(line,"CANNOT LINK")&&
           !strstr(line,"libc: Fatal")&&!strstr(line,"apexd: ")&&
           !(strstr(line,"avc:  denied")&&strstr(line," pid=1 ")))continue;
        if(strstr(line,"serialno")||strstr(line,"androidboot.")||strstr(line,"password")||
           strstr(line,"/data/user/")||strstr(line,"token="))continue;
        line[strcspn(line,"\r\n")]=0;
        strscpy(history[n++%KEEP],line,sizeof(history[0]));
    }
    if(runid[0])
        pr_emerg("V18EVENT run=%s t=%llu kind=restart pid1=%u\n",
                 runid,now,(unsigned int)(current->pid==1));
    pr_emerg("V18 restart request pid=%d task=%.16s uptime=%llu second_stage_seen=%d event=%lu\n",
             current->pid,current->comm,now,second,event);
    for(i=n>KEEP?n-KEEP:0;i<n;i++)
        pr_emerg("V18 boot: %s\n",history[i%KEEP]);
    if(handed && now<240 && (current->pid==1 || stopping)){
        pr_emerg("V18 Android requested restart. Capture this screen now.\n");
        msleep(10000);
    }
    return NOTIFY_DONE;
}
static int on_panic(struct notifier_block *nb,unsigned long event,void *arg)
{
    if(runid[0])
        pr_emerg("V18EVENT run=%s t=%llu kind=panic pid1=%u\n",
                 runid,ktime_get_seconds(),(unsigned int)(current->pid==1));
    pr_emerg("V18 kernel panic pid=%d task=%.16s\n",current->pid,current->comm);
    return NOTIFY_DONE;
}
static int on_hw_restart(struct notifier_block *nb,unsigned long mode,void *cmd)
{
    if(!seen_normal_restart && ktime_get_seconds() > 30 && ktime_get_seconds() < 240){
        pr_emerg("V18 direct hw_restart mode=%lu pid=%d task=%.16s\n",
                 mode, current->pid, current->comm);
        panic("V18 direct hw_restart pid=%d task=%.16s", current->pid, current->comm);
    }
    return NOTIFY_DONE;
}
static struct notifier_block restart_nb={.notifier_call=on_restart,.priority=200};
static struct notifier_block panic_nb={.notifier_call=on_panic,.priority=200};
static struct notifier_block hw_restart_nb={.notifier_call=on_hw_restart,.priority=255};
static int __init boot_watch_init(void)
{
    int err=register_reboot_notifier(&restart_nb);
    if(err)return err;
    err=atomic_notifier_chain_register(&panic_notifier_list,&panic_nb);
    if(err){unregister_reboot_notifier(&restart_nb);return err;}
    register_restart_handler(&hw_restart_nb);
#if defined(CONFIG_KRETPROBES) && defined(CONFIG_ARM64)
    err=register_kretprobe(&bpf_krp);
    if(err)
        pr_warn("V18 bpf probe rc=%d\n",err);
    else
        bpf_krp_ok=true;
#endif
    schedule_delayed_work(&service_work,2*HZ);
    pr_notice("V18 reboot observer registered\n");
    return 0;
}
static void __exit boot_watch_exit(void)
{
    cancel_delayed_work_sync(&service_work);
#if defined(CONFIG_KRETPROBES) && defined(CONFIG_ARM64)
    if(bpf_krp_ok)
        unregister_kretprobe(&bpf_krp);
#endif
    unregister_restart_handler(&hw_restart_nb);
    atomic_notifier_chain_unregister(&panic_notifier_list,&panic_nb);
    unregister_reboot_notifier(&restart_nb);
}
module_init(boot_watch_init);
module_exit(boot_watch_exit);
MODULE_LICENSE("GPL");
