/* SPDX-License-Identifier: LGPL-2.1-or-later */
#include "flame_media.h"
#include <algorithm>
#include <cassert>
#include <cerrno>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <jpeglib.h>
#include <vector>

struct Yuv {
 unsigned w,h,stride;
 std::vector<uint8_t> y,uv;
 Yuv(unsigned w,unsigned h,unsigned stride,uint8_t val=0x7a):w(w),h(h),stride(stride),
 y((size_t)stride*h,val),uv((size_t)stride*h/2,val){}
 FlameNvSource source()const{return {{y.data(),uv.data()},{y.size(),uv.size()},{stride,stride},w,h};}
 FlameNvDestination dest(unsigned order){return {{y.data(),uv.data()},{y.size(),uv.size()},{stride,stride},w,h,order};}
 void color(unsigned yy,unsigned cb,unsigned cr){
  for(unsigned r=0;r<h;r++)memset(y.data()+(size_t)r*stride,yy,w);
  for(unsigned r=0;r<h/2;r++)for(unsigned x=0;x<w;x+=2){uv[(size_t)r*stride+x]=cb;uv[(size_t)r*stride+x+1]=cr;}
 }
 bool equals(unsigned yy,unsigned c0,unsigned c1,int tolerance=0)const{
  for(unsigned r=0;r<h;r++){
   for(unsigned x=0;x<w;x++)if(y[(size_t)r*stride+x]!=yy)return false;
   for(unsigned x=w;x<stride;x++)if(y[(size_t)r*stride+x]!=0x7a)return false;
  }
  for(unsigned r=0;r<h/2;r++){
   for(unsigned x=0;x<w;x+=2)if(std::abs((int)uv[(size_t)r*stride+x]-(int)c0)>tolerance||std::abs((int)uv[(size_t)r*stride+x+1]-(int)c1)>tolerance)return false;
   for(unsigned x=w;x<stride;x++)if(uv[(size_t)r*stride+x]!=0x7a)return false;
  }
  return true;
 }
};
static void decode(const uint8_t *p,size_t sz,unsigned w,unsigned h)
{
 jpeg_decompress_struct c={};jpeg_error_mgr j={};
 c.err=jpeg_std_error(&j);jpeg_create_decompress(&c);
 jpeg_mem_src(&c,p,sz);assert(jpeg_read_header(&c,TRUE)==JPEG_HEADER_OK);
 assert(c.image_width==w&&c.image_height==h);
 assert(c.comp_info[0].h_samp_factor==2&&c.comp_info[0].v_samp_factor==2);
 c.out_color_space=JCS_RGB;jpeg_start_decompress(&c);
 std::vector<uint8_t> row(w*3);JSAMPROW lines[]={row.data()};
 while(c.output_scanline<c.output_height){
  assert(jpeg_read_scanlines(&c,lines,1)==1);
  for(unsigned x=0;x<w;x++){
   assert(std::abs((int)row[x*3]-221)<=3&&std::abs((int)row[x*3+1]-120)<=3&&std::abs((int)row[x*3+2]-28)<=3);
  }
 }
 assert(jpeg_finish_decompress(&c));jpeg_destroy_decompress(&c);
}
int main(){
 Yuv src(18,10,32);src.color(140,65,186);
 Yuv d1(8,8,16),d2(8,8,24);
 auto s=src.source();auto a=d1.dest(0),b=d2.dest(1);
 assert(!flame_nv12_scale(&s,&a)&&d1.equals(140,65,186,2));
 assert(!flame_nv12_scale(&s,&b)&&d2.equals(140,186,65,2));
 Yuv exact(18,10,40);auto direct=exact.dest(1);assert(!flame_nv12_scale(&s,&direct)&&exact.equals(140,186,65));
 printf("PASS mapper output NV12+NV21 true strides, aspect crop, exact copy, padding unchanged\n");
 auto bad=a;bad.stride[1]=7;assert(flame_nv12_scale(&s,&bad)==-EINVAL);
 bad=a;bad.length[1]=1;assert(flame_nv12_scale(&s,&bad)==-EINVAL);
 bad=a;bad.plane[1]=bad.plane[0];assert(flame_nv12_scale(&s,&bad)==-EINVAL);
 printf("PASS short/bad stride/overlap outputs rejected\n");
 const uint8_t exif[]={'E','x','i','f',0,0,'I','I',42,0,8,0,0,0,0,0,0,0,0,0};
 std::vector<uint8_t> jpeg(65536+32,0x95);size_t size=0;
 assert(!flame_nv12_jpeg(&s,jpeg.data()+16,65536,95,exif,sizeof(exif),&size)&&size>100);
 assert(!memcmp(jpeg.data()+16,"\xff\xd8",2));
 assert(jpeg[size+14]==0xff&&jpeg[size+15]==0xd9);
 for(unsigned i=0;i<16;i++)assert(jpeg[i]==0x95&&jpeg[jpeg.size()-1-i]==0x95);
 assert(std::search(jpeg.begin()+16,jpeg.begin()+16+size,exif,exif+sizeof(exif))!=jpeg.begin()+16+size);
 decode(jpeg.data()+16,size,18,10);
 printf("PASS actual JPEG encode+decode 18x10 non-MCU-aligned, EXIF APP1, padding canaries, %zu bytes\n",size);
 std::vector<uint8_t> tiny(96,0x9a);
 assert(flame_nv12_jpeg(&s,tiny.data()+16,64,95,nullptr,0,&size)==-ENOSPC&&size==0);
 for(unsigned i=0;i<16;i++)assert(tiny[i]==0x9a&&tiny[tiny.size()-1-i]==0x9a);
 auto shortsrc=s;shortsrc.length[0]=1;
 assert(flame_nv12_jpeg(&shortsrc,jpeg.data()+16,65536,95,nullptr,0,&size)==-EINVAL&&size==0);
 assert(flame_nv12_jpeg(&s,jpeg.data()+16,65536,0,nullptr,0,&size)==-EINVAL);
 assert(flame_nv12_jpeg(&s,jpeg.data()+16,65536,95,exif,5,&size)==-EINVAL);
 printf("PASS fixed-capacity JPEG out-of-space returns ENOSPC, no realloc/abort; bad source/quality/EXIF rejected\n");
 Yuv big(4024,3024,4032);big.color(140,65,186);auto bs=big.source();
 std::vector<uint8_t> out(8*1024*1024);
 assert(!flame_nv12_jpeg(&bs,out.data(),out.size(),95,nullptr,0,&size));
 decode(out.data(),size,big.w,big.h);
 printf("PASS actual 4024x3024 JPEG full decode, padded strides, %zu bytes\n",size);
 return 0;
}
