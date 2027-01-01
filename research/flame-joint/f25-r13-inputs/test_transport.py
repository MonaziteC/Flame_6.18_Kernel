#!/usr/bin/env python3
"""Independent negative and round-trip tests; only synthetic local files."""
import hashlib, io, struct, tempfile, unittest
from pathlib import Path
from block_delta import BLOCK,build,records,rehash
from recover_inputs import publish_dir
class DeltaTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.w=Path(self.tmp.name);self.b=self.w/'before';self.n=self.w/'after'; self.o=self.w/'out'
        self.B=b'x'*BLOCK+b'y'*BLOCK+b'z'*BLOCK;self.N=b'x'*BLOCK+b'Y'*BLOCK+b'z'*BLOCK
        self.b.write_bytes(self.B);self.n.write_bytes(self.N)
    def runbuild(self,bs=None,ns=None):
        return build(self.b,self.n,len(self.B),bs or hashlib.sha256(self.B).hexdigest(),ns or hashlib.sha256(self.N).hexdigest(),self.o)
    def test_one_offset_and_inverse(self):
        r=self.runbuild();self.assertEqual(r['changed_blocks'],1)
        self.assertEqual((self.o/'forward.delta.bin').read_bytes(),struct.pack('<I',BLOCK)+b'Y'*BLOCK)
        self.assertEqual((self.o/'inverse.delta.bin').read_bytes(),struct.pack('<I',BLOCK)+b'y'*BLOCK)
        self.assertEqual(self.b.read_bytes(),self.B);self.assertEqual(self.n.read_bytes(),self.N)
    def test_bad_hash_retains_nothing(self):
        with self.assertRaises(ValueError):self.runbuild(ns='0'*64)
        self.assertFalse(self.o.exists());self.assertEqual({p.name for p in self.w.iterdir()},{'before','after'})
    def test_no_replace(self):
        self.o.mkdir()
        with self.assertRaises(ValueError):self.runbuild()
        self.assertFalse(list(self.o.iterdir()))
    def test_missing_symlink_dest(self):
        self.o.symlink_to(self.w/'missing')
        with self.assertRaises(ValueError):self.runbuild()
        self.assertTrue(self.o.is_symlink())
    def test_atomic_publish_refuses_existing_empty_dir(self):
        a=self.w/'stage';a.mkdir();(a/'receipt').write_text('ok');self.o.mkdir()
        with self.assertRaises(FileExistsError):publish_dir(a,self.o)
        self.assertTrue((a/'receipt').is_file());self.assertFalse(list(self.o.iterdir()))
    def test_source_alias(self):
        self.n=self.b
        with self.assertRaises(ValueError):self.runbuild()
    def test_size_mismatch(self):
        self.n.write_bytes(self.N+b'z')
        with self.assertRaises(ValueError):self.runbuild()
    def test_truncated_dup_disordered_oob(self):
        def rec(n):return struct.pack('<I',n)+b'A'*BLOCK
        for buf in [b'x',rec(1),rec(BLOCK)*2,rec(BLOCK)+rec(0),rec(len(self.N)),rec(BLOCK)[:-1]]:
            with self.subTest(buf=buf[:4]),self.assertRaises(ValueError):
                list(records(io.BytesIO(buf),len(self.B)))
    def test_replay_rejects_trailing_source(self):
        with self.assertRaises(ValueError):rehash(io.BytesIO(self.B+b'x'),io.BytesIO(),len(self.B))
if __name__=='__main__':unittest.main()
