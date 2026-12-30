#include "flame_stats_math.h"
#include <cassert>
#include <iostream>
#include <limits>
int main() {
 std::array<uint32_t,64> h{};
 for(unsigned b=0;b<256;++b) assert(!flame_stats::exposureMean(h,b));
 h.fill(UINT32_MAX);
 unsigned valid=0, rejected=0;
 for(unsigned b=0;b<256;++b) {
  auto value=flame_stats::exposureMean(h,b);
  if(value) {assert(std::isfinite(*value) && *value>=1 && *value<=5);valid++;}
  else rejected++;
 }
 assert(valid==240 && rejected==16);
 h.fill(0);h[16]=100;
 auto low=flame_stats::exposureMean(h,0);
 h.fill(0);h[63]=100;
 auto high=flame_stats::exposureMean(h,0);
 assert(low && high && *low<*high);
 h.fill(0);h[10]=100;
 assert(!flame_stats::whiteBalance(h,1600,1599,1500,16));
 auto neutral=flame_stats::whiteBalance(h,3200,3200,3200,16);
 assert(neutral && neutral->r==1 && neutral->b==1);
 auto clamp=flame_stats::whiteBalance(h,0,3200,1000000,16);
 assert(clamp && clamp->r==4 && clamp->b==0.25);
 assert(flame_stats::gainsStable(1,1.04) && !flame_stats::gainsStable(1,1.1));
 assert(!flame_stats::gainsStable(0,0));
 std::cout<<"PASS 256 empty-histogram checks, 256 full-range black-level checks, "
             "64-bit weighted sums, monotonic exposure, neutral AWB, dark-frame "
             "saturation, bounded ratios and state threshold\n";
}
