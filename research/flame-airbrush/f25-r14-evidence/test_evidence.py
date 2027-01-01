"""Host sysfs fixture, offline unsigned; no Android device needed."""
import unittest, tempfile, subprocess, json, os, sys, importlib.util
from pathlib import Path
P=Path(__file__).resolve().parent
sp=importlib.util.spec_from_file_location('ev',P/'Check-Airbrush-Evidence.py')
ev=importlib.util.module_from_spec(sp); sp.loader.exec_module(ev)
class Files(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.s=Path(self.tmp.name)/'sys'
        self.fs=self.s/'firmware/devicetree/base'; self.ctl=self.s/'devices/platform/soc/c84000.i2c'
        self.ad=self.ctl/'i2c-123'; self.bus=self.s/'bus/i2c/devices'; self.pci=self.s/'bus/pci/devices'
        self.db=self.s/'bus/platform/drivers/geni_i2c'; self.ep=self.pci/'0001:01:00.0'
        for p in [self.fs/ev.BUS[1:],self.ad,self.db,self.pci,self.bus]: p.mkdir(parents=True)
        (self.bus/'i2c-123').symlink_to(self.ad)
        (self.ad/'of_node').symlink_to(self.fs/ev.BUS[1:]); (self.ctl/'of_node').symlink_to(self.fs/ev.BUS[1:])
        (self.ctl/'subsystem').symlink_to(self.s/'bus/platform')
        (self.ctl/'driver').symlink_to(self.db); (self.ad/'name').write_text('Geni-I2C\n')
    def snap(self):
        s=subprocess.run(['sh','-c',ev.TOPO],env={'PATH':os.defpath,'S':str(self.s)},check=True,stdout=subprocess.PIPE,text=True)
        return ev.topo(s.stdout)
    def test_actual_parent_not_device(self):
        self.assertFalse((self.ad/'device').exists()); j=self.snap()
        self.assertEqual(j['controller'],'geni_i2c'); self.assertEqual(j['matches'][0]['number'],'123')
        self.assertEqual(j['endpoint_0001_01_00_0']['state'],'not_enumerated')
    def test_other_driver_and_client(self):
        q=self.db.parent/'other';q.mkdir()
        (self.ctl/'driver').unlink();(self.ctl/'driver').symlink_to(q)
        (self.bus/'123-0066').mkdir();j=self.snap()
        self.assertEqual(j['controller'],'other_platform_driver')
        self.assertEqual(j['matches'][0]['i2c_0x66_client'],'registered')
    def test_wrapped_different_of(self):
        (self.ctl/'of_node').unlink(); (self.fs/'unrelated').mkdir()
        (self.ctl/'of_node').symlink_to(self.fs/'unrelated')
        self.assertEqual(self.snap()['controller'],'unresolved')
    def test_broken_driver_does_not_identify(self):
        self.db.rmdir(); self.assertNotEqual(self.snap()['controller'],'geni_i2c')
    def test_ambiguous(self):
        (self.bus/'i2c-124').symlink_to(self.ad)
        self.assertEqual(self.snap()['controller'],'ambiguous')
    def test_bound_wrong_name(self):
        (self.ad/'name').write_text('other');self.assertEqual(self.snap()['controller'],'inconsistent_name')
    def test_observed_pci_identity(self):
        self.ep.mkdir();(self.ep/'vendor').write_text('0x1ae0');(self.ep/'device').write_text('0xabcd')
        self.assertEqual(self.snap()['endpoint_0001_01_00_0']['state'],'airbrush_id_enumerated')
        (self.ep/'device').write_text('0xabce');self.assertEqual(self.snap()['endpoint_0001_01_00_0']['state'],'other_pci_id')
    def test_gpio(self):
        b=self.s/'bus/gpio/devices';b.mkdir(parents=True)
        n=self.fs/ev.r13.PM[1:];n.mkdir(parents=True)
        c=self.s/'gdev';g=c/'gpiochip1';g.mkdir(parents=True)
        (c/'of_node').symlink_to(n); (c/'driver').symlink_to(self.db); (b/'gpiochip1').symlink_to(g)
        self.assertEqual(self.snap()['gpio_provider_observations'],{'pon_tlmm':0,'ready_pmic':1})
    def test_diff_no_private_data(self):
        j=ev.dt_diff({'/chosen':{'private':b'no'},'/memory@123':{},'/known':{'field':b'ok'},'/x':{}},
                    {'/chosen':{'private':b'other'},'/memory@456':{},'/known':{'field':b'confidential','unknownsecret':b'cust'},'/unknownprivatepath':{}})
        self.assertEqual(j['reference_property_examples'],[(''+'/known','field','changed')]); self.assertEqual(j['added_unknown_nodes'],1)
        for token in ['unknownsecret','unknownprivatepath','confidential','chosen','memory@']:self.assertNotIn(token,json.dumps(j))
    def test_ref_gate(self):
        x=(P/'r13-reference.dtb').read_bytes()
        self.assertEqual(ev.r13.sha(x),ev.REF_SHA);self.assertEqual(ev.r13.dt_gate(x),ev.REF_GATE)
    def test_invalid_pci(self):
        with self.assertRaises(ev.r13.Stop):ev.topo('i2c_bus|visible\npci|visible|0x1ae0|not-a-number')
    def test_venus_marker_and_modules(self):
        class A:
            def __init__(self,state):self.state=state;self.cmd=None
            def query(self,cmd):self.cmd=cmd;return self.state
        boot='12345678-1234-4234-8234-123456789abc'; epoch=boot+'/11/123'
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);logs=root/'VenusLogs';logs.mkdir()
            for state,msg in [('unknown','cannot verify'),('module','already loaded'),('marker','remote Venus attempt')]:
                a=A(state)
                with self.assertRaisesRegex(ev.r13.Stop,msg):ev.guard_v(a,epoch,root)
                self.assertIn('flame-venus-r13-'+boot,a.cmd)
            ev.guard_v(A('clear'),epoch,root)
            (logs/('boot-'+boot+'.gate-attempted')).touch();a=A('clear')
            with self.assertRaisesRegex(ev.r13.Stop,'local Venus attempt'):ev.guard_v(a,epoch,root)
            self.assertIsNone(a.cmd)
    def test_no_fake_pmic(self):
        class A:
            def __init__(self,restarts=False):self.n=0;self.restarts=restarts
            def devices(self):pass
            def epoch(self):
                self.n+=1; return '12345678-1234-4234-8234-123456789abc/12/'+str(self.n if self.restarts else 1)
            def raw(self,x):
                if 'firmware/fdt' in x: return (P/'r13-reference.dtb').read_bytes()
                raise ev.r13.Stop('notes restricted')
            def query(self,x):
                if x=='getprop ro.product.device':return 'flame'
                if x=='uname -r':return ev.RELEASE
                if x.startswith('p=/sys/bus/pci'):return 'unverified -61'
                if x.startswith('if ! [ -r /data/local/tmp ]'):return 'clear'
                if x.startswith('S=/sys;'):return 'i2c_bus|visible\nadapter|123|geni_i2c|yes|not_visible\npci|not_enumerated'
                raise AssertionError(x)
        j=ev.report(A())
        self.assertEqual(j['hardware_identity'],'Airbrush PCI identity not established')
        self.assertFalse(j['r13_kernel_identity']);self.assertFalse(j['new_pmic_measurement'])
        with self.assertRaises(ev.r13.Stop):ev.report(A(True))
if __name__=='__main__':unittest.main()
