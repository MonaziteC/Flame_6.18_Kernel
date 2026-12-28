import sys, tempfile, subprocess
from pathlib import Path
s=Path(sys.argv[1]).read_text()
fn=s[s.index('static int flame_cal_case('):s.index('void flame_cirrus_persist_put(')]
src="""
#include <assert.h>
#include <stdint.h>
#include <string.h>
#include <errno.h>
typedef uint32_t u32;
#define le32_to_cpu(x) (x)
#define cpu_to_le32(x) (x)
#define memzero_explicit(p,n) memset(p,0,n)
#define pr_info_ratelimited(...) ((void)0)
struct flame_cal_original { u32 status_l,checksum_l,z_l,status_r,checksum_r,z_r; };
struct flame_cirrus_rx_case { u32 value,status_l,checksum_l,z_l,status_r,checksum_r,z_r,atemp; };
"""+fn+"""
int main(void){
 struct flame_cirrus_rx_case o;
 for(unsigned i=0;i<=65536;i++)for(int side=0;side<2;side++){
 u32 z=i==65536?UINT32_MAX:i;
 struct flame_cal_original c={1,0,side?9930:z,1,0,side?z:9511};
 int ok=side?(z>=7419&&z<=11603):(z>=7845&&z<=12015);
 assert(flame_cal_case(&c,&o)==(ok?0:-EKEYREJECTED));
 if(ok)assert(o.z_l==c.z_l&&o.z_r==c.z_r&&o.checksum_l==c.z_l+1&&o.checksum_r==c.z_r+1&&o.atemp==23);
 else assert(!o.z_l&&!o.z_r);
 }
 struct flame_cal_original c={1,0,10000,1,0,10000};
 assert(!flame_cal_case(&c,&o));
 c.status_l=0;assert(flame_cal_case(&c,&o)==-EKEYREJECTED);
 c.status_l=1;c.status_r=0;assert(flame_cal_case(&c,&o)==-EKEYREJECTED);
}
"""
with tempfile.TemporaryDirectory() as t:
 exe=t+'/test'
 subprocess.run(['cc','-std=c11','-Wall','-Werror','-x','c','-','-o',exe],input=src,text=True,check=True)
 subprocess.run([exe],check=True)
 print('PASS 131077 cases')
