#include "libcamera/internal/flame_dev_nodes.h"
#include <cassert>
#include <cstring>
#include <iostream>
#include <map>
using namespace libcamera::flame;
int main() {
 std::map<std::string,struct stat> fixture;
 auto add=[&](std::string name,mode_t mode,unsigned a,unsigned b) {
  struct stat x{};x.st_mode=mode;x.st_rdev=makedev(a,b);fixture.emplace(name,x);
 };
 add("/dev/media8",S_IFCHR,244,37);
 add("/dev/media9",S_IFLNK,244,37);
 add("/dev/media12",S_IFREG,244,40);
 add("/dev/video19",S_IFCHR,81,2);
 add("/dev/v4l-subdev47",S_IFCHR,81,41);
 add("/dev/video20",S_IFLNK,81,41);
 add("/dev/video21",S_IFCHR,81,72);
 add("/dev/v4l-subdev21",S_IFCHR,81,72);
 add("/dev/video256",S_IFCHR,81,99);
 unsigned attempts=0;
 auto lstatFixture=[&](const char *path,struct stat *st){
  attempts++;auto i=fixture.find(path);if(i==fixture.end())return -1;*st=i->second;return 0;
 };
 Nodes media,video;
 media.scan("/dev/media",64,lstatFixture);
 video.scan("/dev/video",256,lstatFixture);
 video.scan("/dev/v4l-subdev",256,lstatFixture);
 assert(attempts==576);
 assert(media.lookup(244,37)=="/dev/media8");
 assert(media.lookup(244,40).empty());
 assert(video.lookup(81,2)=="/dev/video19");
 assert(video.lookup(81,41)=="/dev/v4l-subdev47");
 assert(video.lookup(81,72).empty()&&video.ambiguous.count(makedev(81,72)));
 assert(video.lookup(81,99).empty()&&video.lookup(82,2).empty());
 assert(rearSensorName("imx363 5-0010")&&rearSensorName("imx363 111-0010"));
 for(auto bad:{"imx363 5-0011","imx363 5-0010x","imx363 -0010","imx363 -5-0010",
               "imx363 10000-0010","imx319 5-0010","imx363 5-000f","imx363 5-0010 extra"})
  assert(!rearSensorName(bad));
 std::cout<<"PASS bounded 576 calls, dynamic node mapping, char-only symlink/regular rejection, duplicate dev_t rejection, out-of-range and wrong-major rejection, strict rear identity names\n";
}
