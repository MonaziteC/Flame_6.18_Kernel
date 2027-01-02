import unittest
from pads import explain

class Pads(unittest.TestCase):
    def test_fields(self):
        p=dict(rc=0,mux=0,drive=1,oe=0,pull=0,latch=0,sample=0)
        q=dict(rc=0,type=16,subtype=17,mode=0,vin=1,pull=0,dtest=0,source=0,drive=1,enable=1,status=0)
        r=dict(preflight="preflight 0 stage=cold-preparation-admissible",
               pin_state=dict(pon=p.copy(),intb=p.copy(),ready=q.copy(),perst=q.copy(),fw=q.copy()))
        self.assertEqual(explain(r),[])
        for pin,field,v in [('pon','sample',1),('intb','oe',1),('ready','vin',2),
                            ('ready','mode',1),('fw','status',1),('perst','drive',0),
                            ('perst','drive',49),('pon','rc',-71)]:
            pad=r['pin_state'][pin]
            old=pad[field];pad[field]=v
            self.assertTrue(any(x.startswith(pin+'.'+field+'=') for x in explain(r)))
            pad[field]=old
