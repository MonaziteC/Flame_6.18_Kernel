set -eu
. ../env.sh
e2fsck -fn v.img
debugfs -R 'dump /bin/flame_sensor_seed reread.seed' v.img
debugfs -R 'dump /etc/init/flame-sensor-seed.rc reread.rc' v.img
debugfs -R 'dump /lib64/hw/camera.msmnile.so reread.hal' v.img
cmp r4.rc reread.rc
cmp hal4.so reread.hal
cmp -n $(stat -c%s seed) seed reread.seed
sha256sum reread.*
sha256sum v.img >vendor.sha
