// SPDX-License-Identifier: BSD-3-Clause
#pragma once
#include <string>
#include <string_view>
#include <cstdio>
#include <cstdlib>
#include <cctype>
#include <linux/videodev2.h>
#include "fixture_expected.h"
namespace flame_local {
// Pure validation of an authorized host's *real* native transcript and its
// same-boot END receipt. Root can fabricate files; this is not a signature or
// independent kernel END attestation. Host must verify actual kernel logs.
inline bool nativeReceipt(std::string_view text,std::string_view boot,std::string_view kernel,
                          std::string_view node,std::string_view profile) {
    constexpr std::string_view passed="RESULT status=PASS_HW_DECODE code=0 stage=complete submitted=24 consumed=24 frames=24 matched=24 ts_matches=24 source=1 stop=1 last=1 eos=1 cleaned=1";
    constexpr std::string_view parent="/sys/devices/platform/soc/aa00000.video-codec";
    const std::string phys="physical gate node="+std::string(node)+" parent="+std::string(parent)+" boot_id="+std::string(boot);
    const std::string ready="reviewed physical HFI ready profile="+std::string(profile)+"; no encoder; CAP_SYS_ADMIN";
    const std::string post="POST_RELEASE core status=HFI_READY_UNVERIFIED_FRAME profile="+std::string(profile);
    const std::string end="FLAME_C2_NATIVE_END_VERIFIED boot_id="+std::string(boot)+" kernel="+std::string(kernel)+" node="+std::string(node)+" profile="+std::string(profile)+" outcome=END status=0";
    if(text.empty()||text.size()>512u*1024u||text.find('\0')!=std::string_view::npos)return false;
    unsigned frames=0,phase=0; // ready, phys, fixture, marker, frames, cleanup, post, result, end
    while(!text.empty()){
        const size_t nl=text.find('\n');
        auto line=text.substr(0,nl);text=nl==std::string_view::npos?std::string_view{}:text.substr(nl+1);
        if(!line.empty()&&line.back()=='\r')line.remove_suffix(1);
        if(line.empty()){if(phase>=8)return false;continue;}
        if(phase==8){if(line!=end||!text.empty())return false;phase=9;break;}
        // Only the native note logger's exact prefix, no arbitrary embedded rows.
        if(line.substr(0,2)!="T+")return false;
        size_t i=2;while(i<line.size()&&line[i]>='0'&&line[i]<='9')++i;
        if(i==2||line.substr(i,3)!="ms ")return false;
        auto msg=line.substr(i+3);
        if(msg.find("FAIL stage=")!=std::string_view::npos||msg.find("HARD_TIMEOUT")!=std::string_view::npos)return false;
        if(msg==ready){if(phase!=0)return false;phase=1;}
        else if(msg==phys){if(phase!=1)return false;phase=2;}
        else if(msg=="fixture original 24 frames H264 AnnexB bytes=16389 fnv=d6e777cc489992f1"){if(phase!=2)return false;phase=3;}
        else if(msg=="one-shot marker committed before any video open"){if(phase!=3)return false;phase=4;}
        else if(msg.substr(0,8)=="FRAME n="){
            if(phase!=4||frames>=FIX_N)return false;
            unsigned n,bytes,offset,seq,flags,y[4],ex[4];long long sec;long usec;char content[16],timestamp[16];
            const std::string m(msg);
            const int got=std::sscanf(m.c_str(),"FRAME n=%u bytes=%u offset=%u seq=%u flags=%x ts=%lld.%ld y=%u,%u,%u,%u expected=%u,%u,%u,%u content=%15s timestamp=%15s",
                &n,&bytes,&offset,&seq,&flags,&sec,&usec,&y[0],&y[1],&y[2],&y[3],&ex[0],&ex[1],&ex[2],&ex[3],content,timestamp);
            if(got!=17||!msg.ends_with(" content=match timestamp=match")||n!=frames||bytes<=offset||
               (flags&V4L2_BUF_FLAG_ERROR)||sec!=1+static_cast<long long>(frames/FIX_FPS)||
               usec!=static_cast<long>((frames%FIX_FPS)*(1000000/FIX_FPS))||std::string_view(content)!="match"||std::string_view(timestamp)!="match")return false;
            for(unsigned j=0;j<4;j++)if(y[j]>255||ex[j]!=fixture_aus[frames].y[j]||
                std::abs(static_cast<int>(y[j])-static_cast<int>(ex[j]))>6)return false;
            ++frames;
        }else if(msg=="CLEANUP end rc=0"){if(phase!=4||frames!=FIX_N)return false;phase=6;}
        else if(msg==post){if(phase!=6)return false;phase=7;}
        else if(msg==passed){if(phase!=7||frames!=FIX_N)return false;phase=8;}
        else if(msg.substr(0,6)=="RESULT"||msg.substr(0,12)=="POST_RELEASE"||msg.substr(0,11)=="CLEANUP end"||
                msg.substr(0,13)=="physical gate"||msg.substr(0,10)=="reviewed p")return false;
    }
    return phase==9&&frames==FIX_N;
}
}
