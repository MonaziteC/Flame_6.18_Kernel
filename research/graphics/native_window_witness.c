/* SPDX-License-Identifier: MIT
 * V18 developer witness, not part of the RAM boot or user distribution.
 * Uses the framework's allocator/native-window path and the active EGL driver.
 */
#include <android/hardware_buffer.h>
#include <android/log.h>
#include <android/native_activity.h>
#include <android/native_window.h>
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES2/gl2.h>
#include <GLES2/gl2ext.h>
#include <errno.h>
#include <poll.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#define TAG "FlameGraphicsWitness"
#define SIZE 64u
#define LOG(prio, ...) __android_log_print((prio),TAG,__VA_ARGS__)

/* No fake completions: a returned sync_file must signal before texture import. */
static bool await_fence(int fd)
{
    if (fd < 0)
        return true; /* Platform caller documents -1 as already complete. */
    struct pollfd f={.fd=fd,.events=POLLIN};
    struct timespec start={0}, now={0};
    if (clock_gettime(CLOCK_MONOTONIC,&start)) {close(fd);return false;}
    int wait_ms=1500, rc;
    do {
        rc=poll(&f,1,wait_ms);
        if (rc>=0 || errno!=EINTR) break;
        if(clock_gettime(CLOCK_MONOTONIC,&now)) break;
        long elapsed=(now.tv_sec-start.tv_sec)*1000+
          (now.tv_nsec-start.tv_nsec)/1000000;
        wait_ms=(elapsed<1500)?1500-(int)elapsed:0;
    } while(wait_ms>0);
    close(fd);
    return rc==1 && (f.revents&POLLIN) && !(f.revents&(POLLERR|POLLNVAL|POLLHUP));
}

static bool has(const char *list,const char *name)
{
    if(!list)return false;
    size_t len=strlen(name);
    for(const char *s=list;(s=strstr(s,name));s+=len)
        if((s==list||s[-1]==' ')&&(s[len]==' '||!s[len]))
            return true;
    return false;
}

static GLuint make_program(void)
{
    static const char *const src[]={
        "attribute vec2 p; varying vec2 uv; void main(){uv=p*0.5+0.5;gl_Position=vec4(p,0.0,1.0);}",
        "precision mediump float; varying vec2 uv; uniform sampler2D tex; void main(){gl_FragColor=texture2D(tex,uv);}"
    };
    const GLenum kind[]={GL_VERTEX_SHADER,GL_FRAGMENT_SHADER};
    GLuint p=glCreateProgram();
    if(!p)return 0;
    GLint ok=0;
    for(unsigned i=0;i<2;i++){
        GLuint s=glCreateShader(kind[i]);
        if(!s){glDeleteProgram(p);return 0;}
        glShaderSource(s,1,&src[i],NULL);
        glCompileShader(s);
        glGetShaderiv(s,GL_COMPILE_STATUS,&ok);
        if(!ok){glDeleteShader(s);glDeleteProgram(p);return 0;}
        glAttachShader(p,s);
        glDeleteShader(s);
    }
    glBindAttribLocation(p,0,"p");
    glLinkProgram(p);
    glGetProgramiv(p,GL_LINK_STATUS,&ok);
    if(!ok){glDeleteProgram(p);return 0;}
    return p;
}

static const uint8_t pattern[2][2][4]={
    {{255,0,0,255},{0,255,0,255}},
    {{0,0,255,255},{255,255,0,255}}
};
static bool close_pixel(const uint8_t a[4],const uint8_t b[4])
{
    for(unsigned i=0;i<3;i++){
        int v=(int)a[i]-(int)b[i];
        if(v>8 || v< -8)return false;
    }
    return true;
}

static const char *frame(EGLDisplay d,EGLSurface surface,GLuint p,unsigned idx,
                         PFNEGLGETNATIVECLIENTBUFFERANDROIDPROC getnative,
                         PFNEGLCREATEIMAGEKHRPROC image_create,
                         PFNEGLDESTROYIMAGEKHRPROC image_destroy,
                         PFNGLEGLIMAGETARGETTEXTURE2DOESPROC bind_image)
{
    const char *status="allocator";
    const AHardwareBuffer_Desc req={
      .width=SIZE,.height=SIZE,.layers=1,
      .format=AHARDWAREBUFFER_FORMAT_R8G8B8A8_UNORM,
      .usage=AHARDWAREBUFFER_USAGE_CPU_WRITE_OFTEN|AHARDWAREBUFFER_USAGE_GPU_SAMPLED_IMAGE,
    };
    AHardwareBuffer *b=NULL;
    EGLImageKHR image=EGL_NO_IMAGE_KHR;
    GLuint t=0;
    if(!AHardwareBuffer_isSupported(&req)||AHardwareBuffer_allocate(&req,&b)||!b)
        goto out;
    AHardwareBuffer_Desc got={0};
    AHardwareBuffer_describe(b,&got);
    status="allocation-description";
    if(got.width!=SIZE||got.height!=SIZE||got.layers!=1||
       got.format!=req.format||got.stride<SIZE||got.stride>SIZE*32||
       (got.usage&AHARDWAREBUFFER_USAGE_PROTECTED_CONTENT))goto out;
    void *addr=NULL;
    status="write-lock";
    if(AHardwareBuffer_lock(b,AHARDWAREBUFFER_USAGE_CPU_WRITE_OFTEN,-1,NULL,&addr))goto out;
    if(!addr){(void)AHardwareBuffer_unlock(b,NULL);goto out;}
    uint8_t *pixels=addr;
    for(unsigned y=0;y<SIZE;y++)
      for(unsigned x=0;x<SIZE;x++)
        memcpy(pixels+4*((size_t)y*got.stride+x),pattern[idx][x>=SIZE/2],4);
    int fence=-1;
    status="producer-fence";
    if(AHardwareBuffer_unlock(b,&fence)){if(fence>=0)close(fence);goto out;}
    if(!await_fence(fence))goto out;

    status="egl-native-client-buffer";
    EGLClientBuffer client=getnative(b);
    if(!client)goto out;
    const EGLint imattrs[]={EGL_IMAGE_PRESERVED_KHR,EGL_TRUE,EGL_NONE};
    status="egl-image-import";
    image=image_create(d,EGL_NO_CONTEXT,EGL_NATIVE_BUFFER_ANDROID,client,imattrs);
    if(image==EGL_NO_IMAGE_KHR)goto out;
    status="gles-texture-import";
    glGenTextures(1,&t);
    if(!t)goto out;
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D,t);
    bind_image(GL_TEXTURE_2D,image);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
    if(glGetError()!=GL_NO_ERROR)goto out;

    status="native-surface-size";
    EGLint w=0,h=0;
    if(!eglQuerySurface(d,surface,EGL_WIDTH,&w)||!eglQuerySurface(d,surface,EGL_HEIGHT,&h)||
       w<16||h<16)goto out;
    status="render-readback";
    static const GLfloat xy[]={-1.f,-1.f,1.f,-1.f,-1.f,1.f,1.f,1.f};
    glViewport(0,0,w,h);
    /* Do not let an untouched buffer happen to match either expected pattern. */
    glClearColor(.5f,.5f,.5f,1.f);
    glClear(GL_COLOR_BUFFER_BIT);
    glUseProgram(p);
    glUniform1i(glGetUniformLocation(p,"tex"),0);
    glVertexAttribPointer(0,2,GL_FLOAT,GL_FALSE,0,xy);
    glEnableVertexAttribArray(0);
    glDrawArrays(GL_TRIANGLE_STRIP,0,4);
    glDisableVertexAttribArray(0);
    uint8_t left[4]={0},right[4]={0};
    glReadPixels(w/4,h/2,1,1,GL_RGBA,GL_UNSIGNED_BYTE,left);
    glReadPixels(w-w/4-1,h/2,1,1,GL_RGBA,GL_UNSIGNED_BYTE,right);
    if(glGetError()!=GL_NO_ERROR || !close_pixel(left,pattern[idx][0]) ||
       !close_pixel(right,pattern[idx][1]))goto out;

    status="native-window-swap";
    if(!eglSwapBuffers(d,surface))goto out;
    status=NULL;
out:
    if(t)glDeleteTextures(1,&t);
    if(image!=EGL_NO_IMAGE_KHR)(void)image_destroy(d,image);
    if(b)AHardwareBuffer_release(b);
    return status;
}

static void on_window(ANativeActivity *activity,ANativeWindow *window)
{
    (void)activity;
    if(!window)return;
    const char *fail="egl-initialize";
    EGLDisplay d=eglGetDisplay(EGL_DEFAULT_DISPLAY);
    EGLContext context=EGL_NO_CONTEXT;
    EGLSurface surface=EGL_NO_SURFACE;
    GLuint p=0;
    bool initialized=false,current=false;
    if(d==EGL_NO_DISPLAY||!eglInitialize(d,NULL,NULL))goto out;
    initialized=true;
    fail="egl-native-buffer-extensions";
    const char *ext=eglQueryString(d,EGL_EXTENSIONS);
    if(!has(ext,"EGL_ANDROID_get_native_client_buffer") ||
       !has(ext,"EGL_ANDROID_image_native_buffer") ||
       !(has(ext,"EGL_KHR_image_base")||has(ext,"EGL_KHR_image")))goto out;
    PFNEGLGETNATIVECLIENTBUFFERANDROIDPROC getnative=
      (PFNEGLGETNATIVECLIENTBUFFERANDROIDPROC)eglGetProcAddress("eglGetNativeClientBufferANDROID");
    PFNEGLCREATEIMAGEKHRPROC image_create=(PFNEGLCREATEIMAGEKHRPROC)eglGetProcAddress("eglCreateImageKHR");
    PFNEGLDESTROYIMAGEKHRPROC image_destroy=(PFNEGLDESTROYIMAGEKHRPROC)eglGetProcAddress("eglDestroyImageKHR");
    if(!getnative||!image_create||!image_destroy)goto out;
    fail="egl-window-config";
    const EGLint config_attrs[]={EGL_SURFACE_TYPE,EGL_WINDOW_BIT,EGL_RENDERABLE_TYPE,EGL_OPENGL_ES2_BIT,
        EGL_RED_SIZE,8,EGL_GREEN_SIZE,8,EGL_BLUE_SIZE,8,EGL_ALPHA_SIZE,8,EGL_NONE};
    const EGLint context_attrs[]={EGL_CONTEXT_CLIENT_VERSION,2,EGL_NONE};
    EGLConfig config=NULL;
    EGLint count=0,format=0;
    if(!eglBindAPI(EGL_OPENGL_ES_API) || !eglChooseConfig(d,config_attrs,&config,1,&count) ||
       count!=1 || !eglGetConfigAttrib(d,config,EGL_NATIVE_VISUAL_ID,&format))goto out;
    fail="native-window-format";
    if(ANativeWindow_setBuffersGeometry(window,0,0,format))goto out;
    fail="egl-window-surface";
    surface=eglCreateWindowSurface(d,config,window,NULL);
    if(surface==EGL_NO_SURFACE)goto out;
    fail="egl-window-context";
    context=eglCreateContext(d,config,EGL_NO_CONTEXT,context_attrs);
    if(context==EGL_NO_CONTEXT||!eglMakeCurrent(d,surface,surface,context))goto out;
    current=true;
    fail="expected-freedreno-a640";
    const char *renderer=(const char *)glGetString(GL_RENDERER);
    const char *version=(const char *)glGetString(GL_VERSION);
    /* Mesa's pinned Adreno 640 GPU table publishes FD640. Reject vendor KGSL,
       software Mesa and other display paths instead of taking a false pass. */
    if(!renderer || strcmp(renderer,"FD640") || !version || !strstr(version,"Mesa"))
        goto out;
    fail="gles-image-extension";
    const char *gl_ext=(const char *)glGetString(GL_EXTENSIONS);
    if(!has(gl_ext,"GL_OES_EGL_image"))goto out;
    PFNGLEGLIMAGETARGETTEXTURE2DOESPROC bind_image=
      (PFNGLEGLIMAGETARGETTEXTURE2DOESPROC)eglGetProcAddress("glEGLImageTargetTexture2DOES");
    if(!bind_image)goto out;
    fail="gles-shader";
    p=make_program();
    if(!p)goto out;
    for(unsigned idx=0;idx<2;idx++){
       fail=frame(d,surface,p,idx,getnative,image_create,image_destroy,bind_image);
       if(fail)goto out;
       LOG(ANDROID_LOG_INFO,"frame=%u rgba-readback-and-window-swap=ok",idx+1);
    }
out:
    if(fail)
        LOG(ANDROID_LOG_ERROR,"blocked at %s egl=0x%x",fail,eglGetError());
    else
        LOG(ANDROID_LOG_INFO,"NativeWindow path passed; physical scanout not asserted");
    if(p)glDeleteProgram(p);
    if(current)(void)eglMakeCurrent(d,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT);
    if(context!=EGL_NO_CONTEXT)(void)eglDestroyContext(d,context);
    if(surface!=EGL_NO_SURFACE)(void)eglDestroySurface(d,surface);
    if(initialized)(void)eglTerminate(d);
}

__attribute__((visibility("default")))
void ANativeActivity_onCreate(ANativeActivity *activity,void *state,size_t size)
{
    (void)state;(void)size;
    activity->callbacks->onNativeWindowCreated=on_window;
}
