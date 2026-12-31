"""Exact static AArch64 callsite / private x28 contract on R5 and candidate."""
import io,pathlib,struct,sys
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile
old=pathlib.Path(sys.argv[1]).read_bytes()
new=pathlib.Path(sys.argv[2]).read_bytes()
md=Cs(CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN)
ranges={
 'drmGetDeviceFromDevId':(0x11180,664,[(0x11184,'str'),(0x11268,'ldr')],0x11270),
 'drmGetDevices2':(0x11ba0,412,[(0x11ba4,'stp'),(0x11d00,'ldp')],0x11d08),
 'process_device':(0x11530,0x270,[(0x11534,'str'),(0x116d0,'ldr')],0x116d8),
}
for label,(start,size,x28,ret) in ranges.items():
 ins=list(md.disasm(old[start:start+size],start))
 uses=[(i.address,i.mnemonic)for i in ins if 'x28' in i.op_str.split(',') or 'x28,' in i.op_str or 'w28' in i.op_str]
 assert uses==x28,(label,uses,x28)
 returns=[i.address for i in ins if i.mnemonic=='ret']
 assert returns==[ret],(label,returns)
 print(label,'original x28 save/restore',[(hex(a),m) for a,m in uses], 'sole RET',hex(ret))
 # Compare all instructions except four known BL patches.
 for i in ins:
  if i.address in (0x11290,0x112c8,0x11bfc,0x11c38):continue
  assert old[i.address:i.address+4]==new[i.address:i.address+4]
# x28 is only touched inside the private open helper; the probe helper reads
# it and tail-branches with untouched x0..x4/x30 to original process_device.
stub=list(md.disasm(new[0x19cf0:0x19de0],0x19cf0))
uses=[(i.address,i.mnemonic,i.op_str) for i in stub if 'x28' in i.op_str]
assert uses==[(0x19cf8,'mov','x28, xzr'),(0x19d50,'cset','x28, ne'),(0x19d6c,'cbz','x28, #0x19dd4')],uses
assert any(i.address==0x19dd4 and i.mnemonic=='b' and i.op_str=='#0x11530' for i in stub)
assert any(i.address==0x19d64 and i.mnemonic=='ldp' and i.op_str.startswith('x29, x30') for i in stub)
print('private flag writes and probe tail branch exactly as specified')
eo,en=ELFFile(io.BytesIO(old)),ELFFile(io.BytesIO(new))
for name in ('.note.android.ident','.note.android.pad_segment','.rela.dyn','.relr.dyn','.rela.plt','.eh_frame','.eh_frame_hdr'):
 assert eo.get_section_by_name(name).data()==en.get_section_by_name(name).data()
assert eo.get_section_by_name('.note.gnu.property') is None and en.get_section_by_name('.note.gnu.property') is None
print('unchanged original Android PAD/RELA/RELR/PLT/unwind data; no new BTI/PAC segment')
