#!/usr/bin/env python3
"""Compile real candidate scope, event and PM routines with host-only boundaries."""
from pathlib import Path
import re, subprocess, tempfile
P=Path(__file__).resolve().parent
s=(P/'work/drivers/soc/qcom/smp2p.c').read_text()
def fn(n):
 m=re.search(r'^static (?:bool|int|void|irqreturn_t) '+n+r'\(.*?^\}',s,re.M|re.S)
 assert m,n
 return m.group()
defines='\n'.join(re.findall(r'^#define FLAME_SEE_.*$',s,re.M))
src=(P/'fixture.c').read_text().replace('/* CANDIDATE */',defines+'\n'+'\n'.join(fn(n) for n in (
 'flame_sleepstate_match','flame_sleepstate_observe','flame_sleepstate_name','flame_sleepstate_find','flame_sleepstate_scan','flame_sleepstate_parent_irq',
 'flame_sleepstate_write','flame_sleepstate_pm_notifier')))
with tempfile.TemporaryDirectory(prefix='flame-see-fixture-') as d:
 p=Path(d)/'f.c';exe=Path(d)/'f'
 p.write_text(src)
 subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-Wno-unused-parameter',
                 '-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer',
                 str(p),'-o',str(exe)],check=True)
 subprocess.run([str(exe)],check=True,timeout=15)
# Check actual probe/remove operations ordering and board-only paths.
for a,b in [
 ('ret = flame_sleepstate_setup(smp2p);','ret = devm_request_threaded_irq(&pdev->dev, irq,'),
 ('ret = dev_pm_set_wake_irq(&pdev->dev, irq);','ret = register_pm_notifier(&smp2p->flame_sleep_nb);'),
 ('flame_sleep_nb.priority = INT_MAX;','ret = register_pm_notifier(&smp2p->flame_sleep_nb);'),
 ('set_wake_irq_fail:\n','devm_free_irq(&pdev->dev, irq, smp2p);'),
 ('unregister_pm_notifier(&smp2p->flame_sleep_nb);','devm_free_irq(&pdev->dev, smp2p->flame_irq, smp2p);'),
 ('devm_free_irq(&pdev->dev, smp2p->flame_irq, smp2p);','flame_sleepstate_destroy(smp2p);'),
 ]:
 x=s.index(a);assert s.index(b,x)>x,(a,b)
assert 'smp2p->flame_see ? flame_sleepstate_parent_irq : NULL' in s
assert 'if (!smp2p->flame_see)\n\t\tdevice_set_wakeup_capable' in s
assert 'if (smp2p->flame_see)\n\t\tpm_relax(smp2p->dev);' in s
print('PASS 9 source lifetime/order checks; no hardware accessed')
