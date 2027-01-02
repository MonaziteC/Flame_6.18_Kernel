#include "Endpoint.h"
#include <cassert>
using android::flame_encoder::endpointMinor;
int main(){
    assert(endpointMinor("/dev/video0:0")==0);
    assert(endpointMinor("/dev/video7:12")==12);
    assert(endpointMinor("/dev/video255:255")==255);
    for(auto s:{"video0:0","/dev/video:0","/dev/video01:1","/dev/video1:01",
                "/dev/video1","/dev/video1:","/dev/video1:256","/dev/video256:0",
                "/dev/video1:1:2","/dev/video../2:3","/dev/video3:+1","/dev/video1:2 "})
        assert(endpointMinor(s)==-1);
}
