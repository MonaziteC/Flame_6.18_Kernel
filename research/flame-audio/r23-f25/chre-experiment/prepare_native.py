"""Local SDK hardening for CHRE role only; applied to pinned source."""
def one(s,a,b):
 assert s.count(a)==1,a
 return s.replace(a,b)
def harden_open(data):
 start=data.index('int remote_handle_open(const char *name, remote_handle *ph)')
 end=data.index('int remote_handle64_open(',start)
 body=data[start:end]
 key='  VERIFY(AEE_SUCCESS == (nErr = fastrpc_init_once()));'
 body=one(body,key,'  if (!name || !ph) return AEE_EBADPARM;\n  *ph=0;\n'+key)
 key='  FASTRPC_ATRACE_END();\n  return nErr;'
 body=one(body,key,'  if (nErr) *ph=(remote_handle)-1;\n'+key)
 return data[:start]+body+data[end:]
def restrict_mod(data):
 start=data.index('static int open_mod_table_open(struct open_mod_table *me,')
 end=data.index('\nstatic void open_mod_close',start)
 assert 'open_mod_table_open_dynamic(' in data[start:end]
 header=data[start:data.index('{',start)+1]
 body='''
  /* The CHRE AP process has built-in SDK reverse modules only.
   * Never load an AP DSO chosen by a reverse DSP request. */
  (void)dlerr; (void)dlerrorLen;
  int nErr=open_mod_table_open_static_override(me,uri,handle);
  if (nErr) nErr=open_mod_table_open_static(me,uri,handle);
  if (pdlErr) *pdlErr=nErr;
  return nErr;
}
'''
 return data[:start]+header+body+data[end:]
