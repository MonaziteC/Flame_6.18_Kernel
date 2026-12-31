// SPDX-License-Identifier: BSD-3-Clause
#ifndef FLAME_SENSOR_PATHS_H
#define FLAME_SENSOR_PATHS_H
#include <dirent.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdint.h>
#include <sys/stat.h>
int flame_registry_ready(void);
void flame_reverse_note(void);
uint32_t flame_reverse_count(void);
FILE *flame_fopen(const char *, const char *);
FILE *flame_freopen(const char *, const char *, FILE *);
DIR *flame_opendir(const char *);
int flame_stat(const char *, struct stat *);
int flame_remove(const char *);
int flame_mkdir(const char *, mode_t);
int flame_rmdir(const char *);
int flame_rename(const char *, const char *);
__attribute__((visibility("hidden"))) void flame_dispatch_observe(uint32_t,int);
__attribute__((visibility("hidden"))) bool flame_abs19_allowed(const char*,const char*,const char*,const char*);
__attribute__((visibility("hidden"))) void flame_abs19_note(int);
void flame_io_snapshot(uint32_t v[9]);
#endif
