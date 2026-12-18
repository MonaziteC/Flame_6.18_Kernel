// SPDX-License-Identifier: GPL-2.0-only
/* Only stage the exact six Flame GPU files. Never expose touch firmware. */
static int stage_gpu(int vendor){
    const char *dirs[]={"/lib","/lib/firmware","/lib/firmware/qcom",
        "/lib/firmware/qcom/sm8150","/lib/firmware/qcom/sm8150/google",
        "/lib/firmware/qcom/sm8150/google/flame",NULL};
    const char *names[]={"a630_sqe.fw","a640_gmu.bin","a640_zap.mdt",
                          "a640_zap.b00","a640_zap.b01","a640_zap.b02"};
    if(vendor<0)return -ENOENT;
    for(int i=0;dirs[i];i++){
        struct stat st;
        if(mkdir(dirs[i],0755)&&errno!=EEXIST)return -errno;
        if(lstat(dirs[i],&st)||!S_ISDIR(st.st_mode))return -ENOTDIR;
    }
    for(int i=0;i<6;i++){
        char src[96],dst[192],tmp[208];
        snprintf(src,sizeof src,"firmware/%s",names[i]);
        snprintf(dst,sizeof dst,"%s/%s",dirs[i<2?2:5],names[i]);
        snprintf(tmp,sizeof tmp,"%s.tmp",dst);
        int in=filein(vendor,src);
        if(in<0)return -errno;
        struct stat st;
        if(fstat(in,&st)||!S_ISREG(st.st_mode)||st.st_size<1||st.st_size>8388608){
            close(in);return -EINVAL;
        }
        int out=open(tmp,O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC|O_NOFOLLOW,0600);
        if(out<0){int err=errno;close(in);return -err;}
        off_t left=st.st_size;
        while(left>0){
            char buf[16384];
            ssize_t n=read(in,buf,sizeof buf);
            if(n<=0||n>left||write(out,buf,n)!=n)break;
            left-=n;
        }
        close(in);
        if(close(out)||left||rename(tmp,dst)){unlink(tmp);return -EIO;}
    }
    return 0;
}
