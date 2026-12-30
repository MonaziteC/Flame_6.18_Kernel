#!/usr/bin/env python3
"""Read back a compiled Flame wide RGB media graph; no device action, no playback."""
import subprocess,sys
b=sys.argv[1]
def get(node,prop,t='s'):
    return subprocess.check_output(['fdtget','-t',t,b,node,prop],text=True).strip()
def ints(n,p):return [int(v,16) for v in get(n,p,'x').split()]
def equal(actual,want,label):
    if actual!=want:raise SystemExit(f'FAIL {label}: {actual!r} != {want!r}')
def ph(n):return ints(n,'phandle')[0]
def kids(n):return subprocess.check_output(['fdtget','-l',b,n],text=True).split()
p='/soc@0'; cam=p+'/camss@ac65000'; cci=p+'/cci@ac4b000'; bus=cci+'/i2c-bus@0'; sensor=bus+'/camera@10'
ep=sensor+'/port/endpoint'; phy=cam+'/ports/port@3/endpoint'
pmic=p+'/geniqup@ac0000/i2c@a84000/pmic@60'; r=pmic+'/regulators/'
pmg=p+'/spmi@c440000/pmic@4/gpio@c000'; mclk=p+'/pinctrl@3100000/cam-wide-mclk-state'; reset=pmg+'/cam-wide-reset-state'; cc=p+'/clock-controller@ad00000'
equal(get('/','model'),'Google Pixel 4','board')
for n in cam,cci,bus,pmic:equal(get(n,'status'),'okay',n)
equal(get(cci+'/i2c-bus@1','status'),'disabled','unused telephoto CCI')
equal(get(p+'/cci@ac4a000','status'),'disabled','unused front CCI')
equal(kids(bus),['camera@10'],'only rear wide on bus')
equal(get(sensor,'compatible'),'google,flame-imx363 sony,imx363','sensor')
equal(ints(sensor,'reg'),[0x10],'7-bit address')
equal(ints(sensor,'clock-frequency'),[24_000_000],'external clock')
equal(ints(sensor,'clocks'),[ph(cc),87],'MCLK2')
equal(ints(sensor,'pinctrl-0'),[ph(mclk),ph(reset)],'sensor pinctrl providers')
equal(get(mclk,'pins'),'gpio15','clock pin'); equal(get(mclk,'function'),'cam_mclk','clock mux')
equal(get(reset,'pins'),'gpio9','reset pin'); equal(ints(sensor,'reset-gpios'),[ph(pmg),9,0],'power-on reset high')
for attr,node,voltage in [('vana','LDO14',2800000),('vdig','LDO1',1100000),('vio','LDO5',1800000),('vaf','LDO12',2800000),('vextra0','LDO15',1850000),('vextra1','LDO6',2800000),('vextra2','BUCK',1350000),('vextra3','BUCKBOOST',3300000)]:
    n=r+node
    equal(ints(sensor,attr+'-supply'),[ph(n)],attr+' supply')
    for limit in ['min','max']:equal(ints(n,f'regulator-{limit}-microvolt'),[voltage],n)
for n in '0','1','2':
    equal(kids(cam+'/ports/port@'+n),[],'no additional camera endpoint '+n)
equal(ints(ep,'remote-endpoint'),[ph(phy)],'source graph')
equal(ints(phy,'remote-endpoint'),[ph(ep)],'sink graph')
equal(ints(ep,'data-lanes'),[1,2,3,4],'source data lanes')
equal(ints(phy,'data-lanes'),[0,1,2,3],'sink data lanes')
equal(ints(ep,'link-frequencies'),[0,321000000,0,636000000],'sensor frequencies')
j=get(cam,'reg-names').split().index('csiphy3')
equal(ints(cam,'reg')[4*j:4*j+4],[0,0xac68000,0,0x1000],'receiver MMIO')
k=get(cam,'interrupt-names').split().index('csiphy3')
equal(ints(cam,'interrupts')[3*k:3*k+3],[0,448,1],'receiver SPI IRQ')
print('PASS: CCI1/master0 -> IMX363 -> PHY3@0xac68000/SPI448; eight supplies, MCLK2/reset, graph links, lanes and inactive unrelated sensors.')
