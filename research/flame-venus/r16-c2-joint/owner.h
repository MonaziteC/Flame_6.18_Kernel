/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef FLAME_C2_OWNER_H
#define FLAME_C2_OWNER_H
/* Qualification-only. Module load selects either native or one C2 owner.
 * Module parameters are immutable after load. The normal DAC/LSM checks
 * still apply. No new device nodes, service capabilities or root helpers. */
#include <linux/file.h>
#include <linux/jiffies.h>
#include <linux/mm.h>
#include <linux/pid_namespace.h>
#include <linux/sched/signal.h>

static unsigned int flame_c2_tgid;
static unsigned long long flame_c2_start;
module_param(flame_c2_tgid, uint, 0400);
module_param(flame_c2_start, ullong, 0400);
static atomic_t flame_c2_taken = ATOMIC_INIT(0);

static bool flame_c2_selected(void)
{
	return flame_c2_tgid || flame_c2_start;
}

static bool flame_c2_is_owner(void)
{
	static const char service[] = "/vendor/bin/hw/android.hardware.media.c2-default-service";
	struct task_struct *leader = current->group_leader;
	struct file *exe;
	char path[160], *name;
	bool ok;

	if (!flame_c2_selected())
		return capable(CAP_SYS_ADMIN);
	if (!flame_c2_tgid || !flame_c2_start ||
	    !IS_ENABLED(CONFIG_FLAME_ABC_COLD_ID) ||
	    task_active_pid_ns(current) != &init_pid_ns ||
	    task_tgid_nr(current) != flame_c2_tgid ||
	    nsec_to_clock_t(leader->start_boottime) != flame_c2_start ||
	    !uid_eq(current_uid(), KUIDT_INIT(1046)) ||
	    !uid_eq(current_euid(), KUIDT_INIT(1046)))
		return false;
	exe = get_task_exe_file(current);
	if (!exe)
		return false;
	name = d_path(&exe->f_path, path, sizeof(path));
	ok = !IS_ERR(name) && !strcmp(name, service);
	fput(exe);
	/* Failed open or unclean close seals the C2 path until reboot. */
	return ok && atomic_cmpxchg(&flame_c2_taken, 0, 1) == 0;
}
#endif
