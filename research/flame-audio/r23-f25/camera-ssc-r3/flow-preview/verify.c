#include <stdio.h>
#include "src/yuv.c"
#include <assert.h>
int main(){ jint tone[256];for(int i=0;i<256;i++)tone[i]=298*(i-16)+128;
 uint8_t y[]={16,235,0,0,81,145,0,0},c[]={128,128};
 jint a[4],b[4];
 assert(valid(2,2,4,1,6)&&!valid(2,2,4,1,5));
 rgb(2,2,y,4,1,c,1,1,c+1,1,1,a,tone,0,0);
 assert((unsigned)a[0]==0xff000000&&(unsigned)a[1]==0xffffffff&&a[2]!=a[3]);
 c[0]=90;c[1]=240;rgb(2,2,y,4,1,c,2,2,c+1,2,2,b,tone,0,0);
 assert((unsigned)b[2]==0xffff0000);
 puts("YUV test ok");
}
