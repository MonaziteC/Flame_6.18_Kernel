#!/usr/bin/env python3
"""Source-only narrow RAM sensor mandatory catalog. No device/image writes."""
from pathlib import Path
import hashlib, re
R=Path(__file__).resolve().parent
old=b"/mnt/vendor/persist/sensors/sensors_list.txt\0"
new=b"/mnt/vendor/flame-sensor-db/sensors_list.txt\0"
p=(R.parent/'sensors.ssc.so').read_bytes()
assert hashlib.sha256(p).hexdigest()=='d81b863ea87e144e5c78ae95c6025fa99ae6a6319eba66b88281599e8e5a44d7'
assert len(old)==len(new)==45 and p.count(old)==1 and p.find(old)==0x2e70d and new not in p
candidate=p.replace(old,new)
assert len(candidate)==len(p) and candidate.count(new)==1 and old not in candidate
assert candidate[:0x2e70d]==p[:0x2e70d] and candidate[0x2e70d+45:]==p[0x2e70d+45:]
# Distinct diagnostic ID, same original 16-byte GNU note descriptor.
old_id=bytes.fromhex("3a31da96f4161a6d7ab2115223f517fb")
assert p.count(old_id)==1 and p.find(old_id)==0x298
assert p[0x288:0x298]==bytes.fromhex("040000001000000003000000474e5500")
new_id=hashlib.sha256(b"Flame-R10-RAM-sensor-catalog\0"+candidate).digest()[:16]
assert new_id!=old_id and new_id not in p
candidate=candidate[:0x298]+new_id+candidate[0x2a8:]
assert candidate[:0x298]==p[:0x298]
assert candidate[0x2a8:0x2e70d]==p[0x2a8:0x2e70d]
assert candidate[0x2e70d+45:]==p[0x2e70d+45:]
(R/'candidate/sensors.ssc.so').write_bytes(candidate)
src=(R/'original/seed.c').read_text()
def sub(a,b):
 global src
 assert src.count(a)==1,a
 src=src.replace(a,b)
sub('#define STAGE "/mnt/vendor/flame-sensor-stage"','#define STAGE "/mnt/vendor/flame-sensor-stage"\n#define CATALOG "/mnt/vendor/flame-sensor-db"\n#define CATALOG_LABEL "u:object_r:vendor_flame_sensor_catalog_dir:s0"')
sub('!strcmp(v[4],STAGE)||!strncmp(v[4],STAGE "/",sizeof(STAGE)))','!strcmp(v[4],STAGE)||!strncmp(v[4],STAGE "/",sizeof(STAGE))||\n !strcmp(v[4],CATALOG)||!strncmp(v[4],CATALOG "/",sizeof(CATALOG)))')
sub('!new_or_pristine(STAGE,ms.st_dev,0700,0,true))','!new_or_pristine(STAGE,ms.st_dev,0700,0,true)||\n !new_or_pristine(CATALOG,ms.st_dev,0770,1000,true))')
# Existing root guard must verify physical persist and directory first.
# Confirm new catalog exists on same tmpfs and has exact new label, no entries.
# The catalog itself NEVER created here (only init mkdir of dir).
sub('int main(int argc,char **argv){\n bool guard', '''static bool catalog_ready(dev_t dev){
 int fd=absolute(CATALOG);if(fd<0)return false;
 struct stat st;struct statfs fs;
 int rd=child(fd,".",O_RDONLY|O_DIRECTORY,0);bool ok=false;
 if(rd>=0){
  char l[100]={0};ssize_t n=fgetxattr(rd,"security.selinux",l,sizeof l);
  ok=!fstat(rd,&st)&&!fstatfs(rd,&fs)&&fs.f_type==TMPFS_MAGIC&&
   st.st_dev==dev&&st.st_uid==0&&st.st_gid==1000&&(st.st_mode&07777)==0770&&
   (n==(ssize_t)sizeof CATALOG_LABEL||n==(ssize_t)sizeof CATALOG_LABEL-1)&&
   !memcmp(l,CATALOG_LABEL,(size_t)n)&&empty_dir(rd);
  close(rd);
 }
 close(fd);return ok;
}
int main(int argc,char **argv){
 bool guard''')
sub('if(seed(s,dst,stage))return 1;','''if(seed(s,dst,stage))return 1;
 // The original registry remains useful on cold boot if the new empty catalog
 // directory was not provisioned. In that case policy leaves the dedicated
 // path unwritable; the recovery gate will report missing DB, never success.
 if(!catalog_ready(ms.st_dev))fprintf(stderr,"flame-sensor-seed: RAM catalog directory unverified (recovery remains unavailable)\\n");
 else puts("flame-sensor-seed: empty labeled RAM catalog ready for genuine HAL discovery");''')
(R/'candidate/seed.c').write_text(src)
rc=(R/'original/flame-sensor-seed.rc').read_bytes()
anchor=b'    mkdir ${vendor.flame.sensor.ramdir:-/dev/null}/vendor/flame-sensor-stage 0700 system system\n'
assert rc.count(anchor)==1
rc=rc.replace(anchor,anchor+
 b'    mkdir ${vendor.flame.sensor.ramdir:-/dev/null}/vendor/flame-sensor-db 0770 root system\n'
 b'    restorecon ${vendor.flame.sensor.ramdir:-/dev/null}/vendor/flame-sensor-db\n')
(R/'candidate/flame-sensor-seed.rc').write_bytes(rc)
