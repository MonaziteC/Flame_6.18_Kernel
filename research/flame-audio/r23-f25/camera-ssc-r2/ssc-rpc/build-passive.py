"""Stage F25 passive SSC plus first-MultiHAL release, offline; no device or image writes."""
import argparse, difflib, gzip, hashlib, pathlib, re, shutil, subprocess, os
P=pathlib.Path
p=argparse.ArgumentParser();p.add_argument('--build',type=P,required=True);p.add_argument('--ndk',type=P,required=True);p.add_argument('--upstream',type=P,required=True);p.add_argument('--out',type=P,required=True)
a=p.parse_args(); d=a.out;d.mkdir(exist_ok=True,parents=True)
r=a.build/'repo/research/coral-port';v=a.build/'vendor-work/candidate-tree';f=a.build/'vendor-work/f15-tree'; h=r/'ssc-canonical-r2'
assert '28.2.13676358' in (a.ndk/'source.properties').read_text()
stubpin='84e3eff90ab902b39ec07eb1b4a87d796b507fcc';assert subprocess.check_output(['git','-C',a.upstream,'rev-parse','HEAD'],text=True).strip()==stubpin
assert not subprocess.check_output(['git','-C',a.upstream,'status','--porcelain','--','inc','src'])
def read(p):return p.read_text()
def rep(s,old,new):
 assert s.count(old)==1,(s.count(old),old);return s.replace(old,new)
patch=[]
def stage(src,target,s):
 orig=read(src)
 patch.extend(difflib.unified_diff(orig.splitlines(True),s.splitlines(True),'a/'+target,'b/'+target))
 (d/src.name).write_text(s)
def phase(s):
 return rep(s,'if(!identity(x->sysfs))return errno==ENOENT?0:-1;', '''/* The F15 post-fs-data sequence alone starts SLPI. Inspect the
     * canonical physical name and state; never require the separate
     * manual-start worker or its property, and never write sysfs. */
    if(sys_leaf(x->sysfs,SLPI_NAME,status,sizeof status,NULL))return errno==ENOENT?0:-1;
    if(strcmp(status,"slpi")){errno=EPROTO;return -1;}''')
g=read(h/'flame_ssc_gate.c');g=phase(g);g=rep(g,'return prop_is(BOOT_OK_PROP,"1")?native_sdsp():0;', 'return native_sdsp();')
g=rep(g,'if(!pre_boot_seed()||!prop_is(BOOT_OK_PROP,"1")||!prop_is(SSC_READY_PROP,"1"))','if(!pre_boot_seed()||state(&c)!=1||!prop_is(SSC_READY_PROP,"1"))')
g=rep(g,'    bool waiter=argc==2&&!strcmp(argv[1],"--wait");','''    /* A separate process in the existing gate domain holds no FD and
     * never touches firmware, DSP, SELinux or even Android properties. */
    if(argc==2&&!strcmp(argv[1],"--deadline")){
        if(getuid()!=1000||geteuid()!=1000||getgid()!=1000||getegid()!=1000)return 1;
        return pause_ms(NULL,50000)!=0;
    }
    bool waiter=argc==2&&!strcmp(argv[1],"--wait");''')
stage(h/'flame_ssc_gate.c','research/coral-port/ssc-canonical-r2/flame_ssc_gate.c',g)
# Host-test fixtures keep the transport name/type checks fail-closed.
l=read(r/'oslo/flame_sscrpcd.c');l=rep(l,'value("vendor.flame.sensor.registry_ready","1")&&value("vendor.flame.sensor.slpi_boot_ok","1")&&','value("vendor.flame.sensor.registry_ready","1")&& /* verified F15 SLPI + real QRTR advert via gate below */')
stage(r/'oslo/flame_sscrpcd.c','research/coral-port/oslo/flame_sscrpcd.c',l)
src=f/'etc/init/init.flame618.rc';rc=read(src);writes=re.findall(r'^    write /sys/class/remoteproc/remoteproc([0-3])/state start$',rc,re.M)
assert writes==['2','1','0','3'] 
rc=rc+'''

# Break out into separate asynchronous one-shot vendor services only after
# F15 has issued all four original writes. No exec_start here: audio and the
# remainder of the Android boot never wait on the SSC deadline.
on post-fs-data
    setprop vendor.flame.sensor.first_hal_released 0
    start vendor.flame-ssc-deadline
    start vendor.flame-ssc-gate
'''
stage(src,'vendor/etc/init/init.flame618.rc',rc)
src=v/'etc/init/vendor.sensors.sscrpcd.rc';source=read(src)
def stanza(name):
 m=re.search('^service '+re.escape(name)+r' [^\n]+\n(?:    [^\n]+\n)+',source,re.M);assert m;return m[0]
sr='''# F25 passive SDSP. No manual SLPI writer, HAL restart or global wait.
'''+stanza('vendor.sensors')+'\n'+stanza('vendor.flame-ssc-gate')+'\n'+stanza('vendor.flame-ssc-wait')+'''
service vendor.flame-ssc-deadline /vendor/bin/flame_ssc_gate --deadline
    class early_hal
    user system
    group system
    disabled
    oneshot
    timeout_period 52

# Only the real NS advertisement and verified F15 physical running SLPI arm
# the static listener. Default path never creates or attaches other PDs.
on property:vendor.flame.sensor.ssc_ready=1 && property:vendor.flame.sensor.first_hal_released=0
    start vendor.sensors

# Failure with no real advertisement exits the waiter immediately. Without
# ack + both genuine SUIDs the waiter's selectable stop stays vendor.sensors.
on property:init.svc.vendor.flame-ssc-gate=stopped && property:vendor.flame.sensor.first_hal_released=0
    start vendor.flame-ssc-wait

on property:init.svc.vendor.flame-ssc-wait=stopped && property:vendor.flame.sensor.first_hal_released=0
    stop ${vendor.flame.sensor.finish_stop_service:-vendor.sensors}
    setprop vendor.flame.sensor.first_hal_released 1

# Independently bounded fail-open for stock HAL availability; no fabricated
# sensor-ready or register ACK. May shorten an incomplete candidate at desktop.
on property:init.svc.vendor.flame-ssc-deadline=stopped && property:vendor.flame.sensor.first_hal_released=0
    stop ${vendor.flame.sensor.finish_stop_service:-vendor.sensors}
    setprop vendor.flame.sensor.first_hal_released 1

on property:sys.boot_completed=1 && property:vendor.flame.sensor.first_hal_released=0
    stop ${vendor.flame.sensor.finish_stop_service:-vendor.sensors}
    setprop vendor.flame.sensor.first_hal_released 1

# enable does NOT force an early start or restart a running service: if its
# class_start already requested it while disabled, it starts once now;
# otherwise the original class hal will start it normally.
on property:vendor.flame.sensor.first_hal_released=1
    enable vendor.sensors-hal-2-0-multihal
'''
stage(src,'vendor/etc/init/vendor.sensors.sscrpcd.rc',sr)
src=v/'etc/init/android.hardware.sensors@2.0-service-multihal.rc'
hr=rep(read(src),'    class hal\n','    class hal\n    disabled\n')
stage(src,'vendor/etc/init/'+src.name,hr)
(d/'02-ssc-passive.patch').write_text(''.join(patch))
tool=a.ndk/'toolchains/llvm/prebuilt/linux-x86_64/bin'
cc=tool/'aarch64-linux-android35-clang'; c34=tool/'aarch64-linux-android34-clang'
subprocess.run([cc,'-std=c11','-Wall','-Wextra','-Werror','-O2','-I',h,'-fPIE','-pie','-Wl,-z,relro,-z,now',d/'flame_ssc_gate.c','-llog','-o',d/'flame_ssc_gate'],check=True)
# Match historical listener and the pinned iface stub against exact, unaltered native provider.
assert hashlib.sha256((v/'lib64/libflame_chre_sdsp.so').read_bytes()).hexdigest()=='e7b2227ce2f7d1c500f082ac644cad2741fd2bbab6dc82ece38984799f1ad4da'
subprocess.run([c34,'-O2','-fPIC','-fno-short-enums','-fstack-protector-strong','-D_FORTIFY_SOURCE=2','-DARM_ARCH_7A','-DLE_ENABLE','-DENABLE_UPSTREAM_DRIVER_INTERFACE','-DUSE_SYSLOG','-DDEFAULT_DOMAIN_ID=2','-fPIE','-pie','-I',a.upstream/'inc','-I',a.upstream/'src','-I',r/'oslo',d/'flame_sscrpcd.c',a.upstream/'src/adsp_default_listener_stub.c','-Wl,--no-undefined,-z,relro,-z,now,-z,noexecstack,--build-id=sha1','-L',v/'lib64','-lflame_chre_sdsp','-llog','-o',d/'flame_sscrpcd'],check=True)
for n in ('flame_ssc_gate','flame_sscrpcd'):
 b=(d/n).read_bytes();print(n,len(b),hashlib.sha256(b).hexdigest())
