/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Read the KMS connector's userspace-visible modes without DRM master,
 * connector reprobe, setting any client capability, or a modeset.
 * The sysfs modes attribute contains names only, not pixel clocks.
 */
#define _GNU_SOURCE
#include <drm/drm.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>

#define MAX_CONNECTORS 64u
#define MAX_MODES 128u
#define PTR(p) ((__u64)(uintptr_t)(p))

typedef int (*ioctl_fn)(int fd, unsigned long request, void *arg);

static int retry_ioctl(int fd, unsigned long request, void *arg)
{
    int ret;
    do {
        ret = ioctl(fd, request, arg);
    } while (ret < 0 && errno == EINTR);
    return ret;
}

static double mode_refresh(const struct drm_mode_modeinfo *m)
{
    double divisor = (double)m->htotal * m->vtotal;
    double clock = (double)m->clock * 1000.0;
    if (m->flags & DRM_MODE_FLAG_INTERLACE)
        clock *= 2.0;
    if (m->flags & DRM_MODE_FLAG_DBLSCAN)
        divisor *= 2.0;
    if (m->vscan > 1)
        divisor *= m->vscan;
    return divisor > 0.0 ? clock / divisor : 0.0;
}

static void print_mode(FILE *out, const struct drm_mode_modeinfo *m)
{
    fprintf(out, "  mode=%.*s %" PRIu16 "x%" PRIu16
            " refresh_hz=%.4f kernel_vrefresh=%" PRIu32
            " clock_khz=%" PRIu32 " htotal=%" PRIu16
            " vtotal=%" PRIu16 " hsync=%" PRIu16 ":%" PRIu16
            " vsync=%" PRIu16 ":%" PRIu16
            " flags=0x%08" PRIx32 " type=0x%08" PRIx32
            " preferred=%u\n",
            (int)sizeof(m->name), m->name, m->hdisplay, m->vdisplay,
            mode_refresh(m), m->vrefresh, m->clock, m->htotal, m->vtotal,
            m->hsync_start, m->hsync_end, m->vsync_start, m->vsync_end,
            m->flags, m->type, !!(m->type & DRM_MODE_TYPE_PREFERRED));
}

static int snapshot(int fd, ioctl_fn call, FILE *out)
{
    uint32_t ids[MAX_CONNECTORS];
    struct drm_mode_card_res res = {
        .connector_id_ptr = PTR(ids),
        .count_connectors = MAX_CONNECTORS,
    };
    bool dsi_found = false;

    if (call(fd, DRM_IOCTL_MODE_GETRESOURCES, &res) < 0)
        return -1;
    if (res.count_connectors > MAX_CONNECTORS) {
        errno = EOVERFLOW;
        return -1;
    }

    for (uint32_t i = 0; i < res.count_connectors; i++) {
        struct drm_mode_modeinfo modes[MAX_MODES] = {0};
        struct drm_mode_get_connector conn = {
            .connector_id = ids[i],
            /*
             * A non-zero count deliberately avoids the force-probe form
             * of GETCONNECTOR even if this fd happens to own DRM master.
             * Do not request properties, EDID, or encoder metadata.
             */
            .count_modes = MAX_MODES,
            .modes_ptr = PTR(modes),
        };
        if (call(fd, DRM_IOCTL_MODE_GETCONNECTOR, &conn) < 0)
            return -1;
        if (conn.connector_type != DRM_MODE_CONNECTOR_DSI)
            continue;
        if (conn.count_modes > MAX_MODES) {
            errno = EOVERFLOW;
            return -1;
        }

        dsi_found = true;
        fprintf(out, "connector=%" PRIu32 " DSI-%" PRIu32
                " connected=%u modes=%" PRIu32 "\n",
                conn.connector_id, conn.connector_type_id,
                conn.connection == 1u, conn.count_modes);
        for (uint32_t j = 0; j < conn.count_modes; j++)
            print_mode(out, &modes[j]);
    }

    if (!dsi_found) {
        errno = ENODEV;
        return -1;
    }
    return 0;
}

/*
 * Exercise the actual query/formatting path with two native modes sharing
 * their names. The mock refuses anything other than the two read-only
 * ioctls and rejects the forced probing variant of GETCONNECTOR.
 */
static int mock_ioctl(int fd, unsigned long request, void *arg)
{
    (void)fd;
    if (request == DRM_IOCTL_MODE_GETRESOURCES) {
        struct drm_mode_card_res *r = arg;
        uint32_t *ids = (uint32_t *)(uintptr_t)r->connector_id_ptr;
        if (!ids || r->count_connectors < 1u)
            goto bad;
        ids[0] = 42;
        r->count_connectors = 1;
        return 0;
    }
    if (request == DRM_IOCTL_MODE_GETCONNECTOR) {
        struct drm_mode_get_connector *c = arg;
        struct drm_mode_modeinfo *m =
            (struct drm_mode_modeinfo *)(uintptr_t)c->modes_ptr;
        if (c->connector_id != 42u || c->count_modes < 2u ||
            c->count_encoders || c->count_props || !m)
            goto bad;
        c->connector_type = DRM_MODE_CONNECTOR_DSI;
        c->connector_type_id = 1;
        c->connection = 1;
        c->count_modes = 2;
        m[0] = (struct drm_mode_modeinfo) {
            .clock = 238852, .hdisplay = 1080, .hsync_start = 1116,
            .hsync_end = 1124, .htotal = 1140, .vdisplay = 2280,
            .vsync_start = 2296, .vsync_end = 2300, .vtotal = 2328,
            .vrefresh = 90, .type = DRM_MODE_TYPE_DRIVER |
                DRM_MODE_TYPE_PREFERRED, .name = "1080x2280",
        };
        m[1] = m[0];
        m[1].clock = 159235;
        m[1].vrefresh = 60;
        m[1].type = DRM_MODE_TYPE_DRIVER;
        return 0;
    }
bad:
    errno = EINVAL;
    return -1;
}

static int self_test(void)
{
    char *buf = NULL;
    size_t size = 0;
    FILE *result = open_memstream(&buf, &size);
    if (!result)
        return 1;
    int ret = snapshot(-1, mock_ioctl, result);
    if (fclose(result) != 0)
        ret = -1;

    bool ok = ret == 0 && buf &&
        strstr(buf, "connected=1 modes=2") &&
        strstr(buf, "refresh_hz=89.9997 kernel_vrefresh=90 clock_khz=238852") &&
        strstr(buf, "refresh_hz=59.9999 kernel_vrefresh=60 clock_khz=159235") &&
        strstr(buf, "type=0x00000048 preferred=1") &&
        strstr(buf, "type=0x00000040 preferred=0");
    if (buf) {
        fputs(buf, stdout);
        free(buf);
    }
    fprintf(stdout, "SELF_TEST %s\n", ok ? "PASS" : "FAIL");
    return ok ? 0 : 1;
}

int main(int argc, char **argv)
{
    if (argc == 2 && strcmp(argv[1], "--self-test") == 0)
        return self_test();
    if (argc > 2 || (argc == 2 && argv[1][0] == '-')) {
        fprintf(stderr, "Usage: %s [/dev/dri/cardN | --self-test]\n", argv[0]);
        return 2;
    }

    const char *path = argc == 2 ? argv[1] : "/dev/dri/card1";
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) {
        perror("open KMS node");
        return 1;
    }
    struct stat st;
    if (fstat(fd, &st) < 0) {
        perror("stat KMS node");
        close(fd);
        return 1;
    }
    if (!S_ISCHR(st.st_mode) || major(st.st_rdev) != 226 ||
        minor(st.st_rdev) >= 64) {
        fputs("Not a DRM primary node\n", stderr);
        close(fd);
        return 1;
    }

    char name[64] = {0};
    struct drm_version version = {
        .name = name, .name_len = sizeof(name) - 1,
    };
    if (retry_ioctl(fd, DRM_IOCTL_VERSION, &version) < 0) {
        perror("DRM version query");
        close(fd);
        return 1;
    }
    if (strcmp(name, "msm") != 0) {
        fprintf(stderr, "Unexpected DRM driver: %s\n", name);
        close(fd);
        return 1;
    }
    printf("driver=%s read_only=true\n", name);
    int ret = snapshot(fd, retry_ioctl, stdout);
    if (ret < 0)
        perror("KMS mode query");
    close(fd);
    return ret < 0 ? 1 : 0;
}
