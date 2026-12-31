  /* ID31 may stat exactly a firmware registry/config directory without
   * opening a FILE. Resolve and pin through flame_stat; no new path rights. */
  if (name[0] == '/') {
    absolute = true;
    const char *path = NULL;
    static const char *const dirs[] = {
      "/persist/sensors/registry", "/persist/sensors/registry/registry",
      "/persist/sensors/registry/config", "/mnt/vendor/persist/sensors/registry",
      "/mnt/vendor/persist/sensors/registry/registry",
      "/mnt/vendor/persist/sensors/registry/config", "/vendor/etc/sensors/config"
    };
    for (unsigned i = 0; i < sizeof(dirs)/sizeof(*dirs); ++i) {
      size_t len = strlen(dirs[i]);
      if (!strncmp(name, dirs[i], len) &&
          (!name[len] || (name[len] == '/' && !name[len+1]))) {
        path = dirs[i];
        break;
      }
    }
    if (!path && flame_abs19_allowed(ADSP_LIBRARY_PATH, ";", name, "r"))
      path = name;
    if (!path) { errno = EACCES; nErr = errno; goto bail; }
    if (flame_stat(path, &st)) { if (!errno) errno = EIO; nErr = errno; goto bail; }
    goto got_stat;
  }
