#!/usr/bin/env python3
from pathlib import Path
import os,subprocess,sys
w=Path.cwd(); cache=Path(os.environ.get('CACHE',w.parent/'f25-agent5'));s=(cache/'host-frame-test.cpp').read_text()
s=s.replace('unsigned v=values[cfa[order][(y%2)*2+(x+k)%2]];', '''unsigned ch=cfa[order][(y%2)*2+(x+k)%2];
    unsigned z=(x+k)*0x9e3779b9u ^ y*0x85ebca6bu ^ unsigned(ch*0x27d4eb2fu);
    z ^= z >> 16; z*=0x7feb352du; z ^= z >> 15;
    unsigned v=((z ^ values[ch]) & 1023u);''')
s=s.replace('assert(!d.configure(ic,{std::ref(oc)},false));','assert(!d.configure(ic,{std::ref(oc)},(order&1) != 0));')
s=s.replace('p.red[i]=p.green[i]=p.blue[i]=p.gammaLut[i]=i;', '''p.red[i]=(i*9+4)/10;p.green[i]=i;p.blue[i]=i/2;p.gammaLut[i]=(i*i+255)/256;
    p.redCcm[i]={short(i),short(i/7),0};p.greenCcm[i]={0,short(i),short(i/9)};p.blueCcm[i]={short(-int(i)/7),0,short(i)};''')
s=s.replace('const uint8_t vy=full_y', '/* replaced by bytewise reference check */\n#if 0\n const uint8_t vy=full_y')
s=s.replace('// No writes into memory tail', '#endif\n // No writes into memory tail')
a=s.index(' printf("PASS order=');b=s.index('\n}',a)
s=s[:a]+''' SwIspStats isp; assert(pread(d.getStatsFD().get(), &isp, sizeof(isp),0)==sizeof(isp));
 assert(fwrite(&isp,1,sizeof(isp),stdout)==sizeof(isp));
 assert(fwrite(y.data,1,sizes[0],stdout)==sizes[0]);
 assert(fwrite(uvData,1,sizes[1],stdout)==sizes[1]);
 fprintf(stderr,"w=%u h=%u cfa=%u rawstride=%u ystride=%u cropY=%u inputShared=%u ccm=%u time_us=%lld\\n",ow,oh,order,stride,oc.stride,((H-oh)/2)&~1U,shared,order&1,(long long)us);
'''+s[b:]
a=s.index(' run(4024,3024,');b=s.index('\n return 0;',a)
s=s[:a]+''' const PixelFormat all[]={formats::SBGGR10_CSI2P,formats::SGBRG10_CSI2P,formats::SGRBG10_CSI2P,formats::SRGGB10_CSI2P};
 const unsigned dims[][2]={{320,240},{640,480},{1280,720},{1280,960},{1600,1200},{1920,1080},{4024,3024},{644,482},{4,2},{4020,3022}};
 for(auto &p:dims) for(unsigned o=0;o<4;o++) run(p[0],p[1],all[o],o,o&1,o&2);
'''+s[b:]
(w/'compare.cpp').write_text(s)
b=cache/'host'; src=w/'libcamera-0.5.2'; base=b/'src/libcamera/base'
obj=sorted((b/'src/libcamera/libcamera.so.0.5.2.p').glob('*.o')); old=next(x for x in obj if x.name=='software_isp_debayer_cpu.cpp.o');libyaml=cache/'hprefix/lib/libyaml.a'
for n,objs,input in [('r2',obj,w/'compare.cpp'),('r6',[(w/'host-r6.o' if f==old else f) for f in obj],w/'compare.cpp'),('assert-r6',[(w/'host-r6.o' if f==old else f) for f in obj],cache/'host-frame-test.cpp')]:
 subprocess.run(['c++','-std=c++17','-O2','-DLIBCAMERA_BASE_PRIVATE','-include',b/'config.h','-I'+str(src/'include'),'-I'+str(b/'include'),'-I'+str(src/'src/libcamera/software_isp'),'-I'+str(src/'src/libcamera'),input,*objs,'-L'+str(base),'-Wl,-rpath,'+str(base),'-lcamera-base','-Wl,--wrap=ioctl','-ldl','-pthread','-lgnutls',libyaml,'-o',w/n],check=True)
