#!/usr/bin/env python3
"""Exercise the integrated NT37280 lifecycle callbacks with mocked DSI/rails."""
import pathlib
import subprocess
import sys
import tempfile

if len(sys.argv) != 2:
    raise SystemExit(f"Usage: {sys.argv[0]} /path/to/integrated/ACK")
panel = pathlib.Path(sys.argv[1]) / "drivers/gpu/drm/panel/panel-lg-nt37280-lh568wf3-ed01.c"
source = panel.read_text()
prefix = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <errno.h>
#include <stddef.h>
#include <pthread.h>
#include <stdio.h>
#include <string.h>
typedef uint8_t u8;
typedef uint16_t u16;
struct device { int unused; };
struct drm_panel { struct device *dev; };
struct drm_dsc_picture_parameter_set { int unused; };
struct drm_dsc_config { int unused; };
struct mipi_dsi_device { struct device dev; };
struct regulator_bulk_data { int unused; };
struct gpio_desc { int unused; };
struct mutex { pthread_mutex_t impl; };
struct nt37280_lh568wf3_ed01 {
    struct drm_panel panel;
    struct mipi_dsi_device *dsi;
    struct drm_dsc_config dsc;
    struct regulator_bulk_data *supplies;
    struct gpio_desc *reset_gpio;
    struct mutex io_lock;
    bool io_ready;
    bool brightness_valid;
    u16 applied_brightness;
};
struct backlight_device {
    struct nt37280_lh568wf3_ed01 *ctx;
    u16 brightness;
    bool blank;
};
#define ARRAY_SIZE(x) (sizeof(x) / sizeof((x)[0]))
#define dev_err(dev, ...) ((void)(dev))
#define MIPI_DCS_GET_DISPLAY_BRIGHTNESS 0x52
static struct regulator_bulk_data nt37280_lh568wf3_ed01_supplies[2];
static struct nt37280_lh568wf3_ed01 *to_nt37280_lh568wf3_ed01(
    struct drm_panel *panel)
{
    return (struct nt37280_lh568wf3_ed01 *)((char *)panel -
           offsetof(struct nt37280_lh568wf3_ed01, panel));
}
static struct nt37280_lh568wf3_ed01 *bl_get_data(struct backlight_device *bl)
{
    return bl->ctx;
}
static u16 backlight_get_brightness(struct backlight_device *bl)
{
    return bl->blank ? 0 : bl->brightness;
}
static _Thread_local bool io_locked;
static pthread_mutex_t gate = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t ready = PTHREAD_COND_INITIALIZER;
static bool hold_on, entered_on, release_on, writer_waiting, writer_finished;
static pthread_t writer;
static bool writer_identified;
static void mutex_lock(struct mutex *lock)
{
    assert(!io_locked);
    pthread_mutex_lock(&gate);
    if (writer_identified && pthread_equal(pthread_self(), writer)) {
        writer_waiting = true;
        pthread_cond_broadcast(&ready);
    }
    pthread_mutex_unlock(&gate);
    assert(pthread_mutex_lock(&lock->impl) == 0);
    io_locked = true;
}
static void mutex_unlock(struct mutex *lock)
{
    assert(io_locked);
    io_locked = false;
    assert(pthread_mutex_unlock(&lock->impl) == 0);
}
static struct {
    int fail_stage, read_ret, write_ret;
    unsigned supplies, reset, reset_assert, on, off, pps, dsc;
    unsigned read_count, write_count;
    u16 last_brightness;
} mock;

static int regulator_bulk_enable(size_t n, struct regulator_bulk_data *p)
{
    assert(io_locked && n == 2 && p);
    if (mock.fail_stage == 1)
        return -EIO;
    mock.supplies++;
    return 0;
}
static int regulator_bulk_disable(size_t n, struct regulator_bulk_data *p)
{
    assert(io_locked && n == 2 && p && mock.supplies == 1);
    mock.supplies--;
    return 0;
}
static void gpiod_set_value_cansleep(struct gpio_desc *gpio, int val)
{
    assert(io_locked && gpio && val == 1);
    mock.reset_assert++;
}
static void nt37280_lh568wf3_ed01_reset(struct nt37280_lh568wf3_ed01 *ctx)
{
    assert(io_locked && ctx && !ctx->io_ready && mock.supplies == 1);
    mock.reset++;
}
static int nt37280_lh568wf3_ed01_on(struct nt37280_lh568wf3_ed01 *ctx)
{
    assert(io_locked && ctx && !ctx->io_ready && mock.supplies == 1);
    mock.on++;
    pthread_mutex_lock(&gate);
    if (hold_on) {
        entered_on = true;
        pthread_cond_broadcast(&ready);
        while (!release_on)
            pthread_cond_wait(&ready, &gate);
    }
    pthread_mutex_unlock(&gate);
    return mock.fail_stage == 2 ? -EIO : 0;
}
static int nt37280_lh568wf3_ed01_off(struct nt37280_lh568wf3_ed01 *ctx)
{
    assert(io_locked && ctx && !ctx->io_ready && mock.supplies == 1);
    mock.off++;
    return 0;
}
static void drm_dsc_pps_payload_pack(struct drm_dsc_picture_parameter_set *pps,
                                     struct drm_dsc_config *dsc)
{
    assert(io_locked && pps && dsc);
}
static int mipi_dsi_picture_parameter_set(struct mipi_dsi_device *dsi,
                                         struct drm_dsc_picture_parameter_set *pps)
{
    assert(io_locked && dsi && pps);
    mock.pps++;
    return mock.fail_stage == 3 ? -EIO : 0;
}
static int mipi_dsi_compression_mode(struct mipi_dsi_device *dsi, bool enable)
{
    assert(io_locked && dsi && enable);
    mock.dsc++;
    return mock.fail_stage == 4 ? -EIO : 0;
}
static void msleep(unsigned int ms)
{
    assert(io_locked && ms == 28);
}
static int mipi_dsi_dcs_set_display_brightness_large(struct mipi_dsi_device *dsi,
                                                      u16 brightness)
{
    assert(io_locked && dsi && mock.supplies == 1);
    mock.write_count++;
    mock.last_brightness = brightness;
    return mock.write_ret;
}
static int mipi_dsi_dcs_read(struct mipi_dsi_device *dsi, u8 command,
                             u8 *value, size_t len)
{
    assert(io_locked && dsi && mock.supplies == 1);
    assert(command == MIPI_DCS_GET_DISPLAY_BRIGHTNESS && len == 2);
    mock.read_count++;
    if (mock.read_ret > 0)
        value[0] = 0x0f;
    if (mock.read_ret > 1)
        value[1] = 0xef;
    return mock.read_ret;
}
'''

def function(name):
    start = source.index("static int nt37280_lh568wf3_ed01_" + name + "(")
    end = source.index("\n}", start) + 2
    return source[start:end]

tests = r'''
static void *prepare_thread(void *arg)
{
    assert(nt37280_lh568wf3_ed01_prepare(arg) == 0);
    return NULL;
}
static void *write_thread(void *arg)
{
    pthread_mutex_lock(&gate);
    writer = pthread_self();
    writer_identified = true;
    pthread_mutex_unlock(&gate);
    assert(nt37280_lh568wf3_ed01_bl_update_status(arg) == 0);
    pthread_mutex_lock(&gate);
    writer_finished = true;
    pthread_cond_broadcast(&ready);
    pthread_mutex_unlock(&gate);
    return NULL;
}
int main(void)
{
    struct mipi_dsi_device dsi = {0};
    struct regulator_bulk_data rails[2] = {0};
    struct gpio_desc gpio = {0};
    struct nt37280_lh568wf3_ed01 ctx = {
        .panel = {.dev = &dsi.dev}, .dsi = &dsi, .supplies = rails,
        .reset_gpio = &gpio,
        .io_lock = {.impl = PTHREAD_MUTEX_INITIALIZER},
    };
    struct backlight_device bl = {.ctx = &ctx, .brightness = 1024};
    assert(nt37280_lh568wf3_ed01_bl_update_status(&bl) == 0);
    assert(nt37280_lh568wf3_ed01_bl_get_brightness(&bl) == 0);
    assert(mock.write_count == 0 && mock.read_count == 0);

    for (int stage = 1; stage <= 4; stage++) {
        memset(&mock, 0, sizeof(mock));
        mock.fail_stage = stage;
        assert(nt37280_lh568wf3_ed01_prepare(&ctx.panel) == -EIO);
        assert(mock.supplies == 0 && !ctx.io_ready);
        assert(mock.reset_assert == (unsigned)(stage > 1));
        assert(nt37280_lh568wf3_ed01_bl_update_status(&bl) == 0);
        assert(nt37280_lh568wf3_ed01_bl_get_brightness(&bl) == 0);
        assert(mock.write_count == 0 && mock.read_count == 0);
        assert(!io_locked);
    }

    memset(&mock, 0, sizeof(mock));
    assert(nt37280_lh568wf3_ed01_prepare(&ctx.panel) == 0);
    assert(ctx.io_ready && mock.supplies == 1 && mock.reset == 1 &&
           mock.on == 1 && mock.pps == 1 && mock.dsc == 1);
    assert(nt37280_lh568wf3_ed01_bl_update_status(&bl) == 0);
    assert(mock.last_brightness == 1024 && mock.write_count == 1);
    assert(nt37280_lh568wf3_ed01_bl_update_status(&bl) == 0);
    assert(mock.write_count == 1);
    bl.blank = true;
    assert(nt37280_lh568wf3_ed01_bl_update_status(&bl) == 0);
    assert(mock.last_brightness == 0 && mock.write_count == 2);
    bl.blank = false;
    mock.write_ret = -ETIMEDOUT;
    assert(nt37280_lh568wf3_ed01_bl_update_status(&bl) == -ETIMEDOUT);
    mock.write_ret = 0;
    assert(!ctx.brightness_valid);
    assert(nt37280_lh568wf3_ed01_bl_update_status(&bl) == 0);
    assert(mock.write_count == 4 && mock.last_brightness == 1024);
    assert(nt37280_lh568wf3_ed01_bl_update_status(&bl) == 0);
    assert(mock.write_count == 4);

    mock.read_ret = 2;
    assert(nt37280_lh568wf3_ed01_bl_get_brightness(&bl) == 4079);
    /* A valid readback differs from the request: the next update resends it. */
    assert(nt37280_lh568wf3_ed01_bl_update_status(&bl) == 0);
    assert(mock.write_count == 5 && mock.last_brightness == 1024);
    mock.read_ret = 1;
    assert(nt37280_lh568wf3_ed01_bl_get_brightness(&bl) == -EIO);
    assert(!ctx.brightness_valid);
    assert(nt37280_lh568wf3_ed01_bl_update_status(&bl) == 0);
    assert(mock.write_count == 6);
    mock.read_ret = 0;
    assert(nt37280_lh568wf3_ed01_bl_get_brightness(&bl) == -ENODATA);
    mock.read_ret = -ETIMEDOUT;
    assert(nt37280_lh568wf3_ed01_bl_get_brightness(&bl) == -ETIMEDOUT);
    assert(nt37280_lh568wf3_ed01_unprepare(&ctx.panel) == 0);
    assert(!ctx.io_ready && mock.supplies == 0 && mock.off == 1);
    assert(nt37280_lh568wf3_ed01_bl_update_status(&bl) == 0);
    assert(nt37280_lh568wf3_ed01_bl_get_brightness(&bl) == 0);
    assert(mock.write_count == 6 && mock.read_count == 4 && !ctx.brightness_valid);

    /* A sysfs update arrives while the panel sequence still owns io_lock. */
    memset(&mock, 0, sizeof(mock));
    hold_on = true;
    pthread_t prep, write;
    assert(pthread_create(&prep, NULL, prepare_thread, &ctx.panel) == 0);
    pthread_mutex_lock(&gate);
    while (!entered_on)
        pthread_cond_wait(&ready, &gate);
    pthread_mutex_unlock(&gate);
    assert(pthread_create(&write, NULL, write_thread, &bl) == 0);
    pthread_mutex_lock(&gate);
    while (!writer_waiting)
        pthread_cond_wait(&ready, &gate);
    assert(!writer_finished);
    release_on = true;
    pthread_cond_broadcast(&ready);
    pthread_mutex_unlock(&gate);
    assert(pthread_join(prep, NULL) == 0);
    assert(pthread_join(write, NULL) == 0);
    assert(mock.write_count == 1 && mock.last_brightness == 1024 && ctx.io_ready);
    assert(nt37280_lh568wf3_ed01_unprepare(&ctx.panel) == 0);
    assert(!ctx.io_ready && mock.supplies == 0);
    puts("PASS: deferred and deduplicated brightness, exact read width, retry, error unwind, blanking,"
         " concurrent prepare/write");
    return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    c = pathlib.Path(tmp) / "lifecycle.c"
    exe = pathlib.Path(tmp) / "lifecycle"
    c.write_text(prefix + "\n".join(function(name) for name in (
        "prepare", "unprepare", "bl_update_status", "bl_get_brightness")) + tests)
    subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                    "-pthread", str(c), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True, timeout=10)
