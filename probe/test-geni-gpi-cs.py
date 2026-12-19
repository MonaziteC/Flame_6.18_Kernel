"""Host regression for the real GENI GPI chip-select decision and GO TRE bit."""
# SPDX-License-Identifier: GPL-2.0-only
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

src, gpi, types, bitfield = (Path(path).read_text() for path in sys.argv[1:])
gsi = src.split('static int setup_gsi_xfer(', 1)[1].split('\n}', 1)[0]
start = gsi.index('return ret;', gsi.index('ret = get_spi_clk_cfg('))
body = gsi[gsi.index('\n\t}', start) + 3:gsi.index('if (peripheral.cmd & SPI_RX)', start)]
assert 'peripheral.fragmentation' in body, 'no GPI hardware decision found'
frag = re.search(r'^#define FRAGMENTATION\s+[^\n]+', src, re.M).group(0)
go_frag = re.search(r'^#define TRE_SPI_GO_FRAG\s+[^\n]+', gpi, re.M).group(0)
go = gpi.split('static int gpi_create_spi_tre(', 1)[1].split('\n}', 1)[0]
encode = re.search(r'^\s*tre->dword\[0\] = u32_encode_bits\(spi->fragmentation, TRE_SPI_GO_FRAG\);',
                   go, re.M).group(0)
gpi_types = re.search(r'^enum spi_transfer_cmd \{.*?^struct gpi_spi_config \{.*?^\};',
                      types, re.M | re.S).group(0)
bitfield_helpers = bitfield[bitfield.index('static __always_inline u64 field_multiplier('):
                             bitfield.index('#define __MAKE_OP(size)')]

harness = r"""
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#define BIT(n) (1UL << (n))
#ifdef __always_inline
#undef __always_inline
#endif
/* The kernel macro emits companion helpers that this standalone test need not call. */
#define __always_inline inline __attribute__((always_inline, unused))
#define __must_check
typedef uint8_t u8;
typedef uint32_t u32, __u32;
typedef uint64_t u64;
static _Noreturn void __field_overflow(void) { abort(); }
static _Noreturn void __bad_mask(void) { abort(); }
""" + '\n'.join((frag, go_frag, gpi_types, bitfield_helpers)) + r"""
____MAKE_OP(u32,u32,,)
static u32 go_word(struct gpi_spi_config *spi)
{
    struct { u32 dword[4]; } word = { 0 }, *tre = &word;
""" + encode + r"""
    return tre->dword[0];
}
struct node { struct node *next; };
static bool list_is_last(const struct node *n, const struct node *head)
{
    return n->next == head;
}
static __attribute__((noinline)) u32 transfer_go_word(bool last, bool change)
{
    struct gpi_spi_config peripheral = { 0 };
    struct { struct node transfers; } message = { 0 };
    struct { typeof(message) *cur_msg; } controller = { &message }, *spi = &controller;
    struct { bool cs_change; struct node transfer_list; } transfer = {
        change, { last ? &message.transfers : NULL }
    }, *xfer = &transfer;
""" + body + r"""
    return go_word(&peripheral);
}
static int check(bool last, bool change, bool hold)
{
    u32 word = transfer_go_word(last, change);
    if (word != (hold ? TRE_SPI_GO_FRAG : 0)) {
        fprintf(stderr, "last=%d cs_change=%d expected hold=%d got GO word=0x%08x\n",
                last, change, hold, word);
        return 1;
    }
    return 0;
}
int main(void)
{
    int failures = check(false, false, true);
    failures += check(false, true, false);
    /* A single message for each: Citadel header, wait bytes, data. */
    failures += check(true, true, true);
    failures += check(true, true, true);
    failures += check(true, false, false);
    return failures != 0;
}
"""
with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp) / 'geni-gpi-cs'
    subprocess.run([os.environ.get('HOSTCC', 'cc'), '-std=gnu11', '-Wall', '-Wextra',
                    '-Werror', '-x', 'c', '-', '-o', str(exe)], input=harness,
                   text=True, check=True)
    subprocess.run([str(exe)], check=True)
print('GENI GPI: all four CS states and multi-message phase sequence set the actual GO TRE bit')
