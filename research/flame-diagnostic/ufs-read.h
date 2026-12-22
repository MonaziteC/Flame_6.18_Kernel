/* SPDX-License-Identifier: GPL-2.0-only */
/* Flame vendor UFS_QUERY ABI, descriptor reads only. */
#include <linux/uaccess.h>
#include <linux/of.h>
struct flame_query_header {
    __u32 opcode;
    __u8 idn, pad;
    __u16 capacity;
};
static_assert(sizeof(struct flame_query_header) == 8);

static int flame_desc_read(struct scsi_device *sdev, void __user *arg,
                           unsigned int *kind)
{
    struct ufs_hba *hba = shost_priv(sdev->host);
    struct flame_query_header q;
    u8 index = 0, *data;
    struct device *wlun = NULL;
    unsigned long flags;
    int rc, len = QUERY_DESC_MAX_SIZE;

    if (copy_from_user(&q, arg, sizeof(q)))
        return -EFAULT;
    if (q.opcode != UPIU_QUERY_OPCODE_READ_DESC)
        return -EOPNOTSUPP;
    if (q.capacity < QUERY_DESC_MIN_SIZE)
        return -EINVAL;
    switch (q.idn) {
    case QUERY_DESC_IDN_DEVICE:
        *kind = 1;
        break;
    case QUERY_DESC_IDN_GEOMETRY:
        *kind = 2;
        break;
    case QUERY_DESC_IDN_UNIT:
        *kind = 3;
        index = ufshcd_scsi_to_upiu_lun(sdev->lun);
        if (!ufs_is_valid_unit_desc_lun(&hba->dev_info, index))
            return -EINVAL;
        break;
    default:
        return -EOPNOTSUPP;
    }
    data = kzalloc(len, GFP_KERNEL);
    if (!data)
        return -ENOMEM;
    down(&hba->host_sem);
    if (!ufshcd_is_user_access_allowed(hba)) {
        rc = -EBUSY;
        goto unlock;
    }
    /* Match the supplier used by 6.18 ufshcd_rpm_get_sync. Pin it
     * across runtime PM; removal clears the pointer under host_lock. */
    spin_lock_irqsave(hba->host->host_lock, flags);
    if (hba->ufs_device_wlun)
        wlun = get_device(&hba->ufs_device_wlun->sdev_gendev);
    spin_unlock_irqrestore(hba->host->host_lock, flags);
    rc = wlun ? pm_runtime_resume_and_get(wlun) : -ENODEV;
    if (rc < 0) {
        pr_info_ratelimited("FL25PM %u\n", (unsigned int)-rc);
        if (wlun)
            put_device(wlun);
        goto unlock;
    }
    rc = ufshcd_query_descriptor_retry(hba, UPIU_QUERY_OPCODE_READ_DESC,
                                        q.idn, index, 0, data, &len);
    pm_runtime_mark_last_busy(wlun);
    pm_runtime_put_autosuspend(wlun);
    put_device(wlun);
unlock:
    up(&hba->host_sem);
    if (!rc) {
        if (len < QUERY_DESC_MIN_SIZE || len > QUERY_DESC_MAX_SIZE ||
            data[0] < QUERY_DESC_MIN_SIZE || data[0] > len || data[1] != q.idn) {
            rc = -EPROTO;
        } else {
            q.capacity = min_t(u16, q.capacity, data[0]);
            q.pad = 0;
            if (copy_to_user(arg, &q, sizeof(q)) ||
                copy_to_user((u8 __user *)arg + sizeof(q), data, q.capacity))
                rc = -EFAULT;
        }
    }
    kfree(data);
    return rc;
}

static int flame_ufs_ioctl(struct scsi_device *sdev, unsigned int cmd, void __user *arg)
{
    static atomic_t reports[4][2];
    unsigned int kind = 0;
    int rc;
    if (cmd != 0x5388 || !of_machine_is_compatible("google,floral-sm8150"))
        return -EINVAL;
    if (!capable(CAP_SYS_RAWIO))
        rc = -EPERM;
    else
        rc = flame_desc_read(sdev, arg, &kind);
    if (atomic_inc_return(&reports[kind][!!rc]) <= 2)
        pr_info("FL24U %u %u\n", kind, rc < 0 ? (unsigned int)-rc : 0U);
    return rc;
}
