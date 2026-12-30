#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Compile genuine Android17 legacy CameraProvider transport from sparse AOSP sources.
No device, repository, vendor image, SELinux or system changes; source-only
script. Actual target link libraries are user-provided read-only inputs.
"""
import argparse
import concurrent.futures
import hashlib
import pathlib
import subprocess
import sys

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--platform-root',required=True,type=pathlib.Path,help='Sparse public Android17 source/generated layout from SPARSE-PLATFORM.md')
    ap.add_argument('--clang',required=True,type=pathlib.Path,help='Official r584948 host clang-22 executable')
    ap.add_argument('--ndk-toolchain',required=True,type=pathlib.Path,help='r28c linux-x86_64 LLVM toolchain directory')
    ap.add_argument('--vendor-libs',required=True,type=pathlib.Path,help='Read-only arm64 authorized vendor link-input directory')
    ap.add_argument('--system-log',required=True,type=pathlib.Path,help='Actual matching liblog.so or official reference (latter is compile-only evidence)')
    ap.add_argument('--system-sync',required=True,type=pathlib.Path,help='Matching/reference libsync.so')
    ap.add_argument('--exif-includes',required=True,type=pathlib.Path)
    ap.add_argument('--exif-lib',required=True,type=pathlib.Path)
    ap.add_argument('--out',required=True,type=pathlib.Path)
    ap.add_argument('--jobs',type=int,default=4)
    a=ap.parse_args()
    p=a.platform_root.resolve()
    clang=a.clang.resolve()
    ndk=a.ndk_toolchain.resolve()
    v=a.vendor_libs.resolve()
    out=a.out.resolve()
    if out.exists(): ap.error('choose a new output directory; never reuse stale build objects')
    if not 1<=a.jobs<=8: ap.error('jobs must be 1..8')
    if 'r584948' not in subprocess.check_output([clang,'--version'],text=True):
        ap.error('use exact official Android17 r584948 Clang')
    config=p/'src/platform-cxx/__config_site'
    if '#define _LIBCPP_ABI_NAMESPACE __1' not in config.read_text():
        ap.error('missing exact platform libc++ ABI configuration')
    out.mkdir()
    obj=out/'obj';obj.mkdir()
    logs=out/'logs';logs.mkdir()
    lib=out/'lib';lib.mkdir()
    ndkc=ndk/'bin/aarch64-linux-android35-clang'
    ndkcpp=ndk/'bin/aarch64-linux-android35-clang++'
    resource=subprocess.check_output([ndk/'bin/clang','-print-resource-dir'],text=True).strip()
    refs=[
        'generated','aidl_gen/common/inc','aidl_gen/graphics/inc',
        'src/libhidl/base/include','src/libhidl/transport/include','src/libhidlmemory',
        'src/libhwbinder','src/libutils','src/binder-utils','src/binder',
        'src/binder-ndk-cpp','src/binder-ndk-ndk','src/binder-ndk-platform',
        'src/libcutils','src/libbase','src/liblog','src/libhardware','src/libui',
        'src/libnativewindow','src/arect','src/libfmq','src/camera-metadata',
        'src/metadata-private','src/graphics-base','src/libgralloci','src/sync',
        'src/hardware-legacy','src/libfmq-base','src/math','src/media-plugin','src/media-plugin/media/openmax',
        'hw/camera/common/default/include','hw/camera/provider/2.4/default',
        *[f'hw/camera/device/{i}/default/include' for i in ('1.0','3.2','3.3','3.4','3.5')]
    ]
    # Some official HAL1 sources have no separate include dir; the source
    # path has own header. Every actual needed generated/source dir must exist.
    refs=[p/x for x in refs if (p/x).is_dir()]
    cross=[clang,'--target=aarch64-linux-android35',f'--sysroot={ndk}/sysroot',f'-resource-dir={resource}',
           '-nostdinc++','-isystem',p/'src/platform-cxx','-isystem',p/'src/clang-cxx',
           '-std=c++20','-O1','-fPIC','-fno-rtti','-fno-exceptions','-D__ANDROID_VNDK__',
           '-ffunction-sections','-fdata-sections','-I'+str(a.exif_includes.resolve())]
    includes=[
        p/'hw/camera/device/1.0/default',p/'hw/camera/device/3.2/default',
        p/'hw/camera/device/3.3/default',
        p/'hw/camera/device/3.4/default/include/device_v3_4_impl',
        p/'hw/camera/device/3.5/default/include/device_v3_5_impl',
    ]
    source_main=pathlib.Path(__file__).resolve().with_name('flame_camera_legacy_main.cpp')
    tasks=[]
    camera=p/'hw/camera'
    if 'Register only a successfully imported, owned buffer.' not in (camera/'device/3.2/default/CameraDeviceSession.cpp').read_text():
        ap.error('apply 0001-aosp-camera-legacy-import-fail-closed.patch to sparse hw first')
    versions={'1.0':['CameraDevice.cpp'],'3.2':['CameraDevice.cpp','CameraDeviceSession.cpp','convert.cpp'],
              '3.3':['CameraDevice.cpp','CameraDeviceSession.cpp','convert.cpp'],'3.4':['CameraDevice.cpp','CameraDeviceSession.cpp','convert.cpp'],
              '3.5':['CameraDevice.cpp','CameraDeviceSession.cpp']}
    for ver,files in versions.items():
        d=camera/f'device/{ver}/default'
        for f in files:
            tasks.append((f'device-{ver}',d/f,[d,d/'include',d/'include'/f'device_v{ver.replace(".","_")}_impl']))
    helper=camera/'common/default'
    for f in ['CameraModule.cpp','CameraMetadata.cpp','CameraParameters.cpp','VendorTagDescriptor.cpp','HandleImporter.cpp','Exif.cpp','SimpleThread.cpp']:
        tasks.append(('helper',helper/f,[helper/'include']))
    provider=camera/'provider/2.4/default'
    tasks+=[('provider',provider/'LegacyCameraProviderImpl_2_4.cpp',[provider]),('provider',source_main,[provider])]
    for ver in ('3.3','3.4','3.5'):
        d=p/f'generated/android/hardware/camera/device/{ver}'
        files=sorted(d.glob('*.cpp'))
        if len(files)!={'3.3':2,'3.4':3,'3.5':4}[ver]:
            ap.error(f'generated HIDL package incomplete: {ver}')
        for f in files: tasks.append((f'hidl-{ver}',f,[]))
    assert len(tasks)==30
    def run(name,cmd):
        ret=subprocess.run([str(x) for x in cmd],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        (logs/(name+'.log')).write_text(ret.stdout)
        if ret.returncode:
            print(name,'FAIL',ret.returncode,ret.stdout,flush=True)
            raise RuntimeError(f'{name} exit {ret.returncode}')
        print(name,'OK',flush=True)
    def compile_one(t):
        kind,src,specific=t
        n=kind+'-'+src.stem
        cmd=cross+['-I'+str(i) for i in specific+includes+refs]+['-c',src,'-o',obj/(n+'.o')]
        run(n,cmd)
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as pool:
        list(pool.map(compile_one,tasks))
    # Actual public camera metadata implementation; preserve Android security log
    # ABI, do not shim missing symbols.
    run('metadata-compile',[ndkc,'-fPIC','-O1','-I'+str(p/'src/camera-metadata'),'-I'+str(p/'src/metadata-private'),'-I'+str(p/'src/liblog'),'-I'+str(p/'src/libcutils'),
         '-c',p/'src/metadata-src/camera_metadata.c','-o',obj/'camera_metadata.o'])
    metadata=lib/'libflame_camera_metadata.so'
    run('metadata-link',[ndkc,'-shared','-Wl,--no-undefined','-Wl,-soname,libflame_camera_metadata.so',obj/'camera_metadata.o',a.system_log.resolve(),'-o',metadata])
    # Interface versions absent from the issued vendor are truly generated
    # source-built shared libraries. Match platform no-RTTI/no-exceptions ABI.
    hidl_common=[
        'libc++.so','libhidlbase.so','libutils.so','libcutils.so',
        'android.hardware.camera.common@1.0.so','android.hardware.camera.device@3.2.so',
        'android.hardware.graphics.common@1.0.so','android.hidl.memory@1.0.so'
    ]
    built=[]
    for ver in ('3.3','3.4','3.5'):
        target=lib/f'android.hardware.camera.device@{ver}.so'
        cmd=[ndkcpp,'-nostdlib++','-shared','-Wl,--no-undefined','-Wl,-soname,'+target.name]+sorted(obj.glob('hidl-'+ver+'-*.o'))+built+[v/x for x in hidl_common]+[a.system_log.resolve(),'-o',target]
        run('hidl-link-'+ver,cmd)
        built.append(target)
    # Use only real vendor/target input libraries. Dead helper sections,
    # including Exif if unreferenced, are removed by the standard linker.
    vnames=['android.hardware.camera.common@1.0.so','android.hardware.camera.device@1.0.so',
            'android.hardware.camera.device@3.2.so','android.hardware.camera.provider@2.4.so',
            'android.hardware.graphics.common@1.0.so','android.hardware.graphics.common@1.1.so',
            'android.hardware.graphics.common@1.2.so','android.hardware.graphics.mapper@2.0.so',
            'android.hardware.graphics.mapper@2.1.so','android.hardware.graphics.mapper@3.0.so',
            'android.hardware.graphics.mapper@4.0.so','android.hardware.graphics.allocator@2.0.so',
            'android.hidl.allocator@1.0.so','android.hidl.memory@1.0.so','android.hidl.memory.token@1.0.so',
            'libbase.so','libbinder.so','libc++.so','libcutils.so','libfmq.so',
            'libgralloctypes.so','libhardware.so','libhidlbase.so','libhidlmemory.so',
            'libhwbinder.so','libui.so','libutils.so']
    target=lib/'flame-camera-provider-2.4-service'
    objects=sorted(obj.glob('provider-*.o'))+sorted(obj.glob('device-*.o'))+sorted(obj.glob('helper-*.o'))
    run('provider-link',[ndkcpp,'-nostdlib++','-pie','-Wl,--no-undefined','-Wl,--gc-sections','-Wl,--as-needed']+objects+built+
        [metadata,a.system_log.resolve(),a.system_sync.resolve(),a.exif_lib.resolve()]+[v/x for x in vnames]+['-o',target])
    with (out/'SHA256SUMS').open('w') as f:
        for path in sorted(lib.iterdir()):
            f.write(f'{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n')
    print('30/30 C++ TUs + camera_metadata C compiled; provider + 3 HIDL libs + metadata linked; no device tests')
    print((out/'SHA256SUMS').read_text(),end='')
if __name__=='__main__':
    try: main()
    except (RuntimeError,OSError,subprocess.CalledProcessError) as e:
        sys.exit(str(e))
