"""Bounded, line-oriented Android log attribution for the private Flame R7 collector."""
import re, threading
from collections import OrderedDict, Counter

PKG='com.google.android.GoogleCamera'
PACKAGES=(PKG,'org.protonaosp.elmyra','com.google.oslo')
THREADTIME=re.compile(r'^(\d\d-\d\d\s+\d\d:\d\d:\d\d\.\d+)\s+(\d+)\s+(\d+)\s+([VDIWEFA])\s+([^:]+?)\s*:\s?(.*)$')
JAVA_PROCESS=re.compile(r'^Process:\s*([^,\s]+),\s*PID:\s*(\d+)\s*$')
NATIVE_PROCESS=re.compile(r'\bpid:\s*(\d+),.*?>>>\s*([^\s<]+)\s*<<<')
NATIVE_SIGNAL=re.compile(r'Fatal signal .*?\bpid\s+(\d+)\s+\(([^)]+)\)')
PROCESS_START=re.compile(r'\bam_proc_start\s*:\s*\[\d+,(\d+),\d+,([^,\]]+),')
def family(name):
    return PKG if name=='id.GoogleCamera' else next((p for p in PACKAGES if name==p or name.startswith(p+':')),None)
class LineReader:
    """Only keeps a bounded partial line. Never truncates an unrelated full stream first."""
    def __init__(self,consume,finish=lambda:None):
        self.consume=consume;self.finish=finish;self.tail=b'';self.total=0;self.long=0;self.skip=False;self.closed=False
    def put(self,b):
        self.total+=len(b)
        pieces=b.split(b'\n')
        for i,x in enumerate(pieces):
            end=i<len(pieces)-1
            if self.skip:
                if end:self.skip=False
                continue
            if len(self.tail)+len(x)>16384:
                self.tail=b'';self.long+=1;self.skip=not end
                continue
            self.tail+=x
            if end:
                self.consume(self.tail.rstrip(b'\r').decode('utf-8','replace'));self.tail=b''
    def close(self):
        if self.closed:return
        self.closed=True
        if self.tail and not self.skip:self.consume(self.tail.rstrip(b'\r').decode('utf-8','replace'))
        self.tail=b'';self.finish()

class CrashKeeper:
    """Live crash buffer and bounded snapshots have separate parsers and share package quotas."""
    def __init__(self):
        self.lock=threading.Lock();self.gcam=OrderedDict();self.groups={p:OrderedDict() for p in PACKAGES[1:]}
        self.seen=OrderedDict();self.count=Counter();self.evicted=Counter();self.emitted={};self.pids=set()
    def reader(self,source):return CrashReader(self,source)
    def add(self,b):
        p=b['package']
        if p not in PACKAGES or not b['pid'] or not b['marker']:return
        ident=(p,b['kind'],b['pid'],b['marker'])
        body='\n'.join(b['lines']);size=len(body.encode('utf-8'))
        item=dict(b,body=body,size=size,identity=ident)
        with self.lock:
            if p==PKG:self.pids.add(b['pid'])
            if ident not in self.seen:
                self.seen[ident]=1;self.count[p]+=1
                if len(self.seen)>4096:self.seen.popitem(last=False);self.evicted['identity_capacity']+=1
            if p==PKG:
                old=self.gcam.get(ident)
                if old is None or old['size']<size:self.gcam[ident]=item
                # Preserve the first four crashes and newest four independently of all other packages.
                while len(self.gcam)>8:
                    key=list(self.gcam)[4];del self.gcam[key];self.evicted[p]+=1
                return
            # Collapse PID churn by exception and initial frames, but preserve complete first and last.
            causes=[];frames=[]
            for line in b['lines']:
                m=THREADTIME.match(line)
                if not m:continue
                msg=m[6].strip()
                if msg.startswith('Caused by:') or re.match(r'(?:java|android|kotlin|com|org)\.[\w.$]+(?:Exception|Error)\b',msg):causes.append(msg)
                elif msg.startswith('at '):frames.append(msg)
            key='\n'.join(causes[:4]+frames[:3]) or b['kind']
            g=self.groups[p]
            if key not in g:
                if len(g)>=6:
                    g.popitem(last=False);self.evicted[p]+=1
                g[key]=[item,item]
            else:
                first,last=g[key]
                if first['identity']==ident and size>first['size']:first=item
                if last['identity']==ident:
                    if size>last['size']:last=item
                elif (item['marker'],item['pid'])>=(last['marker'],last['pid']):last=item
                g[key]=[first,last]
    def render(self,summary=False):
        with self.lock:
            items=list(self.gcam.values())
            for p,g in self.groups.items():
                for a,b in g.values():
                    items.append(a)
                    if b['identity']!=a['identity']:items.append(b)
            new=[]
            for item in sorted(items,key=lambda x:(x['marker'],x['pid'])):
                k=item['identity']
                if self.emitted.get(k,-1)>=item['size']:continue
                self.emitted[k]=item['size']
                new.append('=== %s %s pid=%s %s source=%s capture=%s ===\n%s%s'%(item['package'],item['kind'],item['pid'],item['marker'],item['source'],'boundary_seen' if item['boundary'] else 'partial_ended',item['body'],('\n[stack cap exceeded; retained prefix only]' if item['truncated'] else '')))
            if summary:
                new.append('crash unique packages='+', '.join('%s:%d'%(p,self.count[p]) for p in PACKAGES)+'; representative evictions='+str(dict(self.evicted))+'; GCam PID set='+','.join(sorted(self.pids)))
            return '\n'.join(new)
    def camera_pids(self):
        with self.lock:return set(self.pids)
class CrashReader(LineReader):
    def __init__(self,keeper,source):
        self.keeper=keeper;self.source=source;self.active=OrderedDict();self.parse_lock=threading.Lock()
        super().__init__(self.locked_line,self.locked_flush)
    def locked_line(self,line):
        with self.parse_lock:self.line(line)
    def locked_flush(self):
        with self.parse_lock:self.flush()
    def checkpoint(self):
        # Non-destructive snapshots while the stream is live. A later longer block supersedes this one.
        with self.parse_lock:
            for block in self.active.values():
                if block['marker'] and block['package']==PKG:
                    self.keeper.add(dict(block,lines=list(block['lines']),boundary=False))
    def begin(self,key,kind,line,m):
        self.complete(key,True)
        if len(self.active)>=48:
            self.complete(next(iter(self.active)),False)
        self.active[key]={'kind':kind,'package':None,'pid':key,'marker':None,'lines':[line],'bytes':len(line.encode('utf-8'))+1,'truncated':False,'source':self.source,'boundary':False,'start':m[1]}
    def append(self,b,line):
        limit=65536 if b['package'] in (PKG,None) else 32768
        n=len(line.encode('utf-8'))+1
        if b['bytes']+n<=limit:b['lines'].append(line);b['bytes']+=n
        else:b['truncated']=True
    def complete(self,key,boundary):
        b=self.active.pop(key,None)
        if b:
            b['boundary']=boundary
            self.keeper.add(b)
    def flush(self):
        for key in list(self.active):self.complete(key,False)
    def line(self,line):
        m=THREADTIME.match(line)
        if not m:return
        pid,tag,msg=m[2],m[5].strip(),m[6]
        if tag=='AndroidRuntime':
            if msg.startswith('FATAL EXCEPTION'):
                self.begin(pid,'java',line,m);return
            p=JAVA_PROCESS.search(msg)
            if p:
                if pid not in self.active:self.begin(pid,'java',line,m)
                b=self.active[pid]
                if b['lines'][-1]!=line:self.append(b,line)
                b['package']=family(p[1]);b['pid']=p[2];b['marker']=m[1]
                if not b['package']:self.active.pop(pid,None)
                return
            if pid in self.active:self.append(self.active[pid],line)
            return
        if tag=='DEBUG':
            if msg.startswith('*** ***'):
                self.begin(pid,'native',line,m);return
            p=NATIVE_PROCESS.search(msg)
            if p:
                if pid not in self.active:self.begin(pid,'native',line,m)
                b=self.active[pid]
                if b['lines'][-1]!=line:self.append(b,line)
                b['package']=family(p[2]);b['pid']=p[1];b['marker']=m[1]
                if not b['package']:self.active.pop(pid,None)
                return
            if pid in self.active:self.append(self.active[pid],line)
            return
        if tag=='libc':
            p=NATIVE_SIGNAL.search(msg)
            if p and family(p[2]):
                self.keeper.add({'kind':'signal','package':family(p[2]),'pid':p[1],'marker':m[1],'lines':[line],'truncated':False,'source':self.source,'boundary':True})

class LineBucket:
    """Bounded first and last complete lines, with explicit loss counts."""
    def __init__(self,cap):
        self.cap=cap;self.first=[];self.last=[];self.a=0;self.b=0;self.omitted=0
    def put(self,line):
        n=len(line.encode('utf-8'))+1
        if n>self.cap//2:self.omitted+=1;return
        if self.a+n<=self.cap//2 and not self.last:
            self.first.append(line);self.a+=n;return
        self.last.append(line);self.b+=n
        while self.b>self.cap-self.a:
            x=self.last.pop(0);self.b-=len(x.encode('utf-8'))+1;self.omitted+=1
    def lines(self):
        return self.first+(['[... %d qualifying lines omitted ...]'%self.omitted] if self.omitted else [])+self.last

class ScopedTrace:
    """Route first by tag/PID, then cap. No crash buffer here."""
    service_tags={'CameraService','Camera3-Device','CameraDeviceClient','CameraProviderManager','FlamePostProcessor','libcamera','Camera3-OutputStream','Camera3-Stream','CameraHal','CameraProvider'}
    app_tags={'HWUI','libEGL','MESA','Mesa','EGL','GraphicsEnvironment','linker','CameraManagerGlobal','CameraManager','CameraDevice','FlameDRM'}
    def __init__(self):
        self.lock=threading.Lock();self.known=set();self.pids=OrderedDict();self.service=LineBucket(110000);self.drm=OrderedDict();self.events=LineBucket(30000);self.other=Counter()
    def note(self,pids):
        with self.lock:self.known.update(str(p) for p in pids if str(p).isdigit())
    def reader(self,kind):return LineReader(lambda s:self.line(kind,s))
    def put_pid(self,group,pid,line,cap,count):
        if pid not in group:
            if len(group)>=count:
                drop=next((k for k in group if k not in self.known),None)
                if drop is None:self.other['all_pid_buckets_reserved']+=1;return
                del group[drop];self.other['unattributed_pid_evicted']+=1
            group[pid]=LineBucket(cap)
        group.move_to_end(pid);group[pid].put(line)
    def line(self,kind,line):
        m=THREADTIME.match(line)
        if not m:return
        pid,level,tag,msg=m[2],m[4],m[5].strip(),m[6]
        with self.lock:
            if kind=='drm':
                if 'FlameDRM class index' in msg:self.put_pid(self.drm,pid,line,12000,128)
                return
            if kind=='events':
                if any(p in msg for p in PACKAGES):
                    self.events.put(line)
                    p=PROCESS_START.search(line)
                    if p and family(p[2])==PKG:self.known.add(p[1])
                return
            if tag in self.service_tags:self.service.put(line);return
            if tag in self.app_tags or PKG in msg:
                self.put_pid(self.pids,pid,line,40000,128)
    def render(self,extra_pids):
        with self.lock:
            self.known.update(extra_pids)
            keep=self.service.lines()+self.events.lines()
            for pid in sorted(self.known):
                for bucket in (self.pids.get(pid),self.drm.get(pid)):
                    if bucket:keep.extend(bucket.lines())
            # Exact line dedup only; repeated different timestamps remain real observations.
            keep=list(dict.fromkeys(keep))
            abort={m[2] for l in keep if (m:=THREADTIME.match(l)) and m[2] in self.known and m[4]=='F' and m[5].strip()=='HWUI' and 'EGL_NOT_INITIALIZED' in m[6]}
            return 'gcam_pids='+','.join(sorted(self.known))+' confirmed_app_pid_hwui_egl_fatal='+(','.join(sorted(abort)) or 'not_seen')+' unattributed_bucket_activity='+str(dict(self.other))+'\n'+'\n'.join(keep)

