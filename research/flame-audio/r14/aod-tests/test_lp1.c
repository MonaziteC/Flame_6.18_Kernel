#include <stdbool.h>
#include <errno.h>
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "panel-lg-nt37280-flame-lp1.h"

struct fake {
	int n, wait, fail_at, short_at, log_count;
	unsigned char bytes[10][3];
	unsigned int lens[10];
	int log[16];
};

static int tx(void *priv, const unsigned char *bytes, unsigned int len)
{
	struct fake *f = priv;
	int n = f->n++;
	assert(n < 10 && f->log_count < 16);
	f->log[f->log_count++] = n + 1;
	memcpy(f->bytes[n], bytes, len);
	f->lens[n] = len;
	if (f->fail_at == n + 1)
		return -ETIMEDOUT;
	if (f->short_at == n + 1)
		return (int)len - 1;
	return len;
}

static void delay(void *priv, unsigned int ms)
{
	struct fake *f = priv;
	assert(!f->wait && f->log_count < 16);
	f->wait = ms;
	f->log[f->log_count++] = -(int)ms;
}

static int run(struct fake *f, struct flame_nt37280_lp *lp,
	       enum flame_nt37280_phase want, enum flame_nt37280_lp_bin bin,
	       unsigned int brightness, bool ready, unsigned panel_hz,
	       unsigned host_hz, bool lpm)
{
	const struct flame_nt37280_lp_io io = { f, tx, delay };
	return flame_nt37280_lp_apply(lp, &io, ready, panel_hz, host_hz, lpm,
				      want, bin, brightness);
}

static void expect(struct fake *f, int n, int delay_ms, int cmd,
		   unsigned int brightness)
{
	static const unsigned char common[5][3] = {
		{ 0xff, 0x10 }, { 0x51, 0, 0 }, { 0, 0 }, { 0x2c, 0 }, { 0 }
	};
	static const unsigned int lens[5] = { 2, 3, 1, 2, 1 };
	const unsigned char page[] = { 0xff, 0x10 };
	const unsigned char bl[] = { 0x51, brightness >> 8, brightness & 0xff };
	int i;
	assert(n == 7 && f->n == n && f->wait == delay_ms);
	for (i = 0; i < 5; i++) {
		assert(f->lens[i] == lens[i]);
		if (i == 2)
			assert(f->bytes[i][0] == cmd);
		else
			assert(memcmp(f->bytes[i], common[i], lens[i]) == 0);
		assert(f->log[i] == i + 1);
	}
	assert(f->log[5] == -delay_ms && f->log[6] == 6 && f->log[7] == 7);
	assert(f->lens[5] == 2 && !memcmp(f->bytes[5], page, 2));
	assert(f->lens[6] == 3 && !memcmp(f->bytes[6], bl, 3));
}

int main(void)
{
	int tests = 0, mode, n, kind, b;
	for (b = 0; b < 3; b++) {
		static unsigned int values[] = { 0, 0x6ff, 0xfff };
		struct flame_nt37280_lp lp = { FLAME_NT37280_NORMAL, FLAME_NT37280_LP_OFF };
		struct fake f = { 0 };
		assert(run(&f, &lp, FLAME_NT37280_LP1, b, 0, true,60,60,true)==0);
		assert(lp.phase == FLAME_NT37280_LP1 && lp.bin == (enum flame_nt37280_lp_bin)b);
		expect(&f, 7, 80, 0x39, values[b]);
		tests++;
		memset(&f, 0, sizeof(f));
		assert(run(&f, &lp, FLAME_NT37280_LP1, b, 0, true,60,60,true)==0);
		assert(f.n==0);
		tests++;
		memset(&f,0,sizeof(f));
		assert(run(&f,&lp,FLAME_NT37280_LP1,(b+1)%3,0,true,60,60,true)==0);
		assert(f.n==2 && f.wait==0 && f.bytes[0][0]==0xff &&
		       f.bytes[1][0]==0x51 && lp.bin==(enum flame_nt37280_lp_bin)((b+1)%3));
		tests++;
		memset(&f, 0, sizeof(f));
		assert(run(&f, &lp, FLAME_NT37280_NORMAL, 0, 4079, true,60,60,true)==0);
		assert(lp.phase == FLAME_NT37280_NORMAL);
		expect(&f, 7, 122, 0x38, 4079);
		tests++;
	}
	/* Every partial/failed packet, in both transitions, leaves UNKNOWN. */
	for (mode=0;mode<3;mode++)
	for (n=1;n<=(mode==2 ? 2 : 7);n++)
	for (kind=0;kind<2;kind++) {
		struct flame_nt37280_lp lp = { mode ? FLAME_NT37280_LP1 : FLAME_NT37280_NORMAL, 0 };
		struct fake f = { .fail_at = kind ? 0:n, .short_at = kind ? n:0 };
		enum flame_nt37280_phase want = mode==1 ? FLAME_NT37280_NORMAL: FLAME_NT37280_LP1;
		int ret=run(&f,&lp,want,1,1234,true,60,60,true);
		assert(ret==(kind?-EIO:-ETIMEDOUT));
		assert(f.n==n && lp.phase==FLAME_NT37280_UNCERTAIN);
		memset(&f,0,sizeof(f));
		assert(run(&f,&lp,want,1,1234,true,60,60,true)==-EIO && f.n==0);
		tests+=2;
	}
	/* No guessed LP2, unprepared panel, 90Hz host, or HS write. */
	for (kind=0;kind<9;kind++) {
		struct flame_nt37280_lp lp = { kind==8 ? FLAME_NT37280_OFF:FLAME_NT37280_NORMAL,0 };
		struct fake f={0};
		enum flame_nt37280_phase want=kind==0 ? FLAME_NT37280_OFF:FLAME_NT37280_LP1;
		int r=run(&f,&lp,want,kind==1 ? -1:kind==2 ? 3:0,
		      kind==3 ? 4080:20,kind!=4,kind==5 ? 90:60,
		      kind==6 ? 90:60,kind!=7);
		assert(r<0 && !f.n && !f.wait);
		tests++;
	}
	printf("LP1 / NOLP stock 60Hz payload, bin, 90Hz/preflight and fail-closed tests: %d PASS\n",tests);
	return 0;
}
