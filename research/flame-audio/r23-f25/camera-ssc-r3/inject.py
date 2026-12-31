from pathlib import Path as P
import hashlib as h
def sha(p):return h.file_digest(open(p,'rb'),'sha256').hexdigest()
assert sha('v.img')=='0f9ef9d1c00437f5b4021eb8c6e3e231661ee8ae8b69a78eae88787fe780619a'
old=P('orig/init/hw/init.sm8150.rc').read_bytes()
key=b'service vendor.lowi /vendor/bin/sscrpcd\n   class core'
assert old.count(key)==1
rc=old.replace(key,key+b'\n   disabled')
rc=rc.replace(b"    # Set up sensors-related directories and permissions", b"    # Sensor directory access".ljust(len(b"    # Set up sensors-related directories and permissions")-12),1)
assert len(rc)==len(old)
P('rc').write_bytes(rc)
with open('v.img','r+b') as f:
 for n,base,patch in [(176590,P('orig/seed').read_bytes(),P('seed').read_bytes()),(2379,old,rc)]:
  assert len(patch)<=len(base)
  f.seek(n*4096);assert f.read(len(base))==base
  f.seek(n*4096);f.write(patch.ljust(len(base),b'\0'))
print(sha('v.img'))
