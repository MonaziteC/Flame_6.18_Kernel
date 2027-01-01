#!/usr/bin/env python3
"""Offline tests for the public recipe contracts; intentionally no adb or Android device."""
import hashlib, importlib.util, json, subprocess, tempfile, unittest
from pathlib import Path
from assemble import tree_id
HERE=Path(__file__).resolve().parent
def load(name):
 s=importlib.util.spec_from_file_location(name,HERE/(name+'.py'));m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

class RecipeTests(unittest.TestCase):
 def test_git_identity(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);subprocess.run(['git','init','-q',p],check=True)
   (p/'bin').write_text('alpha\n');(p/'bin').chmod(0o755);(p/'a').mkdir();(p/'a/file').write_bytes(b'123');(p/'a-link').symlink_to('a/file')
   subprocess.run(['git','-C',p,'add','.'],check=True)
   expect=subprocess.check_output(['git','-C',p,'write-tree'],text=True).strip()
   self.assertEqual(tree_id(p),expect)
   (p/'bin').chmod(0o644);self.assertNotEqual(tree_id(p),expect)
 def test_dependency_links_after_relocation(self):
  check=load('hydrate-deps').check_final_links
  with tempfile.TemporaryDirectory() as t:
   root=Path(t)/'deps';nested=root/'staging'/'out';nested.mkdir(parents=True)
   (nested/'sibling').symlink_to('../../relative-destination')
   check(root)
   relocated=root/'committed';nested.rename(relocated)
   with self.assertRaises(ValueError):check(root)
 def test_compile_and_link_pin_counts(self):
  t=json.loads((HERE/'target-lock.json').read_text());s=json.loads((HERE/'source-lock.json').read_text());d=json.loads((HERE/'deps-lock.json').read_text())
  self.assertFalse(t['public_registered']);self.assertFalse(t['runtime_tested'])
  self.assertEqual(len(d['source_directories']),41);self.assertEqual(len(t['objects']),23);self.assertEqual(len(t['archives']),3)
  self.assertEqual(s['repository_inputs']['f25-paced-avc/0001-paced-split.patch'],'dcfbed341ad8ac42eae1339852611479bc5383d7934b63b481a26cf04b623c5b')
  self.assertEqual(t['original_build']['elf_sha256'],'ea328f004ce60a9a8b036c2987bdf2e86a9833a7e28075e38b526bf564d1ad21')
 def test_compile_prefixes(self):
  pick=load('build-archives').diagnostic_prefix;suffix=b'/libchrome/base/memory/ref_counted.h'
  self.assertEqual(pick(None,None),'/flame-r12-deps')
  with tempfile.TemporaryDirectory() as temp:
   p=Path(temp)/'fixture'
   def choose(b):
    p.write_bytes(b);return pick(p,hashlib.sha256(b).hexdigest())
   self.assertEqual(choose(b'\0/reference'+suffix+b'\0'),'/reference')
   for bad in (b'none',b'\0/one'+suffix+b'\0/two'+suffix+b'\0',b'\0/bad/../x'+suffix+b'\0',b'\0/bad!x'+suffix+b'\0'):
    with self.assertRaises(ValueError):choose(bad)
   with self.assertRaises(ValueError):pick(p,'0'*64)
if __name__=='__main__':unittest.main()
