// SPDX-License-Identifier: GPL-2.0-only
// Pixel 4 B2 legacy libion ABI, restricted to the two non-secure QSEE pools.
// The buffers cannot be imported by unrelated devices. No secure heap fallback.
#include <linux/mm.h>
#include <linux/dma-map-ops.h>
#include <linux/cma.h>
#include <linux/compat.h>
#include <linux/dma-buf.h>
#include <linux/dma-mapping.h>
#include <linux/dma-map-ops.h>
#include <linux/file.h>
#include <linux/iosys-map.h>
#include <linux/miscdevice.h>
#include <linux/module.h>
#include <linux/of_reserved_mem.h>
#include <linux/slab.h>
#include <linux/sizes.h>
#include <linux/uaccess.h>
#include "flame-ion.h"

struct flame_allocation {
    __aligned_u64 len;
    __u32 mask, flags, fd, unused;
};
struct flame_query {
    __u32 count, reserved;
    __aligned_u64 heaps;
    __u32 reserved1, reserved2;
};
struct flame_heap_desc {
    char name[32];
    __u32 type, id, reserved[3];
};
static_assert(sizeof(struct flame_allocation) == 24);
static_assert(sizeof(struct flame_query) == 24);
static_assert(sizeof(struct flame_heap_desc) == 52);
static const struct flame_heap_desc heaps[] = {
    { "qsecom", 4, 27, {} }, { "qsecom_ta", 4, 19, {} }
};
struct flame_region {
    struct device *dev;
    struct page *pages;
    void *cpu;
    dma_addr_t dma;
    size_t len;
};
static struct device *owner;
static int flame_attach(struct dma_buf *buf, struct dma_buf_attachment *a)
{
    struct flame_region *r = buf->priv;
    return a->dev == r->dev ? 0 : -EPERM;
}

static struct sg_table *map_region(struct dma_buf_attachment *a,
                                   enum dma_data_direction dir)
{
    struct flame_region *r = a->dmabuf->priv;
    struct sg_table *s = kzalloc(sizeof(*s), GFP_KERNEL);
    int ret;
    if (!s)
        return ERR_PTR(-ENOMEM);
    if (r->pages) {
        ret = sg_alloc_table(s, 1, GFP_KERNEL);
        if (ret)
            goto fail;
        sg_set_page(s->sgl, r->pages, r->len, 0);
        sg_dma_address(s->sgl) = r->dma;
        sg_dma_len(s->sgl) = r->len;
    } else {
        ret = dma_get_sgtable(a->dev, s, r->cpu, r->dma, r->len);
        if (ret)
            goto fail;
        if (s->orig_nents != 1) {
            sg_free_table(s);
            ret = -EINVAL;
            goto fail;
        }
        sg_dma_address(s->sgl) = r->dma;
        sg_dma_len(s->sgl) = r->len;
    }
    return s;
fail:
    kfree(s);
    return ERR_PTR(ret);
}

static void unmap_region(struct dma_buf_attachment *a, struct sg_table *s,
                         enum dma_data_direction dir)
{
    /* Both mappings belong to the exporter for the lifetime of the buffer. */
    sg_free_table(s);
    kfree(s);
}
static int map_user(struct dma_buf *buf, struct vm_area_struct *vma)
{
    struct flame_region *r = buf->priv;
    if (vma->vm_pgoff || vma->vm_end - vma->vm_start != r->len ||
        !(vma->vm_flags & VM_SHARED) || (vma->vm_flags & VM_EXEC))
        return -EINVAL;
    vm_flags_clear(vma, VM_MAYEXEC);
    vm_flags_set(vma, VM_DONTDUMP | VM_DONTEXPAND);
    if (r->pages)
        return dma_mmap_pages(r->dev, vma, r->len, r->pages);
    return dma_mmap_coherent(r->dev, vma, r->cpu, r->dma, r->len);
}
static int map_kernel(struct dma_buf *buf, struct iosys_map *map)
{
    struct flame_region *r = buf->priv;
    iosys_map_set_vaddr(map, r->cpu);
    return 0;
}
static void unmap_kernel(struct dma_buf *buf, struct iosys_map *map)
{
    iosys_map_clear(map);
}
static void flame_free_region(struct flame_region *r)
{
    if (r->pages)
        dma_sync_single_for_cpu(r->dev, r->dma, r->len, DMA_BIDIRECTIONAL);
    memzero_explicit(r->cpu, r->len);
    if (r->pages) {
        dma_sync_single_for_device(r->dev, r->dma, r->len, DMA_BIDIRECTIONAL);
        dma_unmap_page(r->dev, r->dma, r->len, DMA_BIDIRECTIONAL);
        dma_release_from_contiguous(r->dev, r->pages, r->len >> PAGE_SHIFT);
    } else {
        dma_wmb();
        dma_free_coherent(r->dev, r->len, r->cpu, r->dma);
    }
    kfree(r);
}
static void release_buffer(struct dma_buf *buf)
{
    flame_free_region(buf->priv);
}
static int begin_cpu(struct dma_buf *buf, enum dma_data_direction dir)
{
    struct flame_region *r = buf->priv;
    if (r->pages)
        dma_sync_single_for_cpu(r->dev, r->dma, r->len, DMA_BIDIRECTIONAL);
    dma_rmb();
    return 0;
}
static int end_cpu(struct dma_buf *buf, enum dma_data_direction dir)
{
    struct flame_region *r = buf->priv;
    dma_wmb();
    if (r->pages)
        dma_sync_single_for_device(r->dev, r->dma, r->len, DMA_BIDIRECTIONAL);
    return 0;
}
static const struct dma_buf_ops ops = {
    .attach = flame_attach, .map_dma_buf = map_region, .unmap_dma_buf = unmap_region,
    .begin_cpu_access = begin_cpu, .end_cpu_access = end_cpu,
    .mmap = map_user, .vmap = map_kernel, .vunmap = unmap_kernel,
    .release = release_buffer,
};
bool flame_ion_buffer(const struct dma_buf *buf)
{
    return buf && buf->ops == &ops;
}
static struct dma_buf *allocate(const struct flame_allocation *req)
{
    DEFINE_DMA_BUF_EXPORT_INFO(exp);
    struct dma_buf *buf;
    struct flame_region *r;
    if (!flame_request_ok(req->mask, req->flags, req->len))
        return ERR_PTR(-EOPNOTSUPP);
    r = kzalloc(sizeof(*r), GFP_KERNEL);
    if (!r)
        return ERR_PTR(-ENOMEM);
    r->dev = owner;
    r->len = PAGE_ALIGN(req->len);
    if (req->mask == BIT(19)) {
        r->pages = dma_alloc_from_contiguous(owner, r->len >> PAGE_SHIFT, 0, true);
        if (!r->pages)
            goto fail;
        r->cpu = page_address(r->pages);
        memset(r->cpu, 0, r->len);
        r->dma = dma_map_page(owner, r->pages, 0, r->len, DMA_BIDIRECTIONAL);
        if (dma_mapping_error(owner, r->dma)) {
            dma_release_from_contiguous(owner, r->pages, r->len >> PAGE_SHIFT);
            goto fail;
        }
        if (r->dma != page_to_phys(r->pages)) {
            flame_free_region(r);
            return ERR_PTR(-EOPNOTSUPP);
        }
        dma_sync_single_for_cpu(owner, r->dma, r->len, DMA_BIDIRECTIONAL);
    } else {
        r->cpu = dma_alloc_coherent(owner, r->len, &r->dma, GFP_KERNEL);
        if (!r->cpu)
            goto fail;
        if (r->dma < 0x9e800000ULL || r->dma > 0x9fc00000ULL - r->len) {
            flame_free_region(r);
            return ERR_PTR(-ERANGE);
        }
    }
    exp.size = r->len;
    exp.flags = O_RDWR;
    exp.priv = r;
    exp.ops = &ops;
    buf = dma_buf_export(&exp);
    if (IS_ERR(buf))
        flame_free_region(r);
    return buf;
fail:
    kfree(r);
    return ERR_PTR(-ENOMEM);
}
static long ion_request(struct file *file, unsigned int cmd, unsigned long arg)
{
    void __user *ptr = (void __user *)arg;
    if (cmd == _IOWR('I', 8, struct flame_query)) {
        struct flame_query q;
        if (copy_from_user(&q, ptr, sizeof(q)))
            return -EFAULT;
        q.count = q.heaps ? min_t(u32, q.count, ARRAY_SIZE(heaps)) : ARRAY_SIZE(heaps);
        if (q.heaps && copy_to_user(u64_to_user_ptr(q.heaps), heaps, q.count * sizeof(heaps[0])))
            return -EFAULT;
        return copy_to_user(ptr, &q, sizeof(q)) ? -EFAULT : 0;
    }
    if (cmd == _IOWR('I', 0, struct flame_allocation)) {
        struct flame_allocation req;
        struct dma_buf *buf;
        int fd;
        if (!(file->f_mode & FMODE_WRITE))
            return -EACCES;
        if (copy_from_user(&req, ptr, sizeof(req)))
            return -EFAULT;
        buf = allocate(&req);
        if (IS_ERR(buf))
            return PTR_ERR(buf);
        fd = get_unused_fd_flags(O_CLOEXEC);
        if (fd < 0) {
            dma_buf_put(buf);
            return fd;
        }
        req.fd = fd;
        if (copy_to_user(ptr, &req, sizeof(req))) {
            put_unused_fd(fd);
            dma_buf_put(buf);
            return -EFAULT;
        }
        fd_install(fd, buf->file);
        return 0;
    }
    return -ENOTTY;
}
static const struct file_operations ion_fops = {
    .owner = THIS_MODULE, .unlocked_ioctl = ion_request,
    .compat_ioctl = compat_ptr_ioctl,
};
static struct miscdevice ion_device = {
    .minor = MISC_DYNAMIC_MINOR, .name = "ion", .mode = 0600, .fops = &ion_fops,
};
int flame_ion_register(struct device *dev)
{
    int ret;
    if (owner)
        return -EBUSY;
    ret = of_reserved_mem_device_init_by_idx(dev, dev->of_node, 1);
    if (ret)
        return ret;
    if (!dev->cma_area || dev->cma_area == dma_contiguous_default_area ||
        cma_get_size(dev->cma_area) != SZ_16M)
        return -EINVAL;
    owner = dev;
    ret = misc_register(&ion_device);
    if (ret)
        owner = NULL;
    return ret;
}
