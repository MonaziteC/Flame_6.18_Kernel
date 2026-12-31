/* SPDX-License-Identifier: LGPL-2.1-or-later */
#include "flame_media.h"
#include <libyuv/scale.h>
#include <algorithm>
#include <cassert>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <jpeglib.h>
#include <vector>
#include <array>
#include <limits>
using Byte=uint8_t;
constexpr Byte canary=0x5a;
struct Frame {
 unsigned w,h,ys,uvs;
 std::vector<Byte> y,uv;
 Frame(unsigned w_,unsigned h_,unsigned ys_,unsigned uvs_):
   w(w_),h(h_),ys(ys_),uvs(uvs_),y(size_t(ys)*h+32,canary),uv(size_t(uvs)*h/2+32,canary){}
 FlameNvSource source()const {return {{y.data(),uv.data()},{size_t(ys)*h, size_t(uvs)*h/2},{ys,uvs},w,h};}
 FlameNvDestination dest(unsigned order){return {{y.data(),uv.data()},{size_t(ys)*h,size_t(uvs)*h/2},{ys,uvs},w,h,order};}
 void texture(unsigned phase){
  for(unsigned row=0;row<h;row++)for(unsigned x=0;x<w;x++)y[row*ys+x]=16+((x/17+row/19+phase*37)%215);
  for(unsigned row=0;row<h/2;row++)for(unsigned x=0;x<w;x+=2){
   uv[row*uvs+x]=40+((x/31+row/33+phase*13)%132);
   uv[row*uvs+x+1]=60+((x/23+row/29+phase*23)%140);
  }
 }
 void intact()const {
  for(unsigned row=0;row<h;row++) assert(std::all_of(y.begin()+row*ys+w,y.begin()+(row+1)*ys,[](auto v){return v==canary;}));
  for(unsigned row=0;row<h/2;row++)assert(std::all_of(uv.begin()+row*uvs+w,uv.begin()+(row+1)*uvs,[](auto v){return v==canary;}));
  for(auto i=y.end()-32;i!=y.end();++i)assert(*i==canary);
  for(auto i=uv.end()-32;i!=uv.end();++i)assert(*i==canary);
 }
};
static void jpeg_roundtrip(Frame &frame){
 auto s=frame.source();
 std::vector<Byte> dst(8u*1024*1024+32,canary);
 size_t used=0;const uint8_t exif[]={'E','x','i','f',0,0,'I','I',42,0,8,0,0,0,0,0,0,0,0,0};
 int rc=flame_nv12_jpeg(&s,dst.data()+16,dst.size()-32,95,exif,sizeof(exif),&used);
 assert(rc==0&&used>1024&&used<dst.size()-32);
 for(unsigned i=0;i<16;i++)assert(dst[i]==canary&&dst[dst.size()-1-i]==canary);
 assert(dst[16]==0xff&&dst[17]==0xd8&&dst[16+used-2]==0xff&&dst[16+used-1]==0xd9);
 assert(std::search(dst.begin()+16,dst.begin()+16+used,exif,exif+sizeof(exif))!=dst.begin()+16+used);
 jpeg_decompress_struct c={};jpeg_error_mgr err={};
 c.err=jpeg_std_error(&err);jpeg_create_decompress(&c);jpeg_mem_src(&c,dst.data()+16,used);
 assert(jpeg_read_header(&c,TRUE)==JPEG_HEADER_OK);
 assert(c.image_width==frame.w&&c.image_height==frame.h);
 assert(c.comp_info[0].h_samp_factor==2&&c.comp_info[0].v_samp_factor==2);
 c.out_color_space=JCS_RGB;jpeg_start_decompress(&c);
 std::vector<Byte> row(frame.w*3);JSAMPROW scan[]={row.data()};
 unsigned mn=255,mx=0;
 while(c.output_scanline<c.output_height){assert(jpeg_read_scanlines(&c,scan,1)==1);for(auto v:row){mn=std::min(mn,unsigned(v));mx=std::max(mx,unsigned(v));}}
 assert(mx-mn>30);assert(jpeg_finish_decompress(&c));jpeg_destroy_decompress(&c);
 std::array<Byte,96> small;small.fill(canary);used=17;
 assert(flame_nv12_jpeg(&s,small.data()+16,64,95,nullptr,0,&used)==-ENOSPC&&used==0);
 for(unsigned i=0;i<16;i++)assert(small[i]==canary&&small[small.size()-1-i]==canary);
}
int main(){
 const std::array<std::array<unsigned,2>,15> dims={{{320,240},{640,480},{1280,720},{1280,960},{1600,1200},{1920,1080},{800,600},{960,720},{1024,768},{1440,1080},{1920,1440},{960,540},{1024,576},{1600,900},{4024,3024}}};
 Frame input(4024,3024,4032,4096);
 auto source=input.source();
 for(auto size:dims){
  unsigned ow=size[0],oh=size[1];unsigned ys=(ow+63u)&~63u,uvs=ys+32;
  Frame nv12(ow,oh,ys+64,uvs),nv21(ow,oh,ys+64,uvs),expected(ow,oh,ys+64,uvs);
  input.texture(1);auto a=nv12.dest(0),b=nv21.dest(1);
  unsigned cw=input.w,ch=input.h;
  if(uint64_t(cw)*oh>uint64_t(ch)*ow)cw=(uint64_t(ch)*ow/oh)&~1u;
  else if(uint64_t(cw)*oh<uint64_t(ch)*ow)ch=(uint64_t(cw)*oh/ow)&~1u;
  unsigned x=((input.w-cw)/2)&~1u,y=((input.h-ch)/2)&~1u;
  assert(ow<=cw&&oh<=ch&&x+cw<=input.w&&y+ch<=input.h);
  // Independent known-size center crop followed by real libyuv.
  if(cw==ow&&ch==oh){
    for(unsigned r=0;r<oh;r++)memcpy(expected.y.data()+r*expected.ys,input.y.data()+(y+r)*input.ys+x,ow);
    for(unsigned r=0;r<oh/2;r++)memcpy(expected.uv.data()+r*expected.uvs,input.uv.data()+(y/2+r)*input.uvs+x,ow);
  } else assert(libyuv::NV12Scale(input.y.data()+y*input.ys+x,input.ys,input.uv.data()+(y/2)*input.uvs+x,input.uvs,cw,ch,expected.y.data(),expected.ys,expected.uv.data(),expected.uvs,ow,oh,libyuv::kFilterBilinear)==0);
  assert(flame_nv12_scale(&source,&a)==0&&flame_nv12_scale(&source,&b)==0);
  assert(nv12.y==expected.y&&nv12.uv==expected.uv&&nv21.y==nv12.y);
  for(unsigned r=0;r<oh/2;r++)for(unsigned j=0;j<ow;j+=2){assert(nv21.uv[r*nv21.uvs+j]==nv12.uv[r*nv12.uvs+j+1]);assert(nv21.uv[r*nv21.uvs+j+1]==nv12.uv[r*nv12.uvs+j]);}
  nv12.intact();nv21.intact();input.intact();
  auto old=nv12.y;
  input.texture(2);assert(flame_nv12_scale(&source,&a)==0&&nv12.y!=old);
  nv12.intact();input.intact();
  auto bad=a;bad.length[0]=size_t(a.stride[0])*(oh-1)+ow-1;assert(flame_nv12_scale(&source,&bad)==-EINVAL);
  bad=a;bad.stride[1]=ow-1;assert(flame_nv12_scale(&source,&bad)==-EINVAL);
  bad=a;bad.plane[1]=bad.plane[0];assert(flame_nv12_scale(&source,&bad)==-EINVAL);
  jpeg_roundtrip(nv12);
  printf("PASS %ux%u crop=%ux%u@%u,%u stride=%u/%u NV12+NV21 nonconstant pixel agreement, second frame changes, JPEG decode + bounded reject\n",ow,oh,cw,ch,x,y,nv12.ys,nv12.uvs);fflush(stdout);
 }
}
