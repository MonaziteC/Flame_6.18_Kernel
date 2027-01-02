import json,hashlib,subprocess,pathlib
P=pathlib.Path
def sha(p):return hashlib.sha256(P(p).read_bytes()).hexdigest()
r=json.load(open('receipts.json'))
m=r['modules']
h=dict(scope='native-reviewed-private-c2-only',release=r['kernel'],notes=r['notes_expected'],mask=r['admitted'],receipts={x['name'].split('.')[3]+'-'+x['name'].split('.')[-1]:x['evidence_sha256'] for x in r['tuples']},**{k:m['modules/venus-'+k+'.ko'] for k in ['core','enc','dec']})
# Only the reviewed H2 hardware tuple set. No app or H3 hardware receipt.
approval='b3d6bd0ac821ae7c61e9a83b9769a501124ea68c7f924997706e482dac67dd55'
assert sha('native.json')==approval and json.load(open('native.json'))==h
subprocess.run(['python','research/flame-venus/r16-c2-joint/stage.py','pub/source','enc/SOURCE/vendor-source','research','service3','--review','native.json','--approval',approval,'--modules','h2test/modules'],check=True)
def edit(p,a,b):
 p=P(p);s=p.read_text();assert a in s,a;p.write_text(s.replace(a,b))
target=sha('obj/drivers/media/platform/qcom/venus/venus-enc.ko')
edit('service3/EncoderTarget.h','inline constexpr char kEncoderSha[]=', 'inline constexpr char kBoundDriverSha[]="'+target+'"; inline constexpr char kEncoderSha[]=')
edit('service3/JointStore.h','if (proofs.empty()', 'if (!pin::sha256Literal(kBoundDriverSha) || proofs.empty()')
P('dep/PublicEvidenceLock.cpp').write_text(P('old/PRIVATE/PublicEvidenceLock.cpp').read_text().replace('59eaac7666a786b81f3d61096f04a117f7edf97c47123394a7b57a51a8e2113c',h['core']))
for name in ['FlameEncoderFactory','PublicService']:
 edit('service3/'+name+'.cpp','sys.boot_completed','vendor.flame.venus.public.boot')
f='service3/FlameEncoderFactory.cpp'
edit(f,'#include "FlameEncoderFactory.h"','#include "FlameEncoderFactory.h"\n#include "EncoderTarget.h"')
edit(f,'prop(kNativeDigest)!=p.nativeReceiptSha256','prop(kNativeDigest)!="'+sha('native.json')+'"||prop("vendor.flame.venus.encoder.driver")!=joint::kBoundDriverSha')
edit('service3/vendor/flame-public-c2.rc.source-only','on post-fs','on property:sys.boot_completed=1\n    setprop vendor.flame.venus.public.boot 1\n\non post-fs\n    setprop vendor.flame.venus.public.boot 0\n    setprop vendor.flame.venus.encoder.driver pending')
