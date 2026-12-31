#!/usr/bin/env python3
"""Check protected F25 Audio DT graph against a known, hashed, *independent* donor.
Use original F25 if present. F15 is only a documented lower bound; never label it F25.
No package/module/phone writes. Compares phandles by full path plus binding-defined args.
"""
import argparse, hashlib, struct, sys
from pathlib import Path
F15="9b76c97d9e04fd2d779a277366f46f7ac03cef50af27bba8d1abd81923df637b"
F25="4754302c5ca655647340736b4de58df9c2a90927a1335877b35c08ba85f03009"
def u32(b,i=0): return struct.unpack_from(">I",b,i)[0]
def cells(b):
    if len(b)%4: raise ValueError("invalid cell array")
    return list(struct.unpack(">"+str(len(b)//4)+"I",b))
def tree(blob):
    if len(blob)<40 or u32(blob)!=0xd00dfeed or u32(blob,4)!=len(blob): raise ValueError("not a DTB")
    off,s=u32(blob,8),u32(blob,12)
    end=off+u32(blob,36); strings=blob[s:s+u32(blob,32)]
    if end>len(blob) or s+u32(blob,32)>len(blob) or off<40 or s<40: raise ValueError("truncated")
    out={}; stack=[]
    while off<end:
        tag=u32(blob,off); off+=4
        if tag==1:
            e=blob.index(b'\0',off,end); stack.append(blob[off:e].decode()); off=(e+4)&~3
            path="/".join(stack) or "/"
            if path in out: raise ValueError(path)
            out[path]={}
        elif tag==2:
            if not stack:raise ValueError("unbalanced close")
            stack.pop()
        elif tag==3:
            n,k=struct.unpack_from(">II",blob,off);off+=8
            name=strings[k:strings.index(b'\0',k)].decode()
            node=out["/".join(stack) or "/"]
            if name in node or off+n>end:raise ValueError(name)
            node[name]=blob[off:off+n];off=(off+n+3)&~3
        elif tag==4:pass
        elif tag==9:
            if stack or off!=end or "/" not in out: raise ValueError("unbalanced or trailing FDT")
            return out
        else:raise ValueError("invalid token")
    raise ValueError("missing FDT_END")
def compat(node):return node.get('compatible',b'').rstrip(b'\0').split(b'\0')
ARRAY={"iommus":"#iommu-cells","sound-dai":"#sound-dai-cells","interrupts-extended":"#interrupt-cells","power-domains":"#power-domain-cells","clocks":"#clock-cells","assigned-clocks":"#clock-cells","assigned-clock-parents":"#clock-cells","mboxes":"#mbox-cells","resets":"#reset-cells","interconnects":"#interconnect-cells","dmas":"#dma-cells","qcom,smem-states":"#qcom,smem-state-cells","io-channels":"#io-channel-cells"}
HANDLES={"memory-region","interrupt-parent","qcom,qmp","google,calibration-owner","google,apr-core","required-opps","operating-points-v2","remote-endpoint","msi-parent"}
def projection(d):
    h={}
    for p,n in d.items():
        if 'phandle' not in n and 'linux,phandle' not in n:continue
        val=n.get('phandle',n.get('linux,phandle'))
        if len(val)!=4 or n.get('linux,phandle',val)!=val:raise ValueError("invalid phandle")
        val=u32(val)
        if val in h or val in (0,0xffffffff):raise ValueError("duplicate or reserved phandle")
        h[val]=p
    adsp='/soc@0/remoteproc@17300000'
    if adsp not in d:raise ValueError("missing ADSP")
    chosen={'/sound','/audio-calibration',adsp,adsp+'/glink-edge'}
    roots={'/sound',adsp+'/glink-edge/apr'}
    for p,n in d.items():
        if b'cirrus,cs35l36' in compat(n):
            chosen.update([p,p.rsplit('/',1)[0],p.rsplit('/',2)[0]])
    for p in d:
        if any(p==r or p.startswith(r+'/') for r in roots):chosen.add(p)
    work=sorted(chosen); result={}
    while work:
        p=work.pop()
        if p in result:continue
        tmp={}; n=d[p]
        ancestors=[]; cur=p
        while cur!='/':
            cur=cur.rsplit('/',1)[0] or '/'
            state=d[cur].get('status',b'okay\0')
            if state not in (b'okay\0',b'ok\0'): ancestors.append((cur,state.hex()))
        if ancestors:tmp['@disabled-ancestors']=ancestors
        for k,b in n.items():
            if k in ('phandle','linux,phandle'):continue
            keycell=ARRAY.get(k)
            is_handles=k in HANDLES or k.endswith('-supply') or (k.startswith('pinctrl-') and k[8:].isdigit())
            if k.endswith('-gpios') or k=='gpios':keycell='#gpio-cells'
            if not(keycell or is_handles):tmp[k]=b.hex(); continue
            nums=cells(b); i=0; res=[]
            while i<len(nums):
                idx=nums[i];i+=1
                if not idx:res.append(None);continue
                target=h[idx]; m=d[target];narg=u32(m[keycell]) if keycell else 0
                if i+narg>len(nums):raise ValueError("short %s %s" %(p,k))
                res.append((target,tuple(nums[i:i+narg])));i+=narg
                work.append(target)
            tmp[k]=res
        result[p]=tmp
    return result
def diff(a,b):
    for p in sorted(a.keys()|b.keys()):
        if p not in a or p not in b:
            yield p,"NODE",p in a,p in b
            continue
        for k in sorted(a[p].keys()|b[p].keys()):
            v=a[p].get(k);w=b[p].get(k)
            if v!=w:yield p,k,v,w
def read(p):return Path(p).read_bytes()
def baseline_contract(d):
    amps=[n for n in d.values() if b'cirrus,cs35l36' in compat(n)]
    if len(amps)!=2 or sorted(u32(n['reg']) for n in amps)!=[0x40,0x41]:return False
    for n in amps:
        if any(n.get(k)!=struct.pack('>I',v) for k,v in (('cirrus,boost-ctl-millivolt',10000),('cirrus,boost-peak-milliamp',3700),('cirrus,temp-warn-threshold',1))) or n.get('cirrus,safe-volume-clamp')!=b'' or n.get('cirrus,multi-amp-mode')!=b'': return False
    return True
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("reference");ap.add_argument("candidate");ap.add_argument("--f15-lower-bound",action="store_true",help="Permit documented F15 template as a partial check, not F25 completeness");o=ap.parse_args()
    ref=read(o.reference); sha=hashlib.sha256(ref).hexdigest()
    if sha!=F25 and not(o.f15_lower_bound and sha==F15):sys.exit("REFUSED: reference is not the pinned raw F25 DTB (F15 lower-bound mode is explicit)")
    a=tree(ref);b=tree(read(o.candidate))
    if not baseline_contract(a):sys.exit("REFUSED: baseline contract absent")
    la,lb=projection(a),projection(b)
    issues=list(diff(la,lb))
    if sha==F15:
        # Full ACK→F25 patch 01 explicitly adds reg-only ASM DAI slots 2/3.
        # Permit exactly these additions against the older lower-bound donor;
        # a genuine F25 donor uses strict equality, no additions suppressed.
        for i in (2,3):
            p=f"/soc@0/remoteproc@17300000/glink-edge/apr/service@7/dais/dai@{i:x}"
            allow=(p,"NODE",False,True)
            if p not in lb:
                issues.append((p,"MISSING F25-only q6asm DAI","reg-only "+str(i),None))
            if allow in issues and lb[p]=={"reg":f"{i:08x}"}:
                print("DECLARED F25 source addition vs F15: "+p)
                issues.remove(allow)
    print("reference=%s compared_nodes=%d candidate_nodes=%d" % ('F25' if sha==F25 else 'F15-LOWER-BOUND',len(la),len(lb)))
    for p,k,v,w in issues:print(p,k,v,"->",w)
    if issues or not baseline_contract(b):sys.exit(1)
    print("PASS: protected audio board contract and selected dependency graph; no runtime claim")
if __name__=='__main__':main()
