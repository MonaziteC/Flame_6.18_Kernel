#!/usr/bin/env python3
"""Add an ordinary tmpfs xattr acceptance gate to disposable diagnostic CI."""
from pathlib import Path

MARK = "FLAME CI TMPFS USER XATTR OK"

def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"fixture anchor changed: {old!r}")
    return text.replace(old, new, 1)

HELPER = r'''/* CI fixture only: exercise ordinary xattrs on the actual RAM mounts. */
static int check_tmpfs_xattr(const char *path){
    static const char key[]="user.flame_ci";
    static const char expected[]="fixture";
    char got[sizeof expected];
    int fd=open(path,O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC|O_RDWR,0600);
    if(fd<0)return 0;
    int ok=!fsetxattr(fd,key,expected,sizeof expected,XATTR_CREATE) &&
           fgetxattr(fd,key,got,sizeof got)==sizeof got &&
           !memcmp(got,expected,sizeof got) &&
           !fremovexattr(fd,key) &&
           fgetxattr(fd,key,got,sizeof got)==-1 && errno==ENODATA;
    int closed=close(fd);
    if(unlink(path)||closed)return 0;
    return ok;
}
'''

def prepare(source, smoke):
    source = once(source, "#include <sys/stat.h>\n",
                  "#include <sys/stat.h>\n#include <sys/xattr.h>\n")
    source = once(source, "static int check_group(", HELPER+"static int check_group(")
    where = ('    if(statfs("/data",&st)||st.f_type!=TMPFS_MAGIC||'
             'statfs("/metadata",&st)||st.f_type!=TMPFS_MAGIC)return 3;\n')
    gate = r'''    if(!check_tmpfs_xattr("/data/.flame-ci-xattr") ||
       !check_tmpfs_xattr("/metadata/.flame-ci-xattr"))return 18;
''' + f'    dprintf(log,"<4>{MARK}\\n");\n'
    source = once(source, where, where+gate)
    check = "grep -F 'V18 CI FIRMWARE FSTAB OK' serial.txt\n"
    smoke = once(smoke, check, check+f"grep -F '{MARK}' serial.txt\n")
    return source, smoke

if __name__ == "__main__":
    f = Path("probe/fixture-tool.c")
    s = Path("probe/smoke.sh")
    new_f, new_s = prepare(f.read_text(), s.read_text())
    f.write_text(new_f)
    s.write_text(new_s)
