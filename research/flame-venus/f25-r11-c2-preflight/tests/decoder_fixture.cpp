/* Host fixture: actual production V4L2Decoder.cpp, explicitly mock Android/driver boundaries. */
#include <v4l2_codec2/v4l2/V4L2Decoder.h>
using namespace android;
using Status=VideoDecoder::DecodeStatus;
std::unique_ptr<ConstBitstreamBuffer> au(int id,uint8_t value,bool bad=false){auto b=std::make_unique<ConstBitstreamBuffer>();b->id=id;b->dmabuf.data={0xdd,0xdd,0xdd,value,2,3,4};b->dmabuf.bad=bad;b->offset=b->dmabuf.offset();b->size=b->dmabuf.size();return b;}
void one(int mode){
 gBadCopy=mode==1;gBadFrame=mode==2;gDrcTwice=mode==3;gStreamoffFail=mode==4;gNoLast=mode==6;
 gCopies=gQbuf=gCloses=gOpens=gCaptureQ=0;gInputValue=0;gTeardown.clear();gEmptyEvents=0;
 gEventEmpty=mode>=8?ENOENT:EAGAIN;gSourceDelay=(mode==8||mode==11||mode==12)?4:0;
 gEventError=mode==9?EIO:0;gBufferError=mode==10;gCaptureMin=mode==13?32:2;
 gOffsetLast=mode==14;gFreeFail=mode==15?2:(mode==16?1:0);gNoEos=mode==17;gUnmapFail=mode==20?1:(mode==21?2:0);
 auto runner=std::make_shared<base::SequencedTaskRunner>();int n=0,err=0,done=0,frames=0,aborted=0,bad=0;
 auto dec=V4L2Decoder::Create(1,VideoCodec::H264,262144,6,[runner](const ui::Size&,HalPixelFormat,size_t){return std::make_unique<VideoFramePool>(runner);},[&](std::unique_ptr<VideoFrame> f){assert(f->val==55+f->id);++frames;},[&]{++err;},runner,false);assert(dec);
 auto callback=[&](Status s){if(s==Status::kOk)++n;else if(s==Status::kAborted)++aborted;else ++bad;};
 auto drain=[&](Status s){if(s==Status::kOk)++done;else if(s==Status::kAborted)++aborted;else ++bad;};
 if(mode==18)runner->failNext=true;
 dec->decode(au(0,55,mode==5),callback);
 if(mode!=5&&mode!=18){
   if(mode==11||mode==12){dec->drain(drain);if(mode==11)dec->decode(au(1,56),callback);else dec->drain(drain);}
   else{dec->decode(au(mode==7?0:1,56),callback);dec->drain(drain);}
 }
 if(mode==19){assert(runner->run());dec->flush();}
 for(int i=0;i<100&&runner->run();++i){}
 if(mode==0||mode==8||mode==13||mode==14){
   assert(!err&&done==1&&frames==2&&gCopies==2&&n==2&&gQbuf==2&&gCloses==1&&gOpens==1&&gInputValue==56);
   assert((gTeardown==std::vector<int>{1,2,6,7,3,4,5}));
   assert(gEmptyEvents>=1);if(mode==8)assert(gEmptyEvents>=4);if(mode==13)assert(gCaptureQ>=32);
   dec->decode(au(0,55),callback);assert(gOpens==2);dec->flush();
 } else if(mode==6||mode==17){assert(!err&&done==0&&frames==2);dec->flush();assert(!done&&aborted);}
 else if(mode==19){assert(!err&&!done&&!frames&&aborted);}
 else {assert(err==1&&done==0);if(mode==5)assert(gQbuf==0);
   if(mode==1||mode==2||mode==3||mode==9||mode==10||mode==11||mode==12||mode==18)assert(frames==0);
   if(mode==4)assert((gTeardown==std::vector<int>{1,5}));
   if(mode==15)assert((gTeardown==std::vector<int>{1,2,6,7,3,4,5}));
   if(mode==16)assert((gTeardown==std::vector<int>{1,2,6,7,3,5}));
   if(mode==11||mode==12)assert(gQbuf==1&&bad>=2);
   if(mode==20||mode==21)assert((gTeardown==std::vector<int>{1,2,6,7,5}));
   if(mode==4||mode==15||mode==16||mode==20||mode==21)assert(!dec->stop());
 }
 printf("mode %d PASS (frames=%d, errors=%d, drain=%d empty-events=%u)\n",mode,frames,err,done,gEmptyEvents);
}
int main(){for(int mode=0;mode<22;mode++)one(mode);puts("ACTUAL SOURCE / mock C2 and driver boundaries: 22 cases passed");}
