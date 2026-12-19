#include "../gbm-independent/transport.h"
#include "linear.cpp"
#include <cstdio>
extern "C" int mapper_frame(int fd,uint32_t width,uint32_t height,uint32_t pitch,uint32_t color) {
    AIMapper *api=nullptr;
#define CHECK(x) do { if(!(x)){fprintf(stderr,"mapper failure at %d errno=%d\n",__LINE__,errno);return -1;} }while(0)
    CHECK(AIMapper_loadIMapper(&api)==ok && api->version==AIMAPPER_VERSION_5);
    auto &m=api->v5;
    H h{};
    const uint64_t bytes=uint64_t(pitch)*height;
    CHECK(!flame::supported(width,height,2,1,0x33));
    CHECK(!flame::supported(width,height,1,1,0x433));
    CHECK(!flame::pack(h,fd,color,width,height,pitch,bytes-1,0x33));
    CHECK(!flame::pack(h,fd,color,width,height,pitch-1,bytes,0x33));
    CHECK(flame::pack(h,fd,color,width,height,pitch,bytes,0x33));
    CHECK(h.numInts==ints && h.numFds==1 && h.fds[0]==fd);
    if(color==0xffdda020u) {
        h.fds[1]=memfd_create("mapper-test",MFD_CLOEXEC);
        CHECK(h.fds[1]>=0 && ftruncate(h.fds[1],4096)==0);
        h.reserved_region_size=4096;h.total_size+=4096;
        h.numFds++;h.numInts--;
    }
    B a=nullptr,b=nullptr;
    h.usage=0x433;CHECK(m.importBuffer(&h,&a)==bad&&!a);
    h.usage=0x33;h.format_modifier=1;CHECK(m.importBuffer(&h,&a)==bad&&!a);
    h.format_modifier=0;h.strides[0]--;CHECK(m.importBuffer(&h,&a)==bad&&!a);
    h.strides[0]++;
    CHECK(m.importBuffer(&h,&a)==ok&&m.importBuffer(&h,&b)==ok&&a!=b);
    uint32_t nf,ni;
    CHECK(m.getTransportSize(a,&nf,&ni)==ok&&nf==uint32_t(h.numFds)&&ni==uint32_t(h.numInts));
    if(nf==2)close(h.fds[1]);
    char planes[640]={};
    int count=m.getStandardMetadata(a,15,planes,sizeof planes);
    CHECK(count>64 && count<=640);
    uint64_t tail[8];memcpy(tail,planes+count-64,64);
    CHECK(!tail[0]&&tail[1]==32&&tail[2]==pitch&&tail[3]==width&&tail[4]==height&&
          tail[5]==uint64_t(pitch)*height&&tail[6]==1&&tail[7]==1);
    printf("FLAME_LAYOUT_RGBA fds=%u row=%u bytes=%u\n",nf,pitch,h.sizes[0]);
    char meta[128]={};
    int n=m.getStandardMetadata(a,23,nullptr,0);
    CHECK(n>4 && n<=128 && m.getStandardMetadata(a,23,meta,n)==n);
    uint32_t stride;memcpy(&stride,meta+n-4,4);
    CHECK(stride*4==pitch);
    void *ptr=nullptr;
    ARect full{0,0,int(width),int(height)};
    CHECK(m.lock(a,0x30,{0,0,int(width)+1,int(height)},-1,&ptr)==invalid);
    CHECK(m.lock(a,0x30,full,-1,&ptr)==ok);
    CHECK(m.freeBuffer(a)==busy);
    auto pixels=static_cast<uint32_t*>(ptr);
    for(uint32_t y=0;y<height;y++)
        for(uint32_t x=0;x<width;x++)pixels[y*stride+x]=color;
    int fence=0;
    CHECK(m.unlock(a,&fence)==ok&&fence==-1);
    CHECK(m.freeBuffer(a)==ok);
    CHECK(m.lock(b,3,full,-1,&ptr)==ok);
    pixels=static_cast<uint32_t*>(ptr);
    for(uint32_t y=0;y<height;y++)
        for(uint32_t x=0;x<width;x++)CHECK(pixels[y*stride+x]==color);
    CHECK(m.unlock(b,&fence)==ok&&m.freeBuffer(b)==ok);
    printf("FLAME_MAPPER5_ROUNDTRIP pixels=%u stride=%u\n",width*height,stride);
    return 0;
}
