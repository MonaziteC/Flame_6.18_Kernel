#include <v4l2_codec2/v4l2/V4L2Decoder.h>
using namespace android;
using Status=VideoDecoder::DecodeStatus;
std::unique_ptr<ConstBitstreamBuffer> au(int id,uint8_t value,bool bad=false){auto b=std::make_unique<ConstBitstreamBuffer>();b->id=id;b->dmabuf.data={0xdd,0xdd,0xdd,value,2,3,4};b->dmabuf.bad=bad;b->offset=b->dmabuf.offset();b->size=b->dmabuf.size();return b;}
void one(int mode){gBadCopy=mode==1;gBadFrame=mode==2;gDrcTwice=mode==3;gStreamoffFail=mode==4;gNoLast=mode==6;gCopies=gQbuf=gCloses=gOpens=0;auto runner=std::make_shared<base::SequencedTaskRunner>();int n=0,err=0,done=0,frames=0;
 auto dec=V4L2Decoder::Create(1,VideoCodec::H264,262144,6,[runner](const ui::Size&,HalPixelFormat,size_t){return std::make_unique<VideoFramePool>(runner);},[&](std::unique_ptr<VideoFrame> f){assert(f->val==55+f->id);++frames;},[&]{++err;},runner,false);assert(dec);
 dec->decode(au(0,55,mode==5),[&](Status s){if(s==Status::kOk)++n;});
 if(mode!=5){dec->decode(au(mode==7?0:1,56),[&](Status s){if(s==Status::kOk)++n;});dec->drain([&](Status s){if(s==Status::kOk)++done;});}
 for(int i=0;i<100&&runner->run();++i){}
 if(mode==0){assert(!err&&done==1&&frames==2&&gCopies==2&&n==2&&gQbuf==2&&gCloses==1&&gOpens==1&&gInputValue==56);dec->decode(au(0,55),[&](Status){});assert(gOpens==2);dec->flush();}
 else if(mode==6){assert(!err&&done==0&&frames==2);dec->flush();assert(!done);}
 else {assert(err==1&&done==0);if(mode==5)assert(gQbuf==0);if(mode==1||mode==2||mode==3)assert(frames==0);}
 printf("mode %d PASS (frames=%d, errors=%d, drain=%d)\n",mode,frames,err,done);
}
int main(){for(int mode=0;mode<8;mode++)one(mode);puts("ACTUAL SOURCE / mock C2 and driver boundaries: 8 cases passed");}
