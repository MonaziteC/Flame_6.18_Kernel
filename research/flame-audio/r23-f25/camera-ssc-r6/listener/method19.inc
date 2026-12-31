  /* Only ID 19, the named Android sensor firmware route. Never prepend a
   * DSP library prefix to an absolute registry/config/socinfo path. Do not
   * add an empty component (cwd) to the library search path. */
  if (name[0] == '/') {
    if (!psout || !flame_abs19_allowed(envvarname, delim, name, mode)) {
      errno = EACCES;
      nErr = EACCES;
    } else {
      nErr = apps_std_fopen(name, mode, psout);
    }
    flame_abs19_note(nErr);
    goto bail;
  }
