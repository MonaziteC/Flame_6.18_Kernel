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

#include <linux/sched/signal.h>
#include <linux/workqueue.h>

static void check_services(struct work_struct *work);
static DECLARE_DELAYED_WORK(service_work,check_services);
static void check_services(struct work_struct *work)
{
    struct task_struct *task;
    static const char * const names[]={"ueventd","apexd","servicemanager","surfaceflinger","zygote64","zygote","system_server","bootanimation"};
    int pid[ARRAY_SIZE(names)]={};
    unsigned int i;
    u64 now=ktime_get_seconds();
    rcu_read_lock();
    for_each_process(task){
        char name[TASK_COMM_LEN];
        if(READ_ONCE(task->exit_state))continue;
        get_task_comm(name,task);
        for(i=0;i<ARRAY_SIZE(names);i++)
            if(!strcmp(name,names[i]))pid[i]=task_pid_nr(task);
    }
    rcu_read_unlock();
    pr_notice("V14 t=%llu ueventd=%d apexd=%d sm=%d sf=%d z64=%d z32=%d system_server=%d bootanim=%d\n",
              now,pid[0],pid[1],pid[2],pid[3],pid[4],pid[5],pid[6],pid[7]);
    if(now<240)schedule_delayed_work(&service_work,10*HZ);
}

#define KEEP 8
static char history[KEEP][241], line[1024];
static int on_restart(struct notifier_block *nb,unsigned long event,void *arg)
{
    struct kmsg_dump_iter iter = {};
    unsigned int n=0, count=0, i;
    size_t len;
    bool stopping=false;
    bool second=false, handed=false;
    u64 now=ktime_get_seconds();
    if(event!=SYS_RESTART || now>300)
        return NOTIFY_DONE;
    kmsg_dump_rewind(&iter);
    while(count++<32768 && kmsg_dump_get_line(&iter,false,line,sizeof(line)-1,&len)){
        line[min_t(size_t,len,sizeof(line)-1)]=0;
        if(strstr(line,"V14 PID1 exec ")) handed=true;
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
    pr_emerg("V14 restart request pid=%d task=%.16s uptime=%llu second_stage_seen=%d\n",
             current->pid,current->comm,now,second);
    for(i=n>KEEP?n-KEEP:0;i<n;i++)
        pr_emerg("V14 boot: %s\n",history[i%KEEP]);
    if(handed && now<240 && (current->pid==1 || stopping)){
        pr_emerg("V14 Android requested restart. Capture this screen now.\n");
        msleep(10000);
    }
    return NOTIFY_DONE;
}
static int on_panic(struct notifier_block *nb,unsigned long event,void *arg)
{
    pr_emerg("V14 kernel panic pid=%d task=%.16s\n",current->pid,current->comm);
    return NOTIFY_DONE;
}
static struct notifier_block restart_nb={.notifier_call=on_restart,.priority=200};
static struct notifier_block panic_nb={.notifier_call=on_panic,.priority=200};
static int __init boot_watch_init(void)
{
    int err=register_reboot_notifier(&restart_nb);
    if(err)return err;
    err=atomic_notifier_chain_register(&panic_notifier_list,&panic_nb);
    if(err){unregister_reboot_notifier(&restart_nb);return err;}
    schedule_delayed_work(&service_work,2*HZ);
    pr_notice("V14 reboot observer registered\n");
    return 0;
}
static void __exit boot_watch_exit(void)
{
    cancel_delayed_work_sync(&service_work);
    atomic_notifier_chain_unregister(&panic_notifier_list,&panic_nb);
    unregister_reboot_notifier(&restart_nb);
}
module_init(boot_watch_init);
module_exit(boot_watch_exit);
MODULE_LICENSE("GPL");
