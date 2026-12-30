import subprocess,sys
exe=sys.argv[1] if len(sys.argv)>1 else './mount-host'
m='5 1 0:5 / /mnt rw,nosuid,nodev - tmpfs tmpfs rw'
s='12 5 8:2 / /mnt/vendor/flame-persist-ro ro,nosuid,nodev,noexec,noatime - ext4 /dev/block/sda2 ro,norecovery'
a=s.replace('8:2 / /mnt/vendor/flame-persist-ro','8:2 /audio /mnt/vendor/persist/audio')
entries=[([m],0),([m,s],1),([m,s,a],1),([m,a],-1),([s],-1),([m,m,s],-1),
 ([m,s,s],-1),([m,s,a,a],-1),([m,s.replace('8:2','8:9')],-1),
 ([m,s.replace('nosuid,','')],-1),([m,s.replace('noatime','relatime')],-1),
 ([m,s.replace('ro,norecovery','rw')],-1),([m,s.replace('ro,norecovery','ro')],-1),
 ([m,s,s.replace('/mnt/vendor/flame-persist-ro','/mount/other')],-1),
 ([m,s.replace('/mnt/vendor/flame-persist-ro','/mnt/vendor/persist')],-1),
 ([m,s,s.replace('8:2','8:3').replace('/mnt/vendor/flame-persist-ro','/mnt/vendor/flame-persist-ro/sensors')],-1),
 ([m,s,'malformed'],-1),([m,s.replace('8:2','8:2x')],-1),([m.replace(' - tmpfs',' - ext4'),s],-1)]
for lines,want in entries:
 res=subprocess.check_output([exe],input='\n'.join(lines)+'\n',text=True)
 assert int(res.strip())==want,(lines,res,want)
print(f'{len(entries)} mount fixtures PASS')
