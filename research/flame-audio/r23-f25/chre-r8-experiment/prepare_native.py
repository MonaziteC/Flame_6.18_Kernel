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

def harden_device(data):
    start=data.index('int open_device_node(int domain_id) {')
    end=data.index('\n}\n',start)+2
    body=data[start:end]
    assert body.count('get_domain_device_names(domain, &secure_dev, &non_secure_dev);')==1
    assert body.count('dev = open(secure_dev, O_NONBLOCK);')==1
    assert body.count('dev = open(non_secure_dev, O_NONBLOCK);')==1
    body='''int open_device_node(int domain_id) {
  int domain = GET_DOMAIN_FROM_EFFEC_DOMAIN_ID(domain_id);
  int sess_id = GET_SESSION_ID_FROM_DOMAIN_ID(domain_id);
  const char *secure_dev = NULL, *non_secure_dev = NULL;
  if (!IS_VALID_DOMAIN_ID(domain) || sess_id != 0) { errno = EACCES; return -1; }
  get_domain_device_names(domain, &secure_dev, &non_secure_dev);
  if (!secure_dev || !non_secure_dev ||
      strcmp(secure_dev, "/dev/fastrpc-sdsp-secure") ||
      strcmp(non_secure_dev, "/dev/fastrpc-sdsp")) { errno=EACCES;return -1; }
  return flame_chre_open_device();
}'''
    return data[:start]+body+data[end:]

def harden_stdio(data):
    # Preserve only the canonical read-only search roots in absolute stat.
    beg=data.index('__QAIC_HEADER(apps_std_stat)(')
    end=data.index('__QAIC_HEADER(apps_std_ftrunc)(',beg)
    part=data[beg:end]
    old='''      "/persist/sensors/registry", "/persist/sensors/registry/registry",
      "/persist/sensors/registry/config", "/mnt/vendor/persist/sensors/registry",
      "/mnt/vendor/persist/sensors/registry/registry",
      "/mnt/vendor/persist/sensors/registry/config", "/vendor/etc/sensors/config"'''
    part=one(part,old,'      "/vendor/dsp", "/vendor/dsp/sdsp", "/vendor/lib/rfsa/adsp"')
    data=data[:beg]+part+data[end:]
    # Plain FILE open: ensure output initialized on error, close on allocation error.
    beg=data.index('__QAIC_IMPL(apps_std_fopen)(const char *name,')
    end=data.index('__QAIC_IMPL(apps_std_fopen_fd)',beg)
    part=data[beg:end]
    part=one(part,'  VERIFYC(name != NULL, AEE_EBADPARM);','  VERIFYC(name != NULL && mode != NULL && psout != NULL, AEE_EBADPARM);\n  *psout=0;')
    part=one(part,'    return apps_std_FILE_alloc(stream, psout);','''    nErr=apps_std_FILE_alloc(stream, psout);
    if(nErr){fclose(stream);*psout=0;}
    return nErr;''')
    data=data[:beg]+part+data[end:]
    # ID34: only true complete data can be mapped. Actual vendor CHRE ELF
    # dependencies and nanoapps are < 1 MiB; bounded 16 MiB accommodates
    # future factory assets. Do not return a partial or stale fd.
    beg=data.index('__QAIC_IMPL(apps_std_fopen_fd)(')
    end=data.index('__QAIC_IMPL(apps_std_freopen)(',beg)
    part=data[beg:end]
    part=one(part,'  int sz = 0, fdfile = 0;','  ssize_t sz = 0; size_t count=0; int fdfile = -1;')
    part=one(part,'  VERIFYC(name != NULL, AEE_EBADPARM);','''  if(!fd||!len)return AEE_EBADPARM;
  *fd=-1;*len=0;
  VERIFYC(name != NULL && mode != NULL, AEE_EBADPARM);''')
    part=one(part,'  VERIFYC(0 == fstat(fdfile, &statbuf), ERRNO);','''  VERIFYC(0 == fstat(fdfile, &statbuf), ERRNO);
  VERIFYC(S_ISREG(statbuf.st_mode)&&statbuf.st_size>0&&statbuf.st_size<=16*1024*1024,AEE_EBADPARM);''')
    part=one(part,'''  PROFILE_ALWAYS(&read_time, sz = read(fdfile, source, statbuf.st_size););
  if (sz < 0) {
    nErr = AEE_EFILE;
    goto bail;
  }''','''  while(count<(size_t)statbuf.st_size){
    sz=read(fdfile,(char*)source+count,(size_t)statbuf.st_size-count);
    if(sz<0&&errno==EINTR)continue;
    if(sz<=0){nErr=AEE_EFILE;goto bail;}
    count+=(size_t)sz;
  }''')
    part=one(part,'  *fd = rpcmem_to_fd(source);','  *fd = rpcmem_to_fd(source);\n  VERIFYC(*fd>=0,AEE_EFILE);')
    part=one(part,'  VERIFY(AEE_SUCCESS == nErr);','  VERIFY(AEE_SUCCESS == nErr);\n  mmap_pass=true;')
    part=one(part,'      source = NULL;\n    }','      source = NULL;\n    }\n    *fd=-1;*len=0;')
    data=data[:beg]+part+data[end:]
    # ID36: equivalent guarded direct absolute readonly name, as in ID19.
    beg=data.index('__QAIC_IMPL(apps_std_fopen_with_env_fd)(')
    end=data.index('__QAIC_IMPL(apps_std_get_search_paths_with_env)(',beg)
    part=data[beg:end]
    part=one(part,'  VERIFYC(NULL != mode, AEE_EBADPARM);','''  if(!fd||!len)return AEE_EBADPARM;
  *fd=-1;*len=0;
  VERIFYC(NULL != mode, AEE_EBADPARM);''')
    anchor='  if (strncmp(envvarname, ADSP_LIBRARY_PATH,'
    part=one(part,anchor,'''  if(strcmp(delim,";") || (strcmp(envvarname,ADSP_LIBRARY_PATH)&&strcmp(envvarname,DSP_LIBRARY_PATH))){
    nErr=EACCES;goto bail;
  }
  if(name[0]=='/'){
    if(!flame_abs19_allowed(envvarname,delim,name,mode)){errno=EACCES;nErr=EACCES;}
    else nErr=apps_std_fopen_fd(name,mode,fd,len);
    goto bail;
  }
'''+anchor)
    part=one(part,'''      FARF(ALWAYS, "Successfully opened file %s", absName);
      goto bail;''','''      FARF(ALWAYS, "Successfully opened file %s", absName);
      nErr=err;
      goto bail;''')
    part=one(part,'  if (nErr != AEE_SUCCESS) {','  if (nErr != AEE_SUCCESS) {\n    *fd=-1;*len=0;')
    data=data[:beg]+part+data[end:]
    # No empty delimiter loop or attacker-controlled env family in CHRE.
    beg=data.index('__QAIC_IMPL(apps_std_fopen_with_env)(')
    end=data.index('__QAIC_IMPL(apps_std_fopen_with_env_fd)(',beg)
    part=data[beg:end]
    part=one(part,'  VERIFYC(NULL != mode, AEE_EBADPARM);','  if(!psout)return AEE_EBADPARM;\n  *psout=0;\n  VERIFYC(NULL != mode, AEE_EBADPARM);')
    part=one(part,"  if (name[0] == '/') {",'''  if(strcmp(delim,";") || (strcmp(envvarname,ADSP_LIBRARY_PATH)&&strcmp(envvarname,DSP_LIBRARY_PATH))){
    nErr=EACCES;goto bail;
  }
  if (name[0] == '/') {''')
    data=data[:beg]+part+data[end:]
    return data
