// SPDX-License-Identifier: GPL-2.0-only
#include <linux/fb.h>
#include <stdint.h>
#include <sys/mman.h>
#include "glyphs.h"
#define W8 1080
#define H8 2280
static uint32_t screen8[H8][W8];
static void box8(int x,int y,int w,int h,uint32_t col){
    for(int j=y;j<y+h;j++)for(int i=x;i<x+w;i++)
        if((unsigned)i<W8&&(unsigned)j<H8)screen8[j][i]=0xff000000|col;
}
static void type8(int x,int y,int scale,const char *s,uint32_t col){
    for(;*s;s++){
        unsigned ch=(unsigned char)*s;
        if(ch<32||ch>126)continue;
        const unsigned char *g=glyphs[ch-32];
        for(int j=0;j<64;j++)for(int i=0;i<52;i++){
            int a=g[1+j*52+i];if(!a)continue;
            int yy=y+(j*scale)/2,xx=x+(i*scale)/2;
            for(int v=0;v<(scale+1)/2;v++)for(int u=0;u<(scale+1)/2;u++){
                if((unsigned)(yy+v)>=H8||(unsigned)(xx+u)>=W8)continue;
                uint32_t *p=&screen8[yy+v][xx+u],c=0xff000000;
                for(int b=0;b<=16;b+=8)c|=((((col>>b)&255)*a+((*p>>b)&255)*(255-a))/255)<<b;
                *p=c;
            }
        }
        x+=g[0]*scale/2;
    }
}
static int val8(const char *s,const char *k){
    const char *p=strstr(s,k);
    if(!p)return -9999;
    p+=strlen(k);
    return (*p=='-'||(*p>='0'&&*p<='9'))?atoi(p):-9999;
}
static void paint8(int left,const char *scan,const char *sample,const char *gpu){
    const uint32_t mint=0x86efce,muted=0xadc0c9,white=0xf4f8ff;
    box8(0,0,W8,H8,0x0b121c);
    box8(68,104,15,41,mint);
    type8(110,94,2,"FLAME  /  LINUX 6.18",mint);
    type8(930,94,2,"08",muted);
    type8(66,195,4,"Pixel 4",white);
    type8(70,348,2,"Temporary boot",muted);
    const char *labels[]={"GPU firmware","GPU identifier","System mounts","Binder protocol","Android init RPC","ART exit code","Touch contacts"};
    int vals[]={val8(scan,"gpu_fw="),val8(gpu,"gpu_id="),val8(scan,"joined="),val8(scan,"ram_binder="),
        strstr(scan,"init_rpc=ok")?1:(strstr(scan,"init_rpc=failed")?0:-9999),val8(scan,"dalvik="),val8(sample,"contacts=")};
    int expected[]={0,640,15,8,1,0,0};
    for(int i=0;i<7;i++){
        int y=498+i*185;
        box8(64,y,952,168,0x15222f);
        type8(104,y+51,2,labels[i],white);
        char tmp[32];int n=vals[i];
        int ok=i==6?n>=0:n==expected[i];
        if(n==-9999)strcpy(tmp,"...");
        else if(i==6||i==5||i==3||i==1)snprintf(tmp,sizeof tmp,"%d",n);
        else strcpy(tmp,ok?(i==2?"4 / 4":"OK"):"FAIL");
        type8(792,y+51,2,tmp,n==-9999?muted:(ok?mint:0xffb487));
    }
    char s[64];snprintf(s,sizeof s,"Restart in %d s",left);
    type8(68,1900,2,s,white);
    box8(68,2004,944,12,0x304350);
    box8(68,2004,944*(60-left)/60,12,mint);
    type8(68,2075,2,"Read-only storage",muted);
}
static void show8(int left,const char *scan,const char *sample,const char *gpu){
    static int fd=-1;
    static struct fb_fix_screeninfo f;
    if(fd<0){
        fd=open("/dev/fb0",O_RDWR|O_CLOEXEC);
        if(fd<0)return;
        struct fb_var_screeninfo v;
        if(ioctl(fd,FBIOGET_VSCREENINFO,&v)||ioctl(fd,FBIOGET_FSCREENINFO,&f)||
           v.xres!=W8||v.yres!=H8||v.bits_per_pixel!=32||v.xoffset||v.yoffset||
           v.red.offset!=16||v.green.offset!=8||v.blue.offset||f.line_length<4*W8||
           f.smem_len<(uint64_t)f.line_length*H8){close(fd);fd=-1;return;}
    }
    paint8(left,scan,sample,gpu);
    if(f.line_length==W8*4){
        if(pwrite(fd,screen8,sizeof screen8,0)!=(ssize_t)sizeof screen8)return;
    }else for(int y=0;y<H8;y++)
        if(pwrite(fd,screen8[y],4*W8,(off_t)y*f.line_length)!=4*W8)return;
}
