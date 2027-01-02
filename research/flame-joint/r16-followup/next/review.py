"""R16 offline native -> private qualification review. Never authorizes a device."""
import argparse, hashlib, json, re, uuid
from pathlib import Path

PIN='38485893acbed6a676ff251c7d353b2560533fc013c404b43ab35d4e9fba8e23'
VERIFY='f2330b2d84ea942fdc08a910e92b85b2e5319168bde6a2cda9cd0eda4aa2667e'
NOTES='0e1480586e0aa33ab4d4fec463172415d7435db7dc71b24378adf62f1ef9f645'
END='qcom-venus aa00000.video-codec: SM8150 encoder release outcome=END status=0'
def require(ok,msg):
    if not ok: raise ValueError(msg)
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def unique(items):
    out={}
    for k,v in items:
        require(k not in out,'duplicate '+k)
        out[k]=v
    return out
def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'),object_pairs_hook=unique)
def plan(raw,admitted):
    require(type(raw)==type(admitted)==int and 0<=raw<=0xffffffff and
            admitted==raw&0x2002 and admitted,'invalid firmware mask')
    return [(c,s) for bit,c in [(2,'avc'),(8192,'hevc')] if bit&admitted
            for s in ('640x480','1280x720')]
def window(folder,anchor):
    times=[]
    for line in (folder/'kernel.window').read_text().splitlines():
        m=re.fullmatch(r'\s*(?:<\d+>)?\[\s*(\d+\.\d+)\]\s+(.*)',line)
        require(m and float(m[1])>anchor,'stale kernel row')
        msg=m[2]
        if msg==END: times.append(float(m[1]))
        else: require(not re.search(r'SM8150 (?:encoder release|decoder release|HFI session wait failed|actual PAS stop|retaining .*MMAP)|(?:smmu|iommu).*fault|watchdog timeout|HFI_ERR_SYS_FATAL',msg,re.I),'competing release or fault')
    require(len(times)==1,'nonunique END')
    return times[0]
def check_payload(folder,codec):
    raw=(folder/'out.es').read_bytes()
    log=(folder/'native.stdout').read_text().splitlines()
    off=frames=0
    for line in log:
        if not line.startswith(('HEADER ','FRAME ')): continue
        m=re.fullmatch(r'(HEADER|FRAME index=\d+ pts_us=\d+) bytes=([1-9]\d*) flags=([0-9a-f]+)',line)
        require(m and not int(m[3],16)&64,'invalid chunk')
        length=int(m[2]); block=raw[off:off+length];off+=length
        require(len(block)==length,'truncated chunk')
        units=re.split(b'\x00\x00(?:\x00)?\x01',block)
        require(len(units)>1 and not units[0].strip(b'\0'),'not Annex B')
        types=[]
        for u in units[1:]:
            require(len(u)>=(2 if codec=='hevc' else 1) and not u[0]&128,'invalid NAL')
            types.append(u[0]&31 if codec=='avc' else (u[0]>>1)&63)
        frame=any(1<=t<=5 if codec=='avc' else t<=31 for t in types)
        require(frame==line.startswith('FRAME '),'payload kind mismatch')
        frames+=int(frame)
    require(off==len(raw) and frames==24,'payload accounting')
def review(kit,run):
    lock=kit/'candidate-lock.json'
    require(digest(lock)==PIN,'wrong R16 kit')
    pins=read(lock)
    for name,sha in pins['files'].items():
        require(digest(kit/name)==sha,'kit mismatch '+name)
    verifier=kit/'Venus/verify_bitstream.py'
    require(digest(verifier)==VERIFY,'wrong verifier')
    # Execute only the reviewed bytes, without importing a neighbouring .pyc.
    ns={'__name__':'verified_r16'}
    code=verifier.read_bytes()
    require(hashlib.sha256(code).hexdigest()==VERIFY,"verifier changed")
    exec(compile(code,str(verifier),"exec"),ns)
    s=read(run/'summary.json')
    require(s['status']=='COMPLETED_SELECTED_STAGES' and s['stage']=='done' and
            s['candidate_lock_sha256']==PIN and s['kernel_release']==pins['kernel_release'] and
            s['initial_stability']=='PASS_420S_ACTUAL_AWAKE_WINDOW' and
            s['sensor_stability']=='PASS_AWAKE_OBSERVED_WINDOW_AND_SELECTED_STAGES' and
            s['native_decoder']=='PASS_NATIVE_R16_AVC_24' and s['native_end_count']==1 and
            s['native_encoder']=='NATIVE_AU_AND_END_COLLECTED_INDEPENDENT_BITSTREAM_VERIFICATION_PENDING','incomplete R16 run')
    boot=s['boot_id']
    require(str(uuid.UUID(boot))==boot and s['native_decoder_result']['boot']==boot,'epoch mismatch')
    e=s['native_encoder_result']
    require(e['status']=='COLLECTED_NATIVE_EVIDENCE_NOT_PUBLIC_C2' and e['marker']=='/data/local/tmp/flame-r16-encoder-'+boot,'encoder epoch')
    batch=run/'native-encoder'
    rows=read(batch/'native-receipts.json')
    todo=plan(e['actual_fw_mask'],e['admitted'])
    require(rows==e['results'] and len(rows)==len(todo),'batch mismatch')
    require({d.name for d in batch.iterdir() if d.is_dir()}=={c+'-'+z for c,z in todo},'extra/incomplete tuple')
    last=s['native_decoder_result']['anchor']
    reports=[]
    for (c,z),r in zip(todo,rows):
        d=batch/(c+'-'+z)
        require((d/'attempt.once').is_file() and r['codec']==c and r['size']==z and
                r['native_frames']==24 and r['cleanup_end_count']==1 and
                r['status']=='NATIVE_ROWS_PASS_INDEPENDENT_BITSTREAM_PENDING' and
                r['bitstream_sha256']==digest(d/'out.es') and r['anchor']>last,'bad tuple')
        last=window(d,r['anchor'])
        check_payload(d,c)
        w,h=map(int,z.split('x'))
        check=ns['validate'](c,w,h,d/'out.es',d/'native.stdout',d/'kernel.window')
        reports.append(dict(name='c2.flame.venus.'+c+'.encoder.'+z,bitrate=2000000 if w==640 else 4000000,
                            fps=30,validation=check))
    return dict(status='REVIEW_REQUIRED_NO_REGISTRATION',summary_sha256=digest(run/'summary.json'),
                kernel=pins['kernel_release'],notes_expected=NOTES,candidate=PIN,
                modules={k:v for k,v in pins['files'].items() if k.endswith('.ko')},tuples=reports)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('kit',type=Path);p.add_argument('extracted_run',type=Path)
    a=p.parse_args()
    print(json.dumps(review(a.kit,a.extracted_run),indent=2))
