"""Synthetic metadata only. Never save or install a generated qualification lock."""
from stage import generate,sha
import json, tempfile, unittest, xml.etree.ElementTree as ET
from pathlib import Path
class Test(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.p=Path(t.name)
        self.d=dict(scope='native-reviewed-private-c2-only',release='unit-test',mask=8194,
                    notes=sha(b'notes'),receipts={})
        for k in ['core','dec','enc']:
            (self.p/f'venus-{k}.ko').write_bytes(k.encode())
            self.d[k]=sha(k.encode())
        for c in ['avc','hevc']:
            for z in ['640x480','1280x720']:
                k=c+'-'+z
                self.d['receipts'][k]=sha(k.encode())
    def run_case(self,approval=None):
        x=self.p/'test.xml'
        x.write_text('<MediaCodecs><Decoders/></MediaCodecs>')
        raw=json.dumps(self.d).encode()
        target,src=generate(raw,approval or sha(raw),self.p,x)
        self.assertEqual(target,self.d['enc'])
        tree=ET.parse(x)
        self.assertIsNotNone(tree.find('Decoders'))
        nodes=tree.findall('Encoders/MediaCodec')
        self.assertEqual(len(nodes),len(self.d['receipts']))
        for n in nodes:
            self.assertIn(n.attrib['name'],src)
            self.assertEqual(n.attrib['rank'],'65536')
            size=n.find("Limit[@name='size']")
            self.assertEqual(size.attrib['min'],size.attrib['max'])
        self.assertEqual(src.count('nullptr'),len(nodes))
    def test_all(self): self.run_case()
    def test_avc(self):
        self.d['mask']=2
        self.d['receipts']={k:v for k,v in self.d['receipts'].items() if k.startswith('avc')}
        self.run_case()
    def test_mask(self):
        self.d['mask']=2
        self.assertRaises(ValueError,self.run_case)
    def test_reuse(self):
        d=self.d['receipts']
        d['avc-640x480']=d['hevc-640x480']
        self.assertRaises(ValueError,self.run_case)
    def test_missing(self):
        self.d['receipts'].popitem()
        self.assertRaises(ValueError,self.run_case)
    def test_module(self):
        self.d['enc']=sha(b'other')
        self.assertRaises(ValueError,self.run_case)
    def test_unreviewed(self): self.assertRaises(ValueError,self.run_case,sha(b'other'))
if __name__=='__main__':unittest.main()
