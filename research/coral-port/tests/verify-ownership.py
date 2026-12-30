"""Static ownership regression gate for the corrected SM8150 SDSP mapping path.
Does not load a kernel module, create a device, or inject faulty I/O."""
from pathlib import Path
import re
from sys import argv
source = Path(argv[1]).read_text()
def function(name):
    m=re.search(r'^static[^\n]*\b'+name+r'\(.*?^\}',source,re.M|re.S) if False else re.search(r'^static[^;{]*?\b'+name+r'\([^;{]*\)\s*\{(.*?)^\}',source,re.M|re.S)
    assert m is not None, name
    return m[1]
f=function('fastrpc_map_attach')
frel=function('fastrpc_free_map')
err=re.search(r'if \(!fastrpc_valid_sdsp_dma\(fl, map->phys, len\)\) \{([^}]+)\}',f).group(1)
label=re.search(r'goto (\w+);',err)[1]
tails=f[f.index('\n'+label+':'):]
assert f.index('map->table = table;') < f.index('!fastrpc_valid_sdsp_dma')
assert 'err = -ERANGE;' in err and not any(t in err for t in ('dma_buf_detach(', 'dma_buf_put('))
assert not any(t in tails for t in ('dma_buf_detach(', 'dma_buf_put(', 'dma_buf_unmap_attachment'))
assert tails.count('fastrpc_map_put(map);')==1
assert 'kref_put(&map->refcount, fastrpc_free_map)' in function('fastrpc_map_put')
events=['dma_buf_unmap_attachment_unlocked(', 'dma_buf_detach(', 'dma_buf_put(']
assert 'if (map->table)' in frel
assert all(frel.count(e)==1 for e in events)
assert [frel.index(e) for e in events] == sorted(frel.index(e) for e in events)
assert len(re.findall(r'\bkfree\(map\);',frel))==1
assert re.search(r'list_add_tail\(&map->node, &fl->maps\);.*?\*ppmap = map;\s*return 0;',f,re.S)
print('Static negative-path gate PASS: range refusal -> kref destructor -> unmap/detach/put/free exactly once; successful map retains its reference')
