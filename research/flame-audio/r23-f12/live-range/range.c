// SPDX-License-Identifier: Apache-2.0
// Only the Pixel 4 F7 test launcher should invoke this Android arm64 CLI.
typedef int (*init_t)(int,int,int);
typedef int (*set_t)(int,int,_Bool,unsigned);
typedef int (*get_t)(int,int*,unsigned);
extern int printf(const char*,...);
extern void *dlopen(const char*,int);
extern void *dlsym(void*,const char*);
extern const char *dlerror(void);
static const unsigned speaker = 2;
static int run(int argc,char **argv,char **env) {
    if (argc!=3 || argv[1][1] || argv[2][1]) return 2;
    int stream=argv[1][0]-'0', level=argv[2][0]-'0';
    if ((stream!=2 && stream!=3) || level<0 || level>(stream==2?2:4)) return 2;
    void *h=dlopen("libaudioclient.so",2);
    if (!h) {printf("Audio client not available: %s\n",dlerror());return 3;}
    init_t init=dlsym(h,"_ZN7android11AudioSystem16initStreamVolumeE19audio_stream_type_tii");
    set_t set=dlsym(h,"_ZN7android11AudioSystem20setStreamVolumeIndexE19audio_stream_type_tib15audio_devices_t");
    get_t get=dlsym(h,"_ZN7android11AudioSystem20getStreamVolumeIndexE19audio_stream_type_tPi15audio_devices_t");
    if (!set) set=dlsym(h,"_ZN7android11AudioSystem20setStreamVolumeIndexE19audio_stream_type_tibj");
    if (!get) get=dlsym(h,"_ZN7android11AudioSystem20getStreamVolumeIndexE19audio_stream_type_tPij");
    if (!init || !set || !get) {
        printf("Unsupported libaudioclient ABI init=%d set=%d get=%d\n",!!init,!!set,!!get);
        return 4;
    }
    int idx=-1,rc=get(stream,&idx,speaker);
    printf("stream=%d get=%d index=%d\n",stream,rc,idx);
    if (rc || idx!=0) return 5;
    if (!level) {
        rc=init(stream,0,stream==2?7:25);
        printf("initStreamVolume stream=%d result=%d\n",stream,rc);
        return rc?6:0;
    }
    rc=set(stream,level,0,speaker);
    printf("setStreamVolumeIndex stream=%d speaker=%d result=%d\n",stream,level,rc);
    if (rc) return 7;
    rc=get(stream,&idx,speaker);
    printf("readback stream=%d result=%d index=%d\n",stream,rc,idx);
    return rc || idx!=level ? 8:0;
}
extern void __libc_init(void*,void*,int(*)(int,char**,char**),const void*) __attribute__((noreturn));
__attribute__((used,visibility("hidden"))) void start_c(void *sp) {
    static const unsigned long empty[6]={0};
    __libc_init(sp,0,run,empty);
}
__asm__(".text\n.globl _start\n_start:\nmov x29,xzr\nmov x30,xzr\nmov x0,sp\nb start_c\n");
