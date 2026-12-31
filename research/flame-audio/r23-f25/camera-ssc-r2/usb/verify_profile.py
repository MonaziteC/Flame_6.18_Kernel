#!/usr/bin/env python3
"""Offline structural release checks on the DTB *inside* an Android v2 boot image.
No device writes, no source mutation. Accept a raw DTB with --dtb for preflight.
Exit 0 means this narrow contract, not sound/USB functionality, was verified.
"""
import argparse, hashlib, json, re, struct, sys
from pathlib import Path

class GateError(ValueError): pass
def must(test, msg):
    if not test: raise GateError(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
def unpack(path):
    with open(path,'rb') as f:
        h=f.read(4096)
        u=lambda off: struct.unpack_from('<I',h,off)[0]
        must(h[:8]==b'ANDROID!' and (u(36),u(40),u(1644))==(4096,2,1660),'not Flame boot v2')
        digest=hashlib.sha1()
        for i in (8,16,24,1632,1648):
            n=u(i); must(n<=64<<20,'oversize part'); b=f.read(n)
            must(len(b)==n,'truncated v2 part')
            digest.update(b);digest.update(struct.pack('<I',n));pad=f.read((-n)%4096)
            must(len(pad)==(-n)%4096 and not any(pad),'invalid padding')
        must(not f.read(1) and digest.digest()==h[576:596],'boot v2 ID or size mismatch')
        return b

def parse(b):
    must(len(b)>=40,'short FDT')
    magic,total,s,t,r,v,lv,cp,nt,ns=struct.unpack_from('>10I',b)
    must(magic==0xd00dfeed and total==len(b) and t+nt<=total and s+ns<=total,'bad FDT layout')
    st=b[t:t+nt]; data=b[s:s+ns]; i=0; nodes={}; stack=[]
    while i<len(data):
        tok=struct.unpack_from('>I',data,i)[0]; i+=4
        if tok==1:
            j=data.index(b'\0',i); stack.append(data[i:j].decode()); i=(j+4)&~3
            key='/'.join(stack) or '/'; must(key not in nodes,'duplicate node'); nodes[key]={}
        elif tok==2: must(stack,'unbalanced FDT');stack.pop()
        elif tok==3:
            n,o=struct.unpack_from('>II',data,i); i+=8
            k=st[o:st.index(b'\0',o)].decode()
            must(i+n<=len(data) and stack,'bad FDT property')
            props=nodes['/'.join(stack) or '/'];must(k not in props,'duplicate prop');props[k]=data[i:i+n]
            i=(i+n+3)&~3
        elif tok==4: pass
        elif tok==9: must(not stack,'unbalanced end'); return nodes
        else: raise GateError('invalid FDT token')
    raise GateError('no FDT END')
def n(v): return int.from_bytes(v,'big') if v is not None and len(v)==4 else None
def strs(v): return v.rstrip(b'\0').split(b'\0')
def active(t,p):
    while p!='/':
        if t[p].get('status',b'okay\0') not in (b'okay\0',b'ok\0'): return False
        p=p.rsplit('/',1)[0] or '/'
    return True
def bycomp(t,s): return [p for p,a in t.items() if s.encode() in strs(a.get('compatible',b''))]
def verify(t):
    failures=[]
    def chk(c,label):
        if not c: failures.append(label)
    def ref(k): return {n(a[k]):p for p,a in t.items() if k in a and n(a[k]) is not None}
    refs=ref('phandle')
    amps=bycomp(t,'cirrus,cs35l36')
    chk(len(amps)==2,'expected exactly two CS35L36 amps')
    ids={}
    for p in amps:
        a=t[p]; address=n(a.get('reg')); ids[address]=p
        chk(active(t,p),'disabled: '+p)
        for k,v in [('cirrus,boost-ctl-millivolt',10000),('cirrus,boost-peak-milliamp',3700),('cirrus,temp-warn-threshold',1),('cirrus,boost-ctl-select',1),('cirrus,boost-ind-nanohenry',1000)]:
            chk(n(a.get(k))==v,f'{p}/{k}: expected {v}, got {n(a.get(k))}')
        for k in ['cirrus,safe-volume-clamp','cirrus,multi-amp-mode']:
            chk(a.get(k)==b'',f'{p}/{k}: guard absent')
        chk(a.get('sound-name-prefix')=={0x40:b'Bottom\0',0x41:b'Top\0'}.get(address),f'{p}: invalid amp identity')
    chk(set(ids)=={0x40,0x41},'unexpected amp addresses')
    cards=bycomp(t,'qcom,sm8150-sndcard')
    chk(cards==['/sound'] and active(t,'/sound'),'missing active /sound')
    cf=t.get('/sound/speaker-dai-link/codec',{}).get('sound-dai',b'')
    if len(cf)==8:
        got=[refs.get(v) for v in struct.unpack('>2I',cf)]
        chk(got==[ids.get(0x41),ids.get(0x40)],'speaker link not ordered Top@41, Bottom@40')
    else: chk(False,'speaker link has wrong number of amps')
    dlist=[p for p,a in t.items() if 'snps,dwc3'.encode() in strs(a.get('compatible',b'')) and active(t,p)]
    # There is a second disabled controller; only the active peripheral must advertise SS+.
    chk(len(dlist)==1,'expected one enabled DWC3')
    for p in dlist:
        a=t[p]; par=t[p.rsplit('/',1)[0]]
        chk(a.get('dr_mode')==b'peripheral\0' and 'usb-role-switch' not in a,'not fixed peripheral')
        chk(a.get('maximum-speed')==b'super-speed-plus\0','missing deployed USB SuperSpeed Plus profile')
        chk(strs(a.get('phy-names',b''))==[b'usb2-phy',b'usb3-phy'],'missing deployed USB PHY')
        chk('google,flame-vbus-status' in par and 'qcom,select-utmi-as-pipe-clk' not in par,'VBUS/PIPE profile differs')
        vin=refs.get(n(par.get('google,flame-vbus-status')))
        chk(vin in bycomp(t,'google,flame-pm8150b-usbin-status') and active(t,vin),'unexpected or disabled PMIC VBUS status provider')
        phys=a.get('phys',b'')
        if len(phys)==12:
            hs,ss,mux=struct.unpack('>3I',phys)
            hp,sp=refs.get(hs),refs.get(ss)
            chk(hp=='/soc@0/phy@88e2000' and active(t,hp),'USB HS PHY absent/disabled')
            chk(sp=='/soc@0/phy@88e8000' and active(t,sp) and mux==0,'QMP PHY absent/disabled or wrong lane mode')
            if sp in t:
                for key,path in [('vdda-phy-supply','/soc@0/rsc@18200000/pm8150l-rpmh-regulators/ldo3'),('vdda-pll-supply','/soc@0/rsc@18200000/pm8150-rpmh-regulators/ldo5')]:
                    chk(refs.get(n(t[sp].get(key)))==path,sp+'/'+key)
                chk('mode-switch' in t[sp] and 'orientation-switch' in t[sp],'QMP switch binding absent')
        else: chk(False,'USB PHY handle/argument count differs')
    dps=bycomp(t,'qcom,sm8150-dp')
    chk(len(dps)==1 and t[dps[0]].get('status')==b'disabled\0','displayport must remain explicitly disabled')
    # The donor QMP code calls of_graph_get_remote_node(...,2,0); upstream
    # specifically rejects an unavailable remote. Ensure its sole remote is
    # the disabled controller and never some other enabled node.
    r=refs.get(n(t.get('/soc@0/phy@88e8000/ports/port@2/endpoint',{}).get('remote-endpoint')))
    chk(len(dps)==1 and r==dps[0]+'/ports/port@1/endpoint','unexpected live DP endpoint for QMP')
    connectors=bycomp(t,'usb-c-connector')
    chk(len(connectors)==1,'no single USB-C connector')
    for p in connectors:
        a=t[p]
        chk(a.get('data-role')==b'device\0' and a.get('power-role')==b'sink\0' and not {'sink-vdos','sink-vdos-v1','source-pdos','try-power-role'}.intersection(a),'not the fixed UFP/sink descriptor')
        chk(a.get('sink-pdos')==struct.pack('>2I',0x0401912c,0x0002d0dc),'deployed sink PDO list differs')
        chk(not any(q.startswith(p+'/altmodes') for q in t),'unexpected advertised altmode')
        ep=p+'/ports/port@1/endpoint';qmp='/soc@0/phy@88e8000/ports/port@0/endpoint'
        chk(refs.get(n(t.get(ep,{}).get('remote-endpoint')))==qmp and refs.get(n(t.get(qmp,{}).get('remote-endpoint')))==ep,'QMP <-> USB-C endpoint is not reciprocal')
    return failures
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('input');ap.add_argument('--dtb',action='store_true');ap.add_argument('--require-original-dtb',action='store_true',help='extra byte-level lock for an unmodified F25 DTB only')
    a=ap.parse_args()
    try:
        b=Path(a.input).read_bytes() if a.dtb else unpack(a.input)
        errs=verify(parse(b));h=sha(b)
        if a.require_original_dtb and h!='4754302c5ca655647340736b4de58df9c2a90927a1335877b35c08ba85f03009': errs.append('not byte-identical to deployed F25 DTB')
        print(json.dumps(dict(dtb_sha256=h,dtb_size=len(b),ok=not errs,failures=errs),indent=2))
        sys.exit(1 if errs else 0)
    except (ValueError,IndexError,KeyError,struct.error,OSError) as e:
        print('INVALID:',e,file=sys.stderr);sys.exit(2)
