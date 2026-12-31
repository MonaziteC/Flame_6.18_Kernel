#!/usr/bin/env python3
"""R6 candidate for the opt-in Flame listener only. Do not install stale helper executables."""
import argparse,hashlib,pathlib,re,shutil,subprocess,tempfile
P=pathlib.Path
here=P(__file__).resolve().parent
def one(s,a,b):
    if s.count(a)!=1:raise ValueError(a)
    return s.replace(a,b)
def cmd(args):subprocess.run(args,check=True)
def make_sources(repo,w):
    base=repo/'research/coral-port/oslo'
    r5=repo/'research/flame-audio/r23-f25/camera-ssc-r5/src'
    for name in ['flame_sensor_paths.h','flame_sscrpcd.c','test_sensor_paths.py']:
        shutil.copyfile(base/name,w/name)
    paths=(base/'flame_sensor_paths.c').read_text()
    # R5 binary's /mnt O_PATH edit is not in the older shared C source.
    paths=one(paths,'anchor=open(FLAME_RAM_ANCHOR,O_RDONLY','anchor=open(FLAME_RAM_ANCHOR,O_PATH')
    # Actual combined policy grants sysfs_soc dir search/getattr, not read/open.
    paths=one(paths,'int fd=open(r->root,O_RDONLY|O_DIRECTORY|O_CLOEXEC|\n                (strcmp(r->root,SOCROOT)?O_NOFOLLOW:0));','int fd=open(r->root,(strcmp(r->root,SOCROOT)?O_RDONLY:O_PATH)|O_NOFOLLOW|O_DIRECTORY|O_CLOEXEC);')
    # Coral firmware version-update fixture uses precisely this alias.
    # Canonicalize only the version sentinel; arbitrary parent traversal remains denied.
    paths=one(paths,'    if (!path || !*path) return reject(EINVAL);','    if (!path || !*path) return reject(EINVAL);\n'
      '    if (!strcmp(path,"/persist/sensors/registry/registry/../sns_reg_version")) path="/persist/sensors/registry/sns_reg_version";\n'
      '    if (!strcmp(path,"/mnt/vendor/persist/sensors/registry/registry/../sns_reg_version")) path="/mnt/vendor/persist/sensors/registry/sns_reg_version";')
    names=['fopen','freopen','opendir','stat','remove','mkdir','rmdir','rename']
    for n in names:
        paths,nmatch=re.subn(r'^((?:int |FILE \*|DIR \*))flame_'+n+r'\(',r'static \1r5_flame_'+n+'(',paths,flags=re.M)
        if nmatch!=1:raise ValueError(n)
    (w/'flame_sensor_paths.c').write_text(paths+(here/'trace.inc').read_text())
    hdr=(w/'flame_sensor_paths.h').read_text().replace('#include <dirent.h>','#include <dirent.h>\n#include <stdbool.h>')
    (w/'flame_sensor_paths.h').write_text(one(hdr,'#endif','__attribute__((visibility("hidden"))) void flame_dispatch_observe(uint32_t,int);\n__attribute__((visibility("hidden"))) bool flame_abs19_allowed(const char*,const char*,const char*,const char*);\n__attribute__((visibility("hidden"))) void flame_abs19_note(int);\nvoid flame_io_snapshot(uint32_t v[9]);\n#endif'))
    build=(base/'build_private_sdsp.py').read_text()
    first=build.index('        key=',build.index('        discovery='))
    end=build.index('        ioctl=',first)
    # Disable the OPTIONAL dynamic enumeration for this fixed single-endpoint client.
    # Preserve the known-working R5 legacy path (when discovery is denied).
    # No SDSP node, PD or public sensors are ever advertised by this change.
    build=build[:first]+'''        entry = "int fastrpc_discover_domains(void)\\n{"
        assert data.count(entry)==1 and data.rstrip().endswith("return AEE_SUCCESS;\\n}")
        discovery.write_text(data[:data.index(entry)]+entry+"\\n    /* Fixed native legacy SensorDSP; no dynamic-domain API or watcher. */\\n    return AEE_SUCCESS;\\n}\\n")
'''+build[end:]
    build=one(build,'if (result == 0) flame_reverse_note();','flame_dispatch_observe(sc, result);')
    marker='        std.write_text(data)'
    code=(here/'method19.inc').read_text()
    inject=("        cut=data.index('__QAIC_IMPL_EXPORT int __QAIC_IMPL(apps_std_fopen_with_env)(')\n"
            "        stop=data.index('__QAIC_IMPL_EXPORT int __QAIC_IMPL(apps_std_fopen_with_env_fd)(',cut)\n"
            "        part=data[cut:stop]\n"
            "        anchor='  if (strncmp(envvarname, ADSP_LIBRARY_PATH,'\n"
            "        assert part.count(anchor)==1\n"
            "        data=data[:cut]+part.replace(anchor,"+repr(code)+"+anchor)+data[stop:]\n")
    # Firmware ID31 needs actual directory metadata, not a regular-file FILE.
    stat_code=(here/'method31.inc').read_text()
    edits=[('  apps_std_FILE ps;', '  apps_std_FILE ps=0; bool absolute=false;'),
           ('  errno = 0;\n','  errno = 0;\n'+stat_code),
           ('  ist->dev = st.st_dev;', 'got_stat:;\n  ist->dev = st.st_dev;'),
           ('  if (nOpenErr == AEE_SUCCESS) {','  if (!absolute && nOpenErr == AEE_SUCCESS) {')]
    inject += (
        "        cut=data.index('__QAIC_HEADER(apps_std_stat)(')\n"
        "        stop=data.index('__QAIC_HEADER(apps_std_ftrunc)(',cut)\n"
        "        part=data[cut:stop]\n"
        "        edits="+repr(edits)+"\n"
        "        for old,new in edits:\n"
        "            assert part.count(old)==1, old\n"
        "            part=part.replace(old,new)\n"
        "        data=data[:cut]+part+data[stop:]\n")
    build=one(build,marker,inject+marker)
    (w/'build_private_sdsp.py').write_text(build)
    shutil.copyfile(r5/'start.S',w/'start.S')
    ls=(r5/'listener.c').read_text()
    ls=one(ls,'extern unsigned flame_reverse_count(void);','extern unsigned flame_reverse_count(void);\nextern void flame_io_snapshot(uint32_t v[9]);')
    ls=one(ls,'for(;;){\n  int r=poll(&p,1,seen?-1:(ticks++<40?250:2000));','''/* Snapshot from the main loop, never from the DSP callback. After a bounded
    startup window return to the original eventfd sleep on a proven reverse. */
 unsigned period=0,limit=600;char previous[92]={0};
 for(;;){
  int r=poll(&p,1,seen&&period>=limit?-1:250);
  if(r==0 && period<limit && (++period==1 || period%8==0)){
   uint32_t v[9];char buf[92];flame_io_snapshot(v);
   snprintf(buf,sizeof buf,"%x/%x/%x/%x/%x/%x/%x/%x/%x",v[0],v[1],v[2],v[3],v[4],v[5],v[6],v[7],v[8]);
   if(strcmp(previous,buf)){snprintf(previous,sizeof previous,"%s",buf);
    __system_property_set(BASE "rpc_io",buf);}
  }''')
    ls=one(ls,'bool seen=false;unsigned ticks=0;','bool seen=false;')
    # Bound idle unproved polling just as R5 (2s after first 10s). Sampling
    # intervals above use 250ms only until the observation window expires.
    ls=one(ls,'seen&&period>=limit?-1:250','period>=limit?(seen?-1:2000):250')
    (w/'listener.c').write_text(ls)
def main():
    a=argparse.ArgumentParser()
    for k in ['repo','upstream','ndk','out']:a.add_argument('--'+k,type=P,required=True)
    a=a.parse_args();repo,up,ndk,out=map(lambda p:p.resolve(),[a.repo,a.upstream,a.ndk,a.out])
    if out.exists():raise SystemExit('refusing existing out')
    out.mkdir(parents=True); src=out/'src';src.mkdir()
    make_sources(repo,src)
    cmd(['python3',src/'build_private_sdsp.py','--upstream',up,'--ndk',ndk,'--out',out/'obj'])
    tool=ndk/'toolchains/llvm/prebuilt/linux-x86_64/bin'
    cmd([tool/'llvm-strip','--strip-unneeded','-o',out/'libflame_chre_sdsp.so',out/'obj/libflame_chre_sdsp.so'])
    cc=tool/'aarch64-linux-android34-clang'
    cmd([cc,'-Oz','-fPIE','-pie','-nostdlib','-ffreestanding','-Wall','-Werror','-fstack-protector-strong','-mbranch-protection=standard',src/'start.S',src/'listener.c','-L',out,'-lflame_chre_sdsp','-llog','-lc','-Wl,-s,-z,now,-z,relro,-z,noexecstack,--build-id=sha1','-o',out/'flame_sscrpcd'])
    cmd(['python3',src/'test_sensor_paths.py'])
    for n in ['flame_sscrpcd','libflame_chre_sdsp.so']:print(n,(out/n).stat().st_size,hashlib.sha256((out/n).read_bytes()).hexdigest())
if __name__=='__main__':main()
