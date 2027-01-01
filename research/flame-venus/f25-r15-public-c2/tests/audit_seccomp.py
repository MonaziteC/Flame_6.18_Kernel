#!/usr/bin/env python3
"""Compile the exact base+extension using upstream Minijail's host BPF compiler.
Syscall values come from the real AArch64 Android NDK headers via clang IR, not
a hand-maintained x86 table. Does not apply a filter to the host or device.
"""
import pathlib,sys,subprocess as sp,json,re
P=pathlib.Path(__file__).resolve().parents[1]
ndk=pathlib.Path(sys.argv[1]); mj=pathlib.Path(sys.argv[2]); out=pathlib.Path(sys.argv[3]);out.mkdir(exist_ok=False)
clang=ndk/'bin/aarch64-linux-android35-clang'
policy=(P/'vendor/flame-venus-c2-arm64.policy').read_text()+'\n'+(P/'vendor/flame-venus-c2-arm64-ext.policy').read_text()
rules=[x.split(':')[0] for x in policy.splitlines() if x and not x.startswith('#')]
assert len(rules)==len(set(rules)), 'duplicate syscall rule'
src='#include <asm/unistd.h>\n#include <linux/audit.h>\n#include <sys/mman.h>\n#include <errno.h>\n'+''.join(f'const long nr_{n}=__NR_{n};\n' for n in rules)+''.join(f'const long c_{n}={n};\n' for n in ['AUDIT_ARCH_AARCH64','PROT_EXEC','PROT_WRITE','MREMAP_MAYMOVE','EPERM'])
ir=sp.check_output([clang,'-x','c','-emit-llvm','-S','-o','-','-'],input=src.encode()).decode()
nums={k:int(v) for k,v in re.findall(r'@(nr_\w+|c_\w+) = .*?constant i64 (-?\d+)',ir)}
assert len(nums)==len(rules)+5, nums
arch={'arch_nr':nums['c_AUDIT_ARCH_AARCH64'],'arch_name':'aarch64','bits':64,'syscalls':{k[3:]:v for k,v in nums.items() if k.startswith('nr_')},'constants':{k[2:]:v for k,v in nums.items() if k.startswith('c_')},'syscall_groups':{}}
(out/'arch.json').write_text(json.dumps(arch)+'\n');(out/'combined.policy').write_text(policy)
sys.path.insert(0,str(mj/'tools'));import compiler,arch as a,bpf
parsed=a.Arch.load_from_json(out/'arch.json');c=compiler.PolicyCompiler(parsed).compile_file(str(out/'combined.policy'),optimization_strategy=compiler.OptimizationStrategy.BST,kill_action=bpf.KillThread())
# Simulated AF_INET/AF_INET6 must be rejected; local transport and uname allowed.
for key in ['socket','socketpair']:
 for family,maxok in [(1,True),(2,False),(10,False)]:
  r=bpf.simulate(c.instructions,parsed.arch_nr,arch['syscalls'][key],family,0,0,0,0,0)
  assert ('ALLOW' in str(r))==maxok,(key,family,r)
r=bpf.simulate(c.instructions,parsed.arch_nr,arch['syscalls']['uname'],0,0,0,0,0,0); assert 'ALLOW' in str(r),r
(out/'filter.bpf').write_bytes(bytes(c.opcodes))
print('PASS upstream Minijail AArch64 compiler; {} unique syscall rules; AF_UNIX only; uname allowed'.format(len(rules)))
