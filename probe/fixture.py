"""Small GPT super image with split extents, a corrupt B primary and valid backup."""
import hashlib, struct, subprocess, pathlib
P=pathlib.Path
pack=lambda fmt,*a:struct.pack('<'+fmt,*a)
sha=lambda data:hashlib.sha256(data).digest()
def seal(buf,at):
    return buf[:at]+sha(buf)+buf[at+32:]
def mkmeta(suffix):
    parts,exts=b'',b''
    for i,name in enumerate(('system','system_ext','vendor','product')):
        parts+=pack('36sIIII',(name+suffix).encode(),1,2*i,2,0)
        base=2048+i*36864
        for offset in (0,18432):
            exts+=pack('QIQI',16384,0,base+offset,0)
    groups=pack('36sIQ',b'default',0,0)
    block=pack('QIIQ36sI',2048,1048576,0,80*1024*1024,b'super',0)
    tables=parts+exts+groups+block
    h=pack('IHHI32sI32s',0x414c5030,10,2,256,b'',len(tables),sha(tables))
    off=0
    for t,w in [(parts,52),(exts,24),(groups,48),(block,64)]:
        h+=pack('III',off,len(t)//w,w)
        off+=len(t)
    return seal(h.ljust(256,b'\0'),12)+tables
with open('scratch.raw','wb') as disk:disk.truncate(96<<20)
subprocess.run(['sfdisk','scratch.raw'],input='label: gpt\nstart=2048,size=163840,name="super"\n',text=True,check=True)
geo=seal(pack('II32sIII',0x616c4467,52,b'',65536,2,4096),8)
with open('scratch.raw','r+b') as disk:
    def put(off,data):
        disk.seek((1<<20)+off)
        disk.write(data)
    for off in (4096,8192):put(off,geo)
    for i,s in enumerate(('_a','_b','_a','_b')):
        d=mkmeta(s)
        if i==1:d=d[:-1]+bytes([d[-1]^1])
        put(12288+i*65536,d)
    P('fixture/system/bin').mkdir(parents=True,exist_ok=True)
    subprocess.run(['aarch64-linux-gnu-gcc','-Wl,--dynamic-linker=/system/bin/ld-linux-aarch64.so.1','-Os','-s','probe/fixture-tool.c','-o','fixture/system/bin/init'],check=True)
    for d in "system_ext vendor product dev proc sys data metadata mnt apex linkerconfig debug_ramdisk second_stage_resources".split():
        P("fixture",d).mkdir()
    P("fixture/init").symlink_to("/system/bin/init")
    import shutil
    P('fixture/system/lib64').mkdir()
    shutil.copy('/usr/aarch64-linux-gnu/lib/ld-linux-aarch64.so.1','fixture/system/bin/')
    shutil.copy('/usr/aarch64-linux-gnu/lib/libc.so.6','fixture/system/lib64/')
    P('fixture/system/etc/init/hw').mkdir(parents=True)
    P('fixture/system/etc/init/hw/init.rc').write_text('# QEMU fixture')
    P('fixture/etc').mkdir()
    P('fixture/etc/init/hw').mkdir(parents=True)
    P('fixture/etc/init/hw/init.sm8150.rc').write_text("    start vendor.citadeld\n    wait_for_prop vendor.sys.listeners.registered true\n    write /dev/ipa 1\n    wait_for_prop vendor.display.native_display_primaries_ready 1\n    setprop ro.surface_flinger.display_primary_red ${vendor.display.primary_red}\n    setprop ro.surface_flinger.display_primary_green ${vendor.display.primary_green}\n    setprop ro.surface_flinger.display_primary_blue ${vendor.display.primary_blue}\n    setprop ro.surface_flinger.display_primary_white ${vendor.display.primary_white}\n    exec_start wait_for_strongbox\nservice vendor.qseecomd /vendor/bin/qseecomd\n")
    P('fixture/etc/fstab.sm8150').write_text(''.join(f'{part} /{part} ext4 ro first_stage_mount\n' for part in ('system','system_ext','product','vendor'))+'/dev/block/bootdevice/by-name/modem    /vendor/firmware_mnt    vfat    ro,shortname=lower,uid=0,gid=1000,dmask=227,fmask=337,context=u:object_r:firmware_file:s0    wait,slotselect\n/dev/block/bootdevice/by-name/modem /vendor/firmware_mnt vfat rw,shortname=lower,uid=0,gid=1000,dmask=227,fmask=337,context=u:object_r:firmware_file:s0 wait,slotselect\n/dev/block/bootdevice/by-name/modem /vendor/firmware_mnt vfat ro,shortname=lower,uid=0,gid=1000,dmask=227,fmask=337,context=u:object_r:firmware_file:s0 wait,slotselect extra\n/dev/block/bootdevice/by-name/misc    /misc    emmc    defaults    defaults\n/dev/block/bootdevice/by-name/misc /misc ext4 rw defaults\n/dev/block/by-name/metadata /metadata ext4 noatime,nosuid,nodev,discard,data=journal,commit=1 wait,formattable,first_stage_mount,check\n/dev/block/bootdevice/by-name/userdata /data f2fs noatime,nosuid,nodev,discard,reserve_root=32768,resgid=1065,fsync_mode=nobarrier latemount,wait,check,quota,formattable,fileencryption=ice,reservedsize=128M,sysfs_path=/dev/sys/block/bootdevice,keydirectory=/metadata/vold/metadata_encryption,checkpoint=fs\n/dev/block/zram0 none swap defaults zramsize=2147483648,max_comp_streams=8,zram_backingdev_size=512M\n/dev/block/userdata /data f2fs rw formattable\n')
    P('fixture/etc/fstab.persist').write_text('# fixture')
    P('fixture/firmware').mkdir()
    for filename in ('a630_sqe.fw','a640_gmu.bin','a640_zap.mdt','a640_zap.b00','a640_zap.b01','a640_zap.b02'):
        P('fixture/firmware',filename).write_bytes(b'QEMU staging fixture')
    P('fixture/etc/vintf').mkdir(parents=True,exist_ok=True)
    P('fixture/etc/vintf/manifest.xml').write_text('<manifest/>')
    subprocess.run(['mkfs.ext4','-q','-F','-d','fixture','fixture.img','16M'],check=True)
    data=P('fixture.img').read_bytes()
    for i in range(4):
        base=(2048+i*36864)*512
        put(base,data[:8<<20])
        put(base+18432*512,data[8<<20:])
