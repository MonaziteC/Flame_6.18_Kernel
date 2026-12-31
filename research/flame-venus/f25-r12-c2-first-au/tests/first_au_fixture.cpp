/* Actual candidate decoder source with explicitly mocked C2 and V4L2 boundaries.
 * Verify CSD+first original AU bytes, initial prequeue, and consumption/error ownership. */
#include <v4l2_codec2/v4l2/V4L2Decoder.h>
#include <v4l2_codec2/common/FlameFirstAu.h>
#include "fixture_expected.h"
#include <fstream>
using namespace android;
using Status=VideoDecoder::DecodeStatus;
using Bytes=std::vector<uint8_t>;
static Bytes read(const char* p){std::ifstream f(p,std::ios::binary);assert(f);return Bytes(std::istreambuf_iterator<char>(f),{});}
static std::unique_ptr<ConstBitstreamBuffer> au(int id,const Bytes& bytes,bool frame=true,bool bad=false){auto b=std::make_unique<ConstBitstreamBuffer>();b->id=id;b->dmabuf.data={0xdd,0xdd,0xdd};b->dmabuf.data.insert(b->dmabuf.data.end(),bytes.begin(),bytes.end());b->dmabuf.bad=bad;b->offset=b->dmabuf.offset();b->size=b->dmabuf.size();b->expectsFrame=frame;return b;}
static void reset(){gBadCopy=gBadFrame=gDrcTwice=gStreamoffFail=gNoLast=gNoEos=gBufferError=gOffsetLast=false;gQbuf=gCopies=gCloses=gOpens=gCaptureQ=0;gEventEmpty=ENOENT;gSourceDelay=2;gEventError=0;gCaptureMin=8;gUnmapFail=gFreeFail=0;gActualInput.clear();gStreamonPrequeued.clear();gTeardown.clear();}
static void run(int mode,const Bytes& csd,const Bytes& frame,const Bytes& orig){
 reset();auto runner=std::make_shared<base::SequencedTaskRunner>();
 unsigned configOk=0,configBad=0,configAbort=0,frameOk=0,frameBad=0,frameAbort=0,frames=0,drainOK=0,drainBad=0,errs=0;
 auto dec=V4L2Decoder::Create(1,VideoCodec::H264,262144,6,[runner](const ui::Size&,HalPixelFormat,size_t){return std::make_unique<VideoFramePool>(runner);},[&](std::unique_ptr<VideoFrame> f){assert(f->val==0);++frames;},[&]{++errs;},runner,false); assert(dec);
 auto config=[&](Status s){if(s==Status::kOk)++configOk;else if(s==Status::kError)++configBad;else ++configAbort;};
 auto output=[&](Status s){if(s==Status::kOk)++frameOk;else if(s==Status::kError)++frameBad;else ++frameAbort;};
 auto drain=[&](Status s){if(s==Status::kOk)++drainOK;else ++drainBad;};
 Bytes cb=csd,fb=frame;
 if(mode==3) cb[4]=0x65;  // invalid non-config NAL
 if(mode==4) fb={0,0,1,0x41,0xbb}; // not first IDR
 dec->decode(au(1,cb,false,mode==5),config);
 assert(gActualInput.empty()&&gStreamonPrequeued.empty()&&!configOk&&!configBad);
 if(mode==1){dec->drain(drain);assert(errs==1&&configBad==1&&!configOk&&gActualInput.empty());return;}
 if(mode==2){dec->decode(au(8,cb,false),config);assert(errs==1&&configBad==2&&!configOk&&gActualInput.empty());return;}
 if(mode==6){dec->flush();assert(!errs&&configAbort==1&&!configOk&&gActualInput.empty());return;}
 dec->decode(au(mode==7?1:2,fb),output);
 if(mode==3||mode==4||mode==5||mode==7){assert(errs==1&&!configOk&&!frameOk&&configBad==1&&frameBad==1&&gActualInput.empty());return;}
 assert(gActualInput.size()==1&&gActualInput[0]==orig&&!configOk&&!frameOk&&gStreamonPrequeued.empty());
 if(mode==8){dec->flush();assert(!errs&&!configOk&&configAbort==1&&frameAbort==1);return;}
 if(mode==9){gBufferError=true;}
 for(int i=3;i<=5;i++)dec->decode(au(i,frame),output);
 assert(gStreamonPrequeued.size()==1&&gStreamonPrequeued[0]==4&&gActualInput.size()==4);
 assert(!configOk&&!frameOk); // QBUF/STREAMON acceptance is NOT DQBUF consumption.
 dec->drain(drain);
 for(int i=0;i<100&&runner->run();i++){}
 if(mode==9){assert(errs==1&&!configOk&&!frameOk&&configBad==1&&frameBad==4&&drainBad==1);return;}
 assert(!errs&&configOk==1&&frameOk==4&&frames==4&&drainOK==1&&gCloses==1);
 assert(gActualInput[0]==orig&&gActualInput[1]==frame);
}
static void full24(const Bytes& csd,const Bytes& first,const Bytes& original){
 reset();auto runner=std::make_shared<base::SequencedTaskRunner>();unsigned c=0,d=0,f=0,v=0,error=0,failed=0;
 auto dec=V4L2Decoder::Create(1,VideoCodec::H264,262144,6,[runner](const ui::Size&,HalPixelFormat,size_t){return std::make_unique<VideoFramePool>(runner);},[&](std::unique_ptr<VideoFrame> pic){assert(pic->id==int(v)+2);++v;},[&]{++error;},runner,false);assert(dec);
 dec->decode(au(1,csd,false),[&](Status s){if(s==Status::kOk)++c;else ++failed;});
 assert(!c&&gActualInput.empty());
 for(unsigned i=0;i<FIX_N;i++){
  const auto pos=fixture_aus[i].offset,count=fixture_aus[i].size;
  Bytes b=i?Bytes(original.begin()+pos,original.begin()+pos+count):first;
  dec->decode(au(int(i)+2,b),[&](Status s){if(s==Status::kOk)++f;else ++failed;});
 }
 assert(!c&&!f&&gStreamonPrequeued==std::vector<size_t>{4});
 dec->drain([&](Status s){if(s==Status::kOk)++d;else ++failed;});
 for(int i=0;i<300&&runner->run();i++){}
 assert(!error&&!failed&&c==1&&f==FIX_N&&v==FIX_N&&d==1&&gActualInput.size()==FIX_N&&gCloses==1);
 for(unsigned i=0;i<FIX_N;i++){const auto off=fixture_aus[i].offset,n=fixture_aus[i].size;assert(gActualInput[i]==Bytes(original.begin()+off,original.begin()+off+n));}
 puts("NEW FIRST_AU FULL24 PASS exact 24 original coded AUs, CSD+24 input callbacks+EOS, output ID order (mock only)");
}
int main(int argc,char**argv){assert(argc==2);Bytes input=read(argv[1]);assert(input.size()==FIX_SIZE);Bytes orig(input.begin(),input.begin()+fixture_aus[0].size),csd,frame;size_t off=0;
 while(off<orig.size()){size_t h=flame_venus::startCode(orig.data(),orig.size(),off);assert(h);size_t next=flame_venus::nextNal(orig.data(),orig.size(),off+h+1);unsigned type=orig[off+h]&31;auto& target=(type==7||type==8)?csd:frame;target.insert(target.end(),orig.begin()+off,orig.begin()+next);off=next;}
 assert(csd.size()==34&&frame.size()==850&&orig.size()==884);
 std::vector<uint8_t> merged(orig.size());size_t n=0;assert(flame_venus::mergeInitialAu(merged.data(),merged.size(),frame.data(),frame.size(),csd.data(),csd.size(),&n)&&n==orig.size()&&merged==orig);
 assert(!flame_venus::mergeInitialAu(merged.data(),merged.size()-1,frame.data(),frame.size(),csd.data(),csd.size(),&n));
 for(int m=0;m<10;m++){run(m,csd,frame,orig);printf("NEW FIRST_AU case=%d PASS\n",m);}
 full24(csd,frame,input);
 puts("ACTUAL DECODER SOURCE / mock boundaries: exact original first AU; 4 prequeue; genuine same DQBUF CSD completion; negative cleanup cases PASS");}
