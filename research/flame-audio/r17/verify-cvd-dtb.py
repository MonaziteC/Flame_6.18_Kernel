#!/usr/bin/env python3
"""Verify only the exact normal MVM service node was added to the R16 FDT."""
import hashlib, struct, sys
from pathlib import Path

def read(path):
    b=Path(path).read_bytes()
    magic,total,so,stro,rsv,ver,last,boot,szstr,szstruct=struct.unpack_from('>10I',b)
    assert magic==0xd00dfeed and total==len(b)
    assert so+szstruct<=total and stro+szstr<=total
    strs=b[stro:stro+szstr]; nodes={}; stack=[]; pos=so
    # Include reservation table, header semantic properties and node/property maps.
    reserves=[]; off=rsv
    while True:
        addr,size=struct.unpack_from('>2Q',b,off); off+=16
        if addr==size==0: break
        reserves.append((addr,size))
    align=lambda n:(n+3)&~3
    while pos<so+szstruct:
        tok=struct.unpack_from('>I',b,pos)[0];pos+=4
        if tok==1:
            z=b.index(0,pos);name=b[pos:z].decode();pos=align(z+1)
            if not stack: key='/'; assert name==''
            else: key=stack[-1].rstrip('/')+'/'+name
            assert key not in nodes
            nodes[key]={};stack.append(key)
        elif tok==2: stack.pop()
        elif tok==3:
            n,idx=struct.unpack_from('>2I',b,pos);pos+=8
            prop=strs[idx:strs.index(0,idx)].decode()
            assert prop not in nodes[stack[-1]]
            nodes[stack[-1]][prop]=b[pos:pos+n];pos=align(pos+n)
        elif tok==4: pass
        elif tok==9: assert not stack; break
        else: raise ValueError(tok)
    return (ver,last,boot,reserves),nodes
def main():
    a,n=read(sys.argv[1]);b,m=read(sys.argv[2])
    assert a==b
    assert set(n)<=set(m)
    diff=set(m)-set(n)
    assert len(diff)==1,diff
    child=next(iter(diff));router=child.rsplit('/',1)[0]
    assert child.endswith('/glink-edge/apr/service@9'),child
    assert n[router]['compatible']==b'qcom,apr-v2\0'
    assert n[router]['qcom,domain']==struct.pack('>I',4)
    assert n[router]['qcom,glink-channels']==b'apr_audio_svc\0'
    for k in n:
        assert n[k]==m[k],k
    assert m[child]=={
        'reg':struct.pack('>I',9),
        'compatible':b'qcom,q6mvm-version\0',
        'qcom,protection-domain':b'avs/audio\0msm/adsp/audio_pd\0'}
    assert m[child]['qcom,protection-domain']==n[router+'/service@4']['qcom,protection-domain']
    for k in n:
        if k.startswith(router+'/') and k.rsplit('/',1)[0]==router:
            assert n[k].get('reg')!=struct.pack('>I',9)
    print(f'PASS {len(n)} original nodes and all properties byte-identical, reserves unchanged; one exact new MVM node: {child}')
if __name__=='__main__': main()
