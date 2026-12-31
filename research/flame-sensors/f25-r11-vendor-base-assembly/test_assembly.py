#!/usr/bin/env python3
"""Synthetic-only tests for strict inputs, exact sparse clone, existing inode
allocation and physical delta replay. No real vendor image or agent payload.
"""
import pathlib, shutil, struct, subprocess, tempfile, unittest, json
import assemble as A
P=pathlib.Path

class Delta(unittest.TestCase):
    def test_bidirectional_sparse_and_invalid(self):
        with tempfile.TemporaryDirectory(prefix='flame-r11-delta-test-') as temp:
            w=P(temp);a,b,d,rev,clone=(w/x for x in ('a','b','d','rev','clone'))
            B=A.BLK;old=b'a'*B+bytes(B)+b'c'*B+b'd'*B;new=b'a'*B+b'X'*B+b'c'*B+bytes(B)
            saved=A.SIZE;A.SIZE=len(old)
            try:
                a.write_bytes(old);b.write_bytes(new)
                self.assertEqual(A.clone_sparse(a,clone,len(old),A.h(old)),3)
                self.assertEqual(clone.read_bytes(),old)
                with self.assertRaises(FileExistsError):A.clone_sparse(a,clone,len(old),A.h(old))
                self.assertEqual(a.read_bytes(),old)
                fwd,changed=A.delta_generate(a,b,d);back,changed_back=A.delta_generate(b,a,rev)
                self.assertEqual(changed,{1,3});self.assertEqual(changed,changed_back)
                self.assertEqual(fwd,A.delta_replay(a,b,d,A.h(old),A.h(new)))
                self.assertEqual(back,A.delta_replay(b,a,rev,A.h(new),A.h(old)))
                good=d.read_bytes();row=B+4
                for data in [good[:-1],good+good[:row],good[row:]+good[:row],
                             struct.pack('<I',1)+good[4:],struct.pack('<I',A.SIZE)+good[4:],
                             good[:4]+b'Z'*B+good[row:],good[:row],b'',
                             struct.pack('<I',0)+old[:B]+good]:
                    d.write_bytes(data)
                    with self.assertRaises(RuntimeError):A.delta_replay(a,b,d,A.h(old),A.h(new))
                d.write_bytes(good)
                with self.assertRaises(RuntimeError):A.delta_replay(a,b,d,'0'*64,A.h(new))
                self.assertEqual(a.read_bytes(),old)
            finally:A.SIZE=saved

class Paths(unittest.TestCase):
    def test_existing_alias_broken_symlink_and_manifest(self):
        with tempfile.TemporaryDirectory(prefix='flame-r11-path-test-') as temp:
            w=P(temp);f=w/'f';f.write_bytes(b'keep');q=w/'new';self.assertEqual(A.new_path(q),q)
            with self.assertRaises(RuntimeError):A.new_path(f)
            q.symlink_to(w/'missing')
            with self.assertRaises(RuntimeError):A.new_path(q)
            with self.assertRaises(RuntimeError):A.local_file(q)
            q.unlink();q.symlink_to(f)
            with self.assertRaises(RuntimeError):A.local_file(q)
            q.unlink();self.assertEqual(f.read_bytes(),b'keep')
            with self.assertRaises(RuntimeError):json.loads('{"x":1,"x":2}',object_pairs_hook=A.no_duplicate_object)
            mf=w/'manifest';mf.write_text(json.dumps(dict(schema='flame-f25-r11-existing-inodes-v1',r10_sha256=A.R10_SHA,offline_fs_wtime=1798735888,payloads=[{'path':'/system/evil','input':'bad','bytes':1,'sha256':'0'*64}])))
            with self.assertRaises(RuntimeError):A.parse_manifest(mf,w,f)
            if A.FROZEN_MANIFEST_SHA is None:
                with self.assertRaises(RuntimeError):A.parse_manifest(mf,w,f,True)

class Ext4(unittest.TestCase):
    def test_sparse_clone_original_inodes_and_two_reproducible_outputs(self):
        for name in ('mke2fs','debugfs','e2fsck'):
            if not shutil.which(name):self.skipTest(f'{name} not installed')
        v=subprocess.run(['debugfs','-V'],capture_output=True,env=A.ext4_env()).stderr
        if b'debugfs 1.47.2' not in v:self.skipTest('requires pinned debugfs 1.47.2')
        with tempfile.TemporaryDirectory(prefix='flame-r11-ext4-fixture-') as temp:
            w=P(temp);base=w/'base.img';B=A.BLK
            saved=A.SIZE,A.FROZEN_FS_WTIME
            A.SIZE=16*1024*1024;A.FROZEN_FS_WTIME=1798735888
            try:
                base.write_bytes(b'')
                with base.open('r+b') as f:f.truncate(A.SIZE)
                subprocess.run(['mke2fs','-q','-F','-t','ext4','-b',str(B),str(base)],check=True,env=A.ext4_env())
                originals={'/grow':b'A'*B+bytes(B)+b'B'*3000,'/shrink':b'R'*(B*3+80),'/same':b'K'*(B+17),'/keep':b'UNCHANGED'*800}
                for i,(path,data) in enumerate(originals.items()):
                    q=w/f'data{i}';q.write_bytes(data)
                    self.assertIn('Allocated inode:',A.run(base,[f'write "{q}" {path}'],True))
                    A.run(base,[f'ea_set {path} user.test fixture{i}'],True)
                A.fsck(base);oldsha=A.sha(base)
                dirs,ent=A.inventory(base);paths=['/']+sorted(ent)
                stats=A.st(base,paths);ea=A.eavalues(base,stats)
                allmap=[p for p in paths if A.stmeta(stats[p])[1] in ('regular','directory')]
                maps=A.mapping(base,allmap)
                payload={'/grow':b'C'*B+b'X'*B+b'D'*B+b'E'*B+b'F'*616,
                         '/shrink':b'j'*123,'/same':b'Q'*(B+17)}
                targets=[]
                for name in ['first','second']:
                    dst=w/(name+'.img');out=w/name;out.mkdir()
                    A.clone_sparse(base,dst,A.SIZE,oldsha)
                    premaps,unchanged=A.install_existing(dst,payload,stats,maps,paths,ea,allmap,out)
                    nd,ne=A.inventory(dst);self.assertEqual(set(nd),set(dirs));self.assertEqual(set(ne),set(ent))
                    fin=A.st(dst,paths);self.assertEqual(A.eavalues(dst,fin),ea);self.assertEqual(A.mapping(dst,allmap),premaps)
                    for p in paths:
                        if p in payload:
                            A.check_invariants(stats[p],fin[p]);self.assertEqual(A.cat(dst,p),payload[p]);self.assertEqual(ne[p][:4],ent[p][:4])
                        else:self.assertEqual(stats[p],fin[p])
                    self.assertEqual(A.cat(dst,'/keep'),originals['/keep']);newsha=A.sha(dst)
                    for src,target,hs,ht,i in [(base,dst,oldsha,newsha,'fwd'),(dst,base,newsha,oldsha,'rev')]:
                        d=out/i;x,changed=A.delta_generate(src,target,d)
                        self.assertEqual(A.delta_replay(src,target,d,hs,ht),x);self.assertFalse(changed&unchanged)
                    with dst.open('rb') as f:
                        f.seek(1024+0x30);self.assertEqual(struct.unpack('<I',f.read(4))[0],A.FROZEN_FS_WTIME)
                    targets.append(newsha)
                self.assertEqual(targets[0],targets[1]);self.assertEqual(A.sha(base),oldsha)
            finally:A.SIZE,A.FROZEN_FS_WTIME=saved

if __name__=='__main__':unittest.main(verbosity=2)
