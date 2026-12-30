#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,v) ((x)=(v))
#include <stdio.h>
#include <string.h>
#define IMX363_NUM_SUPPLIES 8
struct device{ int _; };
struct regulator_bulk_data { int consumer; const char *supply; };
struct imx363{ bool flame_wide; bool flame_power_fault; bool flame_clk_on; unsigned flame_rails_on; int reset_gpio,clk; struct regulator_bulk_data supplies[8]; };
static unsigned mask; static int ef,df,cf,clk,reset,tests,post_enables;
static int regulator_enable(int i){assert(mask==(1u<<i)-1);if(ef==i){ef=-1;return -1;}mask|=1u<<i; post_enables++; return 0;}
static int regulator_disable(int i){assert(mask==(2u<<i)-1);if(df==i){df=-1;return -2;}mask&=~(1u<<i);return 0;}
static void gpiod_set_value_cansleep(int pin,int v){(void)pin;assert(!v || mask==255);reset=v;}
static void usleep_range(int low,int high){assert(low==1000 || low==10000);assert(high>low);}
static int clk_prepare_enable(int arg){(void)arg;assert(reset && !clk && mask==255);if(cf){cf=0;return -3;}clk=1;return 0;}
static void clk_disable_unprepare(int arg){(void)arg;assert(clk);clk=0;}
static int dev_err_probe(struct device *dev,int ret,const char *fmt,...){(void)dev;(void)fmt;return ret;}
#define dev_err(dev,...) ((void)dev)
static bool imx363_access_ok(const struct imx363 *imx363)
{
	return !imx363->flame_wide ||
	       (!READ_ONCE(imx363->flame_power_fault) &&
		imx363->flame_clk_on &&
		imx363->flame_rails_on == IMX363_NUM_SUPPLIES);
}

static int flame_wide_disable_rails(struct imx363 *imx363, struct device *dev)
{
	while (imx363->flame_rails_on) {
		struct regulator_bulk_data *rail =
			&imx363->supplies[imx363->flame_rails_on - 1];
		int ret;

		ret = regulator_disable(rail->consumer);
		if (ret)
			return dev_err_probe(dev, ret, "failed to disable %s\n", rail->supply);
		imx363->flame_rails_on--;
	}
	return 0;
}

static int flame_wide_power_on(struct imx363 *imx363, struct device *dev)
{
	int ret;

	if (READ_ONCE(imx363->flame_power_fault))
		return -EIO;

	/* Do not use regulator_bulk_enable(): it may enable rails in parallel. */
	while (imx363->flame_rails_on < IMX363_NUM_SUPPLIES) {
		struct regulator_bulk_data *rail =
			&imx363->supplies[imx363->flame_rails_on];

		ret = regulator_enable(rail->consumer);
		if (ret) {
			dev_err_probe(dev, ret, "failed to enable %s\n", rail->supply);
			goto unwind;
		}
		imx363->flame_rails_on++;
	}
	gpiod_set_value_cansleep(imx363->reset_gpio, 1);
	usleep_range(1000, 1500);
	ret = clk_prepare_enable(imx363->clk);
	if (!ret) {
		imx363->flame_clk_on = true;
		usleep_range(10000, 11000);
		return 0;
	}
	dev_err_probe(dev, ret, "failed to enable wide camera clock\n");
	gpiod_set_value_cansleep(imx363->reset_gpio, 0);
	usleep_range(1000, 1500);
unwind:
	if (flame_wide_disable_rails(imx363, dev)) {
		WRITE_ONCE(imx363->flame_power_fault, true);
		dev_err(dev, "wide camera rollback incomplete; access blocked\n");
	}
	return ret;
}

static int flame_wide_power_off(struct imx363 *imx363, struct device *dev,
				bool runtime_suspend)
{
	int ret;

	/* A previous incomplete unwind already asserted reset, stopped the
	 * clock and retained the uncertain supply prefix. No forced retry.
	 */
	if (READ_ONCE(imx363->flame_power_fault))
		return imx363->flame_rails_on ? -EIO : 0;

	if (imx363->flame_clk_on) {
		clk_disable_unprepare(imx363->clk);
		imx363->flame_clk_on = false;
		usleep_range(1000, 1500);
	}
	gpiod_set_value_cansleep(imx363->reset_gpio, 0);
	usleep_range(1000, 1500);
	ret = flame_wide_disable_rails(imx363, dev);
	if (ret && runtime_suspend) {
		/* Runtime PM retains the active state on suspend error.
		 * Preserve the old one-time recovery path. If recovery
		 * itself fails, the PM state is not proof of ready rails.
		 */
		if (flame_wide_power_on(imx363, dev)) {
			WRITE_ONCE(imx363->flame_power_fault, true);
			dev_err(dev, "wide camera suspend recovery failed; access blocked\n");
		}
	} else if (ret) {
		WRITE_ONCE(imx363->flame_power_fault, true);
	}
	return ret;
}


static void fresh(struct imx363 *c){
 memset(c,0,sizeof(*c));c->flame_wide=true;mask=0;clk=reset=cf=post_enables=0;ef=df=-1;
 for(unsigned i=0;i<8;i++)c->supplies[i].consumer=i;
 assert(!imx363_access_ok(c));
}
int main(void){
 struct imx363 c; struct device d={0};int i,n; unsigned int m;
 fresh(&c);assert(!flame_wide_power_on(&c,&d));assert(imx363_access_ok(&c)&&mask==255&&clk&&reset);
 assert(!flame_wide_power_off(&c,&d,1));assert(!mask&&!reset&&!clk&&!imx363_access_ok(&c)&&!c.flame_power_fault);
 tests++;
 for(i=0;i<8;i++){fresh(&c);ef=i;assert(flame_wide_power_on(&c,&d)<0);assert(!mask&&!reset&&!clk&&!c.flame_power_fault&&!imx363_access_ok(&c));tests++;}
 fresh(&c);cf=1;assert(flame_wide_power_on(&c,&d)<0&&!mask&&!clk&&!reset&&!c.flame_power_fault&&!imx363_access_ok(&c));tests++;
 for(i=0;i<8;i++){
   fresh(&c);assert(!flame_wide_power_on(&c,&d));df=i;n=post_enables;
   assert(flame_wide_power_off(&c,&d,0)<0&&c.flame_power_fault&&mask==(2u<<i)-1&&!clk&&!reset&&!imx363_access_ok(&c));m=mask;
   assert(flame_wide_power_off(&c,&d,0)==-EIO&&flame_wide_power_on(&c,&d)==-EIO&&mask==m&&post_enables==n);tests++;
 }
 for(i=0;i<8;i++){
   fresh(&c);assert(!flame_wide_power_on(&c,&d));df=i;
   assert(flame_wide_power_off(&c,&d,1)<0&&mask==255&&clk&&reset&&!c.flame_power_fault&&imx363_access_ok(&c));
   assert(!flame_wide_power_off(&c,&d,0)&&!mask&&!clk&&!reset);tests++;
 }
 for(i=0;i<8;i++){
   fresh(&c);assert(!flame_wide_power_on(&c,&d));df=i;cf=1;
   assert(flame_wide_power_off(&c,&d,1)<0&&!mask&&!clk&&!reset&&c.flame_power_fault&&!imx363_access_ok(&c));
   n=post_enables;assert(flame_wide_power_on(&c,&d)==-EIO&&!flame_wide_power_off(&c,&d,0)&&post_enables==n&&!mask);tests++;
 }
 for(i=1;i<8;i++){
   fresh(&c);ef=i;df=i-1;assert(flame_wide_power_on(&c,&d)<0&&mask==(1u<<i)-1&&!clk&&!reset&&c.flame_power_fault&&!imx363_access_ok(&c));
   n=post_enables;m=mask;assert(flame_wide_power_off(&c,&d,0)==-EIO&&flame_wide_power_on(&c,&d)==-EIO&&m==mask&&post_enables==n);tests++;
 }
 assert(tests==41);printf("%d/41: normal, 8 rail failures, clock, successful/failed restore, retained prefix, fault blocks all future access and retry\n",tests);
}
