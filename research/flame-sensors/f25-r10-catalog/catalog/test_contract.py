#!/usr/bin/env python3
"""Host fixtures for actual source mount scanner and exact catalog metadata guard.
No mount, device access, calibration read, or stock HAL execution."""
from pathlib import Path
import subprocess as S
import re
H=Path(__file__).resolve().parent
src=H/'candidate/seed.c'
out=H/'test'
def run(*a, **kw): return S.run(a,check=True,**kw)
run('cc','-DHOST_TEST','-DMOUNT_TEST',str(src),'-o',str(out/'mount-fixture'))
base='1 0 0:1 / / rw - rootfs rootfs rw\n2 1 0:30 / /mnt rw - tmpfs tmpfs rw\n'
good='3 2 8:2 / /mnt/vendor/flame-persist-ro ro,nosuid,nodev,noexec,noatime - ext4 /dev/block/fake ro,noload\n'
def mount_case(extra, expect):
 r=run(str(out/'mount-fixture'),input=base+extra,text=True,capture_output=True)
 assert r.stdout.strip()==str(expect),(extra,r.stdout)
mount_case('',0);mount_case(good,1)
for p in ('/mnt/vendor/flame-sensor-db','/mnt/vendor/flame-sensor-db/sensors_list.txt','/mnt/vendor/flame-sensor-db/a/b','/mnt/vendor','/mnt/vendor/persist/sensors'):
 mount_case(good+f'4 2 0:31 / {p} rw - tmpfs tmpfs rw\n',-1)
mount_case(good+'4 2 8:2 / /mnt/vendor/flame-sensor-db ro,nosuid,nodev,noexec,noatime - ext4 /dev/block/fake ro,noload\n',-1)
mount_case(good+'4 2 0:31 / /mnt/vendor/flame-sensor-db-other rw - tmpfs tmpfs rw\n',1)
mount_case(good.replace('ro,noload','rw'),-1)
# Compile extracted actual metadata function, stub only OS boundary results.
text=src.read_text()
start=text.index('static bool catalog_ready(dev_t dev){')
end=text.index('\nint main(int argc,char **argv){',start)
fun=text[start:end]
assert 'CATALOG_LABEL' in fun and 'empty_dir' in fun
header='''#include <assert.h>
#include <stdbool.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <linux/magic.h>
#include <stdio.h>
#include <stdint.h>
#include <sys/types.h>
#define CATALOG "/mnt/vendor/flame-sensor-db"
#define CATALOG_LABEL "u:object_r:vendor_flame_sensor_catalog_dir:s0"
#define fstat mockstat
#define fstatfs mockstatfs
#define fgetxattr mockxattr
#define close mock_close
#include <fcntl.h>
static unsigned which,closed;
static int absolute(const char*s){assert(!strcmp(s,CATALOG));return which==1?-1:3;}
static int child(int fd,const char*s,unsigned long mode,unsigned flags){assert(fd==3&&!strcmp(s,".")&&mode==(O_RDONLY|O_DIRECTORY)&&flags==0);return which==2?-1:4;}
static int mockstat(int fd,struct stat *s){assert(fd==4);memset(s,0,sizeof *s);s->st_uid=which==3?1000:0;s->st_gid=which==4?0:1000;s->st_mode=S_IFDIR|(which==5?0777:0770);s->st_dev=which==6?2:1;return which==7?-1:0;}
static int mockstatfs(int fd,struct statfs *s){assert(fd==4);s->f_type=which==8?EXT4_SUPER_MAGIC:TMPFS_MAGIC;return which==9?-1:0;}
static ssize_t mockxattr(int fd,const char*name,void*b,size_t z){assert(fd==4&&!strcmp(name,"security.selinux")&&z>=sizeof CATALOG_LABEL);memcpy(b,CATALOG_LABEL,sizeof CATALOG_LABEL);if(which==10){((char*)b)[0]='X';}return which==11?(ssize_t)-1:which==13?(ssize_t)sizeof CATALOG_LABEL-1:(ssize_t)sizeof CATALOG_LABEL;}
static bool empty_dir(int fd){assert(fd==4);return which!=12;}
static int mock_close(int fd){assert(fd==3||fd==4);closed++;return 0;}
'''
main='''int main(void){for(which=0;which<14;which++){closed=0;assert(catalog_ready(1)==(which==0||which==13));assert(closed==(which==1?0:which==2?1:2));}puts("14 actual metadata-branch fixtures PASS");return 0;}'''
(out/'metadata-fixture.c').write_text(header+fun+'\n'+main)
run('cc','-O1','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-no-pie',str(out/'metadata-fixture.c'),'-o',str(out/'metadata-fixture'))
import os
run(str(out/'metadata-fixture'),env={**os.environ,'ASAN_OPTIONS':'detect_leaks=0'})
print('10 actual mountinfo fixture cases PASS; no actual mount made')
