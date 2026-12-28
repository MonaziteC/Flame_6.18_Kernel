#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "flame-audio-cal-uapi.h"
static int tests;
static void verify(s32 *v, int want, int len)
{
	struct flame_audio_cal_request r, zero = {0};
	memset(&r, 0xff, sizeof(r));
	int ret = flame_audio_cal_decode_request(FLAME_CAL_SET, v, len, &r);
	tests++;
	if (want) {
		assert(!ret && r.type == 12 && r.media.kind == FLAME_MEDIA_CAL_EMPTY_VOLUME);
		assert(r.extent == 0 && r.fd == v[7] && r.media.acdb_id == v[8] &&
		       r.media.slot == v[5] && r.media.app_type == v[10] &&
		       r.media.volume_index == v[11] && r.media.payload_bytes == 0 &&
		       r.media.dma_buf_fd == -1 && !r.media.epoch);
	} else
		assert(ret < 0 && !memcmp(&r, &zero, sizeof(r)));
}
int main(void)
{
	s32 v[13] = {48, 0, 12, 32, 0, 0, 0, 42, 513, 0, 69936, 0, 0};
	for(int id=513; id<=514; ++id)
	for(int app=69936; app<=69940; app+=4)
	for(int index=0; index<=15; ++index)
	for(int slot=0; slot<=1; ++slot) {
		v[8]=id;v[10]=app;v[11]=index;v[5]=slot;
		verify(v,1,48);
		int fields[]={0,1,3,4,5,6,7,8,9,10,11};
		int bad[]={44,1,31,1,2,1,-1,512,1,69941,16};
		for(int j=0;j<sizeof(fields)/sizeof(fields[0]);j++) {
			int z=v[fields[j]];v[fields[j]]=bad[j];verify(v,0,48);v[fields[j]]=z;
		}
		verify(v,0,44);verify(v,0,52);
		v[6]=-1;verify(v,0,48);v[6]=0;
		v[11]=-1;verify(v,0,48);v[11]=index;
	}
	printf("PASS %d production type12 zero descriptor and negative cases\n",tests);
	return 0;
}
