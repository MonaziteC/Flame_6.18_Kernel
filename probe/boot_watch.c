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

#include <linux/fs.h>
#include <linux/file.h>
static int serialfd=-1;
module_param(serialfd,int,0);
static struct file *port;
static struct kmsg_dump_iter cursor;
static void stream(struct work_struct *work);
static DECLARE_DELAYED_WORK(stream_work,stream);
static bool selected(const char *s)
{
    static const char *const keys[]={"V17 ","init: ","apexd: ","vold: ","linker: ","Fatal signal","CANNOT LINK","avc:  denied","keymaster","citadel","qsee","spi_geni","898000","surfaceflinger","zygote","Kernel panic","reboot: ","SELinux: ","keystore2","hwservicemanager: ","watchdog: "};
    static const char *const exclude[]={"serialno","password","androidboot.","token=","/data/user/","cmdline","bootconfig","imei","imsi","keyblob","credential","secret","Authorization","private_key"};
    unsigned int i;
    for(i=0;i<ARRAY_SIZE(exclude);i++)if(strstr(s,exclude[i]))return false;
    for(i=0;i<ARRAY_SIZE(keys);i++)if(strstr(s,keys[i]))return true;
    return false;
}
static void stream(struct work_struct *work)
{
    static char raw[1024],out[1100];
    static size_t off,total;
    static unsigned int failures;
    unsigned int budget=256;
    size_t len;
    u64 now=ktime_get_seconds();
    if(!port)return;
    while(budget-- && now<300){
        ssize_t n;
        if(off==total){
            if(!kmsg_dump_get_line(&cursor,false,raw,sizeof(raw)-1,&len))break;
            raw[min_t(size_t,len,sizeof(raw)-1)]=0;
            if(!selected(raw))continue;
            raw[strcspn(raw,"\r\n")]=0;
            total=scnprintf(out,sizeof(out),"FLAME17 LIVE %s\r\n",raw);
            off=0;
        }
        n=kernel_write(port,out+off,total-off,NULL);
        if(n<=0){
            if(++failures==100)pr_warn("V17 USB stream stalled err=%zd\n",n);
            break;
        }
        failures=0;
        off+=n;
    }
    if(now<300)schedule_delayed_work(&stream_work,msecs_to_jiffies(50));
    else {fput(port);port=NULL;}
}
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
        if(strstr(msg,"V17 ")||strstr(msg,"serialno")||strstr(msg,"androidboot.")||
           strstr(msg,"password")||strstr(msg,"token=")||strstr(msg,"/data/user/"))continue;
        if(!strstr(msg,"init: ")&&!strstr(msg,"apexd: ")&&!strstr(msg,"CANNOT LINK")&&!strstr(msg,"Fatal signal"))continue;
        frozen=strstr(msg,"shutdown_command")||strstr(msg,"Clear action queue")||
               strstr(msg,"Received sys.powerctl")||strstr(msg,"after shutdown");
        if(!frozen&&!strstr(msg,"failed")&&!strstr(msg,"exited")&&!strstr(msg,"signal")&&
           !strstr(msg,"reboot")&&!strstr(msg,"CANNOT LINK")&&!strstr(msg,"Fatal"))continue;
        msg[strcspn(msg,"\r\n")]=0;
        strscpy(saved[n++%6],msg,sizeof(saved[0]));
    }
    if(frozen)for(i=n>6?n-6:0;i<n;i++)pr_warn("V17 cause %s\n",saved[i%6]);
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
    pr_notice("V17 t=%llu ueventd=%d apexd=%d sm=%d sf=%d z64=%d z32=%d system_server=%d bootanim=%d\n",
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
        if(strstr(line,"V17 PID1 exec ")) handed=true;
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
    pr_emerg("V17 restart request pid=%d task=%.16s uptime=%llu second_stage_seen=%d\n",
             current->pid,current->comm,now,second);
    for(i=n>KEEP?n-KEEP:0;i<n;i++)
        pr_emerg("V17 boot: %s\n",history[i%KEEP]);
    if(handed && now<240 && (current->pid==1 || stopping)){
        pr_emerg("V17 Android requested restart. Capture this screen now.\n");
        msleep(10000);
    }
    return NOTIFY_DONE;
}
static int on_panic(struct notifier_block *nb,unsigned long event,void *arg)
{
    pr_emerg("V17 kernel panic pid=%d task=%.16s\n",current->pid,current->comm);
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
    port=serialfd>=0?fget(serialfd):NULL;
    if(!port)pr_notice("V17 serial unavailable\n");
    else {
        kmsg_dump_rewind(&cursor);
        schedule_delayed_work(&stream_work,HZ);
        pr_notice("V17 serial stream armed\n");
    }
    schedule_delayed_work(&service_work,2*HZ);
    pr_notice("V17 reboot observer registered\n");
    return 0;
}
static void __exit boot_watch_exit(void)
{
    cancel_delayed_work_sync(&stream_work);
    if(port)fput(port);
    cancel_delayed_work_sync(&service_work);
    atomic_notifier_chain_unregister(&panic_notifier_list,&panic_nb);
    unregister_reboot_notifier(&restart_nb);
}
module_init(boot_watch_init);
module_exit(boot_watch_exit);
MODULE_LICENSE("GPL");
