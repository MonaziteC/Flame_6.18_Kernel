#!/usr/bin/env python3
"""Synthetic path, block, and small ext4 reproducibility tests: no device or vendor inputs."""
import argparse, pathlib, shutil, struct, subprocess, tempfile, unittest
import assemble as A
P=pathlib.Path

class Delta(unittest.TestCase):
    def test_exact_and_invalid(self):
        with tempfile.TemporaryDirectory(prefix='flame-delta-fixture-') as work:
            w=P(work);a,b,d=w/'a',w/'b',w/'d'
            B=A.BLK;original_size=A.SIZE
            try:
                old=b'a'*B+b'b'*B+b'c'*B+b'd'*B
                new=b'a'*B+b'X'*B+b'c'*B+b'Y'*B
                A.SIZE=len(old)
                a.write_bytes(old);b.write_bytes(new)
                x,changed=A.delta_generate(a,b,d)
                self.assertEqual(x['records'],2);self.assertEqual(changed,{1,3})
                eq=lambda:A.delta_replay(a,b,d,A.h(old),A.h(new))
                self.assertEqual(x,eq());good=d.read_bytes();row=B+4
                bads=[good[:-1],good+good[:row],good[row:]+good[:row],
                      struct.pack('<I',1)+good[4:],struct.pack('<I',A.SIZE)+good[4:],
                      good[:4]+b'Z'*B+good[row:],good[:row],b'',
                      struct.pack('<I',0)+old[:B]+good]
                for i,bad in enumerate(bads):
                    with self.subTest(i=i):
                        d.write_bytes(bad)
                        with self.assertRaises(RuntimeError):eq()
                d.write_bytes(good)
                with self.assertRaises(RuntimeError):A.delta_replay(a,b,d,'0'*64,A.h(new))
                with self.assertRaises(RuntimeError):A.delta_replay(a,b,d,A.h(old),'0'*64)
            finally:A.SIZE=original_size

class Paths(unittest.TestCase):
    def test_new_outputs_only(self):
        with tempfile.TemporaryDirectory(prefix='flame-path-fixture-') as work:
            w=P(work)
            args={}
            for n in A.INPUT_NAMES:
                f=w/n;f.write_bytes(n.encode());args[n]=f
            args.update(dest=w/A.TARGET_NAME,out=w/'audit')
            checked=A.preflight_paths(argparse.Namespace(**args))
            self.assertEqual(checked.dest,args['dest']);self.assertFalse(checked.dest.exists())
            self.assertFalse(checked.out.exists())
            def reject(**extra):
                with self.assertRaises(RuntimeError):A.preflight_paths(argparse.Namespace(**dict(args,**extra)))
            args['dest'].write_bytes(b'keep')
            reject();self.assertEqual(args['dest'].read_bytes(),b'keep');args['dest'].unlink()
            args['out'].mkdir();reject();args['out'].rmdir()
            args['dest'].symlink_to(w/'does-not-exist');reject();args['dest'].unlink()
            alias=w/'alias';alias.symlink_to(args['r7']);reject(hal=alias);alias.unlink()
            alias.hardlink_to(args['r7']);reject(hal=alias);alias.unlink()
            reject(out=args['dest']);reject(dest=w/'other.img');reject(r8=args['r7'])
            reject(dest=w/'missing'/A.TARGET_NAME)
            for n in A.INPUT_NAMES:self.assertEqual(args[n].read_bytes(),n.encode())

class Ext4(unittest.TestCase):
    def test_identical_rebuild_and_shrink(self):
        for name in ('mke2fs','debugfs','e2fsck'):
            if not shutil.which(name):self.skipTest(f'{name} not installed')
        v=subprocess.run(['debugfs','-V'],capture_output=True,env=A.ext4_env()).stderr
        if b'debugfs 1.47.2' not in v:self.skipTest('requires pinned debugfs 1.47.2')
        with tempfile.TemporaryDirectory(prefix='flame-ext4-fixture-') as work:
            w=P(work);base=w/'base.img';B=A.BLK
            base.write_bytes(b'')
            with base.open('r+b') as f:f.truncate(16*1024*1024)
            subprocess.run(['mke2fs','-q','-F','-t','ext4','-b',str(B),str(base)],check=True,env=A.ext4_env())
            src=w/'payload';src.write_bytes(b'A'*B+b'\0'*B+b'B'*3000)
            keep=w/'keep';keep.write_bytes(b'UNCHANGED'*800)
            # The only host file paths are these synthetic files in this test.
            for q,t in ((src,'/target'),(keep,'/keep')):
                s=A.run(base,[f'write "{q}" {t}'],True)
                self.assertIn('Allocated inode:',s)
            A.run(base,['ea_set /target user.test fixture'],True)
            paths=['/','/target','/keep']
            orig=A.st(base,paths);orig_ea=A.eavalues(base,orig);orig_maps=A.mapping(base,paths)
            original=A.sha(base)
            payload=(b'C'*B+b'X'*B+b'D'*B+b'E'*B+b'F'*616)
            targets=[]
            for name in ('a.img','b.img'):
                dst=w/name;shutil.copyfile(base,dst)
                cmds=[f'bmap -a /target {i}' for i in range(5)]+[f'set_inode_field /target size {len(payload)}']
                mut=A.rows_from(A.run(dst,cmds,True),cmds)
                now=A.st(dst,paths);A.check_invariants(orig['/target'],now['/target'])
                self.assertEqual(orig['/'],now['/']);self.assertEqual(orig['/keep'],now['/keep'])
                maps=A.mapping(dst,paths);self.assertEqual(orig_maps['/keep'],maps['/keep'])
                check=[f'bmap /target {i}' for i in range(5)]
                reread=A.rows_from(A.run(dst,check),check)
                with dst.open('r+b',buffering=0) as f:
                    for i,c in enumerate(check):
                        block=int(reread[c]);self.assertEqual(block,int(mut[f'bmap -a /target {i}']))
                        self.assertIn(block,maps['/target']);self.assertNotIn(block,maps['/keep']);self.assertNotIn(block,maps['/'])
                        f.seek(block*B);self.assertEqual(f.write(payload[i*B:(i+1)*B].ljust(B,b'\0')),B)
                self.assertEqual(A.cat(dst,'/target'),payload)
                self.assertEqual(A.cat(dst,'/keep'),keep.read_bytes())
                self.assertEqual(A.eavalues(dst,A.st(dst,paths)),orig_ea)
                A.fsck(dst)
                with dst.open('rb') as f:
                    f.seek(1024+0x30)
                    self.assertEqual(struct.unpack('<I',f.read(4))[0],A.FROZEN_FS_WTIME)
                targets.append(dst)
            self.assertEqual(A.sha(targets[0]),A.sha(targets[1]))
            self.assertEqual(A.sha(base),original)
            dst=targets[0];A.run(dst,['punch /target 2 4','set_inode_field /target size 6000'],True)
            A.check_invariants(orig['/target'],A.st(dst,paths)['/target'])
            self.assertEqual(A.cat(dst,'/target'),payload[:6000])
            self.assertEqual(A.eavalues(dst,A.st(dst,paths)),orig_ea)
            A.fsck(dst)
if __name__=='__main__':unittest.main(verbosity=2)
