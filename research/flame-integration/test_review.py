import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import uuid
import review

class ReviewTest(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root=Path(td.name)
        self.report=root/'report.json'
        self.d=review.template()
        self.d.update(build='fixture',revision='a'*40)
        def sample(item,name):
            f=root/name
            f.write_text(name)
            item.update(file=name,sha256=hashlib.sha256(f.read_bytes()).hexdigest())
        for k,item in self.d['artifacts'].items():
            sample(item,k)
        for i,boot in enumerate(self.d['boots']):
            boot.update(uuid=str(uuid.uuid4()),build='fixture')
            for k,item in boot['checks'].items():
                item.update(result='pass',observation='synthetic test')
                sample(item,str(i)+k)
    def verify(self):
        self.report.write_text(json.dumps(self.d))
        review.check(self.report)
    def test_complete_inventory(self):
        self.verify()
    def test_failed_item(self):
        for k,item in self.d['boots'][1]['checks'].items():
            with self.subTest(k=k), self.assertRaises(ValueError):
                item['result']='untested'
                self.verify()
            item['result']='pass'
    def test_mix(self):
        self.d['boots'][1]['build']='other'
        self.assertRaises(ValueError,self.verify)
    def test_reuse(self):
        self.d['boots'][1]['checks']=self.d['boots'][0]['checks']
        self.assertRaises(ValueError,self.verify)
    def test_tamper(self):
        (self.report.parent/'vendor').write_text('changed')
        self.assertRaises(ValueError,self.verify)
    def test_reboot(self):
        self.d['boots'].pop()
        self.assertRaises(ValueError,self.verify)
