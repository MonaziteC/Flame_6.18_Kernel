// SPDX-License-Identifier: BSD-3-Clause
#include "native_receipt.h"
#include <cassert>
#include <iostream>
#include <vector>
using namespace std;
static const string boot="00112233-4455-6677-8899-aabbccddeeff",kernel="6.18.39-4k-g3dd93d5f1d92-dirty-f25-r12-ssc-venus",node="/dev/video16",profile="456";
static string make(){
 string s="T+0ms PROBE_PID=123\nT+1ms reviewed physical HFI ready profile=456; no encoder; CAP_SYS_ADMIN\nT+1ms physical gate node=/dev/video16 parent=/sys/devices/platform/soc/aa00000.video-codec boot_id="+boot+"\nT+1ms fixture original 24 frames H264 AnnexB bytes=16389 fnv=d6e777cc489992f1\nT+1ms one-shot marker committed before any video open\n";
 for(unsigned n=0;n<FIX_N;++n){char b[300];auto y=fixture_aus[n].y;snprintf(b,sizeof b,"T+2ms FRAME n=%u bytes=122880 offset=0 seq=%u flags=00000000 ts=%u.%06u y=%u,%u,%u,%u expected=%u,%u,%u,%u content=match timestamp=match\n",n,n,1+n/FIX_FPS,(n%FIX_FPS)*(1000000/FIX_FPS),y[0],y[1],y[2],y[3],y[0],y[1],y[2],y[3]);s+=b;}
 s+="T+3ms CLEANUP end rc=0\nT+4ms POST_RELEASE core status=HFI_READY_UNVERIFIED_FRAME profile=456\nT+4ms RESULT status=PASS_HW_DECODE code=0 stage=complete submitted=24 consumed=24 frames=24 matched=24 ts_matches=24 source=1 stop=1 last=1 eos=1 cleaned=1\nFLAME_C2_NATIVE_END_VERIFIED boot_id="+boot+" kernel="+kernel+" node="+node+" profile=456 outcome=END status=0\n";return s;
}
static void replaceOne(string&s,const string&a,const string&b){auto p=s.find(a);assert(p!=string::npos);s.replace(p,a.size(),b);}
int main(){auto good=make();unsigned checks=0;auto test=[&](const string&s,bool pass){assert(flame_local::nativeReceipt(s,boot,kernel,node,profile)==pass);++checks;};test(good,true);assert(!flame_local::nativeReceipt(good,boot,"6.18.39-4k-g3dd93d5f1d92-dirty-f25-r11-ssc-venus",node,profile));++checks;string crlf;for(char c:good){if(c=='\n')crlf+='\r';crlf+=c;}test(crlf,true);
 for(const auto& pair:vector<pair<string,string>>{{"n=0 bytes","n=1 bytes"},{"ts=1.000000","ts=0.000000"},{"y=24,205,40,48","y=0,205,40,48"},{"expected=24,205,40,48","expected=0,205,40,48"},{"content=match timestamp=match","content=BAD timestamp=match"},{"flags=00000000","flags=00000040"},{"bytes=122880 offset=0","bytes=0 offset=0"},{"CLEANUP end rc=0","CLEANUP end rc=1"},{"outcome=END status=0","outcome=ABORT status=0"},{"profile=456 outcome=END","profile=192 outcome=END"},{"ts_matches=24","ts_matches=23"},{"boot_id="+boot,"boot_id=11112233-4455-6677-8899-aabbccddeeff"},{"/sys/devices/platform/soc/aa00000.video-codec","/sys/devices/platform/soc/other"},{"node=/dev/video16","node=/dev/video17"}}){auto s=good;replaceOne(s,pair.first,pair.second);test(s,false);}
 {auto s=good;s.resize(s.find("FLAME_C2_NATIVE_END_VERIFIED"));test(s,false);} {auto s=good;s.insert(s.find("T+3ms CLEANUP"),"T+3ms FAIL stage=x\n");test(s,false);}
 {auto s=good;s.insert(s.find("T+3ms CLEANUP"),s.substr(s.find("T+2ms FRAME n=0"),s.find('\n',s.find("T+2ms FRAME n=0"))-s.find("T+2ms FRAME n=0")+1));test(s,false);}
 {auto s=good;s.erase(s.find("T+2ms FRAME n=0"),s.find('\n',s.find("T+2ms FRAME n=0"))-s.find("T+2ms FRAME n=0")+1);test(s,false);}test(good+"junk\n",false);test(string("\xef\xbb\xbf")+good,false);test(string(513*1024,'x'),false);auto nul=good;nul[100]='\0';test(nul,false);
 cout<<"PASS "<<checks<<" synthetic native-receipt parser cases; no physical hardware evidence\n";
}
