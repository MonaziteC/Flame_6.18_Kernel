"""Gate for exact R5 source libdrm and the R7 patch. No ELF loading or writes."""
import argparse,hashlib,io,json,pathlib,re,struct,subprocess
from elftools.elf.elffile import ELFFile
P=pathlib.Path
p=argparse.ArgumentParser()
p.add_argument('old',type=P);p.add_argument('new',type=P);p.add_argument('stub',type=P)
p.add_argument('consumers',type=P,nargs='+')
a=p.parse_args()
sha=lambda b:hashlib.sha256(b).hexdigest()
old,new=a.old.read_bytes(),a.new.read_bytes();stub=a.stub.read_bytes()
assert sha(old)=='ec7c62f2d631e20e31075468a1a80e2206feba2fe281b14ccf2195dd6c8a6290'
assert sha(new)=='cd5d62d01d540ee51181ca6ba951b2b1796ff26bde07478ce43a615494c1e1f8'
assert len(old)==len(new)==133736 and len(stub)==268
assert new[0x19cf0:0x19dfc]==stub
patches={0x11290:(0x199e0,0x19cf0),0x11bfc:(0x199e0,0x19cf0),0x112c8:(0x11530,0x19d6c),0x11c38:(0x11530,0x19d6c)}
def bl(pc,target):return 0x94000000|(((target-pc)//4)&0x3ffffff)
for pc,(before,after) in patches.items():
 assert struct.unpack_from('<I',old,pc)[0]==bl(pc,before) and struct.unpack_from('<I',new,pc)[0]==bl(pc,after)
allow=set(range(0xd0,0xe0))|set(range(0x2b0,0x2c0))|set(range(0x19cf0,0x19dfc))
for v in patches:allow.update(range(v,v+4))
changed={i for i,(x,y) in enumerate(zip(old,new))if x!=y}
assert len(changed)==250 and changed<=allow
eo,en=ELFFile(io.BytesIO(old)),ELFFile(io.BytesIO(new))
assert dict(eo.header)==dict(en.header)
po,pn=list(eo.iter_segments()),list(en.iter_segments())
assert len(po)==len(pn)==10
for i,(x,y) in enumerate(zip(po,pn)):
 h1,h2=dict(x.header),dict(y.header)
 if i==2:
  assert h1['p_type']=='PT_LOAD' and h1['p_flags']==5 and h1['p_vaddr']==h1['p_offset']==0xc000 and h1['p_align']==0x4000
  assert h1['p_filesz']==h1['p_memsz']==0xdcf0
  h1['p_filesz']+=len(stub);h1['p_memsz']+=len(stub)
  # Preserve exact page geometry (4KiB and 16KiB).
  for page in (4096,16384):
   end1=x['p_vaddr']+x['p_memsz'];end2=y['p_vaddr']+y['p_memsz']
   assert (end1+page-1)//page==(end2+page-1)//page
 assert h1==h2,(i,h1,h2)
for x,y in zip(eo.iter_sections(),en.iter_sections()):
 assert x.name==y.name and dict(x.header)==dict(y.header)
 if x.name not in ('.text','.note.gnu.build-id'):assert x.data()==y.data(),x.name
def r(p,*q):return subprocess.check_output(['readelf','-W',*q,str(p)],text=True)
for flags in ('-d','--dyn-syms','-r','-V','-h','-S'):
 assert r(a.old,flags)==r(a.new,flags),flags
def symbols(e):
 t=e.get_section_by_name('.dynsym')
 return {s.name for s in t.iter_symbols() if s['st_info']['bind'] in ('STB_GLOBAL','STB_WEAK') and s['st_shndx']!='SHN_UNDEF'}
exp=symbols(eo);assert exp==symbols(en) and len(exp)==212
consumers={}
for path in a.consumers:
 e=ELFFile(io.BytesIO(path.read_bytes()));d=e.get_section_by_name('.dynamic')
 dep=[t.needed for t in d.iter_tags('DT_NEEDED')]
 assert 'libdrm.so' in dep,(path,dep)
 sy=e.get_section_by_name('.dynsym');imp={s.name for s in sy.iter_symbols() if s['st_shndx']=='SHN_UNDEF' and s.name.startswith('drm') and s.name in exp}
 assert imp<=symbols(en)
 consumers[str(path.name)]={'sha256':sha(path.read_bytes()),'libdrm_symbols_preserved':len(imp)}
print(json.dumps({'candidate':sha(new),'exact_changed_bytes':len(changed),'unchanged_bytes':len(new)-len(changed),'stub':sha(stub),'same_sections_except_text_and_buildid':True,'same_dynamic_and_relocations':True,'same_symbol_versions':True,'same_page_geometry_4k_and_16k':True,'exports':len(exp),'consumers':consumers},indent=2))
