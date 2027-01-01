#!/usr/bin/env python3
"""Exercise the zero-local-string split BTF exception only against the real R13 build.
No fixture can substitute for the paired actual Kbuild during audit or sealing.
"""
import argparse,struct,unittest
from pathlib import Path
from audit_kmi import mod,kernel_btf

def run(kernel,ko):
    real=ko.read_bytes();base=kernel_btf(kernel)
    header=struct.unpack_from('<16sHHIQQQIHHHHHH',real)
    off,sz,num,si=header[6],header[11],header[12],header[13]
    hs=[struct.unpack_from('<IIQQQQIIQQ',real,off+i*sz) for i in range(num)]
    def section(t):return real[t[4]:t[4]+t[5]]
    n=section(hs[si])
    matches=[t for t in hs if n[t[0]:n.index(b'\0',t[0])]==b'.BTF']
    assert len(matches)==1 and matches[0][5]==60
    pos=matches[0][4]
    class Gates(unittest.TestCase):
        def bad_int(self,offset,new,actual_base=base):
            m=bytearray(real);struct.pack_into('<I',m,pos+offset,new)
            with self.assertRaises((ValueError,struct.error)):mod(bytes(m),actual_base)
        def test_actual(self):
            a,c,undef=mod(real,base);proof=a['btf_sections']['.BTF']['paired_base_validation']
            self.assertEqual(proof['array_elements'],len(c));self.assertEqual(len(c),5)
            self.assertLessEqual(undef,set(c))
        def test_without_base(self):
            with self.assertRaises(ValueError):mod(real)
        def test_bad_type_header(self):self.bad_int(28,0)
        def test_wrong_local_element(self):self.bad_int(36,len(base[0]))
        def test_index_outside_base(self):self.bad_int(40,len(base[0])+1)
        def test_wrong_array_count(self):self.bad_int(44,4)
        def test_unexpected_local_name(self):self.bad_int(48,1)
        def test_bad_const_reference(self):self.bad_int(56,len(base[0]))
        def test_wrong_base_identity(self):
            a=base[0].copy();id=struct.unpack_from('<I',real,pos+56)[0];a[id]=(1,64,a[id][2])
            with self.assertRaises(ValueError):mod(real,(a,base[1]))
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Gates))
    return result.wasSuccessful()

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('vmlinux',type=Path);p.add_argument('kheaders',type=Path)
    a=p.parse_args();raise SystemExit(0 if run(a.vmlinux,a.kheaders) else 1)
