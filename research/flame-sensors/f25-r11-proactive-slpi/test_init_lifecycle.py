#!/usr/bin/env python3
"""Offline property-action model; actual Android init source copied no device.
Model FIFO property events and current other-property predicates, with init
selected commands serialized. It is not a replacement for live init audit.
"""
import collections
import sys
from pathlib import Path
P='vendor.flame.sensor.'
HAL='vendor.sensors-hal-2-0-multihal';WATCH='vendor.flame-ssc-watch'
LISTENER='vendor.sensors';DEAD='vendor.flame-ssc-recover'
S='init.svc.'

def get_actions(path):
    actions=[];cur=None
    for line in path.read_text().splitlines():
        if line.startswith('on property:'):
            cur=[{},[]]
            for term in line[3:].split(' && '):
                k,v=term.removeprefix('property:').split('=',1);cur[0][k]=v
            actions.append(cur)
        elif line and not line.startswith((' ','#','\t')):cur=None
        elif cur and line.strip() and not line.strip().startswith('#'):
            cur[1].append(line.strip().split())
    return actions

class Model:
    def __init__(self,actions,watch_startable=True):
        self.actions=actions;self.events=collections.deque();self.calls=collections.Counter()
        self.p={P+'first_hal_released':'1',P+'first_hal_started':'1',
                P+'recovery_phase':'idle',P+'recovery_attempted':'0',
                P+'recovery_listener_started':'0',P+'recovery_hal_started':'0',
                P+'watch_started':'0',P+'watch_running_observed':'0',
                P+'proactive_attempted':'0',P+'proactive_listener_started':'0',
                S+HAL:'running',S+LISTENER:'running',S+DEAD:'stopped',S+WATCH:'stopped',
                'sys.boot_completed':'0'}
        self.watch_startable=watch_startable
    def set(self,k,v):
        if self.p.get(k)==v:return
        self.p[k]=v;self.events.append((k,v))
    def run(self):
        iterations=0
        while self.events:
            iterations+=1;assert iterations<200,'init model loop'
            name,value=self.events.popleft()
            # AOSP property event pair compared as supplied, all other
            # triggers sampled at event selection. Selected init actions
            # then run sequentially; no atomic cross-process assumption.
            selected=[cmds for req,cmds in self.actions if name in req and req[name]==value
                      and all(self.p.get(k)==v for k,v in req.items() if k!=name)]
            for cmds in selected:
                for cmd in cmds:
                    if cmd[0]=='setprop':self.set(cmd[1],cmd[2]);continue
                    if cmd[0]=='enable' and cmd[1]==HAL:continue # initial already running
                    if cmd[0] in ('start','stop'):
                        svc=cmd[1];self.calls[(cmd[0],svc)]+=1
                        if cmd[0]=='start' and svc==WATCH and not self.watch_startable:continue
                        # Starting an already-running service is idempotent.
                        self.set(S+svc,'running' if cmd[0]=='start' else 'stopped')
                    else:raise AssertionError(cmd)
    def boot(self):self.set('sys.boot_completed','1');self.run()
    def death(self):self.set(S+HAL,'stopped');self.run()
    def proactive(self,stage):self.set(P+'proactive_phase',stage);self.run()

if __name__=='__main__':
    path=Path(sys.argv[1]);actions=get_actions(path)
    # Exactly one distinct watcher service and no new remoteproc/persist controls.
    text=path.read_text()
    assert text.count('service vendor.flame-ssc-watch ')==1
    watch_block=text.split('service vendor.flame-ssc-watch ',1)[1].split('\non property:',1)[0]
    assert 'capabilities\n' in watch_block and 'oneshot' in watch_block and 'disabled' in watch_block
    assert 'wakelock' not in watch_block and 'timeout_period' not in watch_block
    proactive_block=text.split('# R11 proactive',1)[1]
    assert 'start '+HAL not in proactive_block and 'stop '+HAL not in proactive_block
    commands='\n'.join(x.strip() for x in proactive_block.splitlines() if not x.strip().startswith('#'))
    assert not any(x.startswith(('write ','setprop ctl.')) for x in commands.splitlines())
    m=Model(actions);m.boot();assert m.p[S+WATCH]=='running' and m.calls[('start',WATCH)]==1 and m.calls[('start',DEAD)]==0
    m.proactive('watching');assert m.calls[('stop',LISTENER)]==m.calls[('start',LISTENER)]==0
    m.death();assert m.p[S+WATCH]=='stopped' and m.p[S+DEAD]=='running' and m.calls[('start',DEAD)]==1
    m=Model(actions,False);m.boot();assert m.p[S+WATCH]=='stopped' and m.p[P+'watch_running_observed']=='0';m.death();assert m.p[S+DEAD]=='running'
    m=Model(actions);m.boot();m.proactive('seen');assert m.p[P+'proactive_attempted']=='1';m.death();assert m.p[S+WATCH]=='running' and m.calls[('start',DEAD)]==0
    m.proactive('retire');assert m.p[S+LISTENER]=='stopped'
    m.proactive('attach');assert m.p[S+LISTENER]=='running' and m.p[P+'proactive_listener_started']=='1'
    # A late duplicate listener-state event cannot authorize another start.
    m.events.append((S+LISTENER,'stopped'));m.run();assert m.calls[('start',LISTENER)]==1
    m.proactive('listener_ready');assert m.calls[('start',HAL)]==0
    m.set(S+WATCH,'stopped');m.run();assert m.p[S+DEAD]=='running' and m.calls[('start',DEAD)]==1
    m.set(P+'recovery_phase','ready');m.set(S+DEAD,'stopped');m.run();assert m.calls[('start',HAL)]==1
    m=Model(actions);m.boot();m.proactive('seen');m.proactive('retire');m.proactive('attach');m.proactive('listener_ready')
    m.set(S+WATCH,'stopped');m.run();assert m.p[S+HAL]=='running' and m.calls[('start',HAL)]==0 and m.calls[('start',DEAD)]==0
    # Stale attach event when watcher already reaped cannot start listener.
    m=Model(actions);m.boot();m.proactive('seen');m.proactive('retire');m.set(S+WATCH,'stopped');m.events.append((P+'proactive_phase','attach'));m.run()
    assert m.calls[('start',LISTENER)]==0
    print('PASS init lifecycle model: healthy/never-launched watcher/idle-death/claimed-death/one attach/live-ready/stale event')
