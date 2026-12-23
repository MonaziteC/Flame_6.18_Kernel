// SPDX-License-Identifier: Apache-2.0
// Called on the dedicated test renderer thread, after the last window draw.
#include <jni.h>
#include <android/hardware_buffer.h>
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES3/gl3.h>
#include <GLES2/gl2ext.h>
#include <poll.h>
#include <unistd.h>
#include <cstring>

namespace {
template<class T> T proc(const char *name) {
    return reinterpret_cast<T>(eglGetProcAddress(name));
}
struct BufferTest {
    EGLDisplay d=eglGetCurrentDisplay();
    AHardwareBuffer *buffer{};
    EGLImageKHR image=EGL_NO_IMAGE_KHR;
    GLuint texture{}, fbo{};
    PFNEGLDESTROYIMAGEKHRPROC destroy=proc<PFNEGLDESTROYIMAGEKHRPROC>("eglDestroyImageKHR");
    PFNEGLCREATESYNCKHRPROC createSync=proc<PFNEGLCREATESYNCKHRPROC>("eglCreateSyncKHR");
    PFNEGLDESTROYSYNCKHRPROC destroySync=proc<PFNEGLDESTROYSYNCKHRPROC>("eglDestroySyncKHR");
    PFNEGLDUPNATIVEFENCEFDANDROIDPROC duplicate=proc<PFNEGLDUPNATIVEFENCEFDANDROIDPROC>("eglDupNativeFenceFDANDROID");

    ~BufferTest() {
        if (fbo) glDeleteFramebuffers(1,&fbo);
        if (texture) glDeleteTextures(1,&texture);
        if (image!=EGL_NO_IMAGE_KHR) destroy(d,image);
        if (buffer) AHardwareBuffer_release(buffer);
    }
    int run() {
        if (d==EGL_NO_DISPLAY || eglGetCurrentContext()==EGL_NO_CONTEXT) return 1;
        auto convert=proc<PFNEGLGETNATIVECLIENTBUFFERANDROIDPROC>("eglGetNativeClientBufferANDROID");
        auto create=proc<PFNEGLCREATEIMAGEKHRPROC>("eglCreateImageKHR");
        auto bind=proc<PFNGLEGLIMAGETARGETTEXTURE2DOESPROC>("glEGLImageTargetTexture2DOES");
        const char *ext=eglQueryString(d,EGL_EXTENSIONS);
        if (!ext || !std::strstr(ext,"EGL_ANDROID_native_fence_sync") ||
            !convert || !create || !destroy || !bind || !createSync || !duplicate || !destroySync) return 2;
        AHardwareBuffer_Desc desc{};
        desc.width=127; desc.height=65; desc.layers=1;
        desc.format=AHARDWAREBUFFER_FORMAT_R8G8B8A8_UNORM;
        desc.usage=AHARDWAREBUFFER_USAGE_GPU_COLOR_OUTPUT | AHARDWAREBUFFER_USAGE_GPU_SAMPLED_IMAGE |
                   AHARDWAREBUFFER_USAGE_CPU_READ_OFTEN;
        if (!AHardwareBuffer_isSupported(&desc) || AHardwareBuffer_allocate(&desc,&buffer)) return 3;
        AHardwareBuffer_describe(buffer,&desc);
        if (desc.width!=127 || desc.height!=65 || desc.stride<127) return 4;
        EGLClientBuffer client=convert(buffer);
        if (!client) return 5;
        image=create(d,EGL_NO_CONTEXT,EGL_NATIVE_BUFFER_ANDROID,client,nullptr);
        if (image==EGL_NO_IMAGE_KHR) return 6;
        glGenTextures(1,&texture);
        glBindTexture(GL_TEXTURE_2D,texture);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_NEAREST);
        bind(GL_TEXTURE_2D,image);
        glGenFramebuffers(1,&fbo);
        glBindFramebuffer(GL_FRAMEBUFFER,fbo);
        glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,texture,0);
        if (glCheckFramebufferStatus(GL_FRAMEBUFFER)!=GL_FRAMEBUFFER_COMPLETE ||
            glGetError()!=GL_NO_ERROR) return 7;
        for (unsigned frame=0;frame<12;frame++) {
            unsigned c=frame%3;
            glClearColor(c==0,c==1,c==2,1);
            glClear(GL_COLOR_BUFFER_BIT);
            glEnable(GL_SCISSOR_TEST);
            glScissor(0,0,31+frame,65);
            glClearColor(0,0,0,1);
            glClear(GL_COLOR_BUFFER_BIT);
            glDisable(GL_SCISSOR_TEST);
            if (glGetError()!=GL_NO_ERROR) return 8;
            EGLSyncKHR sync=createSync(d,EGL_SYNC_NATIVE_FENCE_ANDROID,nullptr);
            if (sync==EGL_NO_SYNC_KHR) return 9;
            glFlush();
            int fd=duplicate(d,sync);
            destroySync(d,sync);
            if (fd<0) return 10;
            pollfd event{fd,POLLIN,0};
            bool ready=poll(&event,1,3000)==1 && (event.revents&POLLIN) &&
                       !(event.revents&(POLLERR|POLLNVAL|POLLHUP));
            close(fd);
            if (!ready) return 11;
            void *addr=nullptr;
            if (AHardwareBuffer_lock(buffer,AHARDWAREBUFFER_USAGE_CPU_READ_OFTEN,-1,nullptr,&addr)) return 12;
            bool valid=addr!=nullptr;
            const auto *pixels=static_cast<const uint8_t*>(addr);
            for (unsigned y=0;valid && y<desc.height;y++)
                for (unsigned x=0;valid && x<desc.width;x++)
                    for (unsigned k=0;k<4;k++)
                        if (pixels[(y*desc.stride+x)*4+k]!=(k==3 || (k==c && x>=31+frame)?255:0))
                            valid=false;
            if (AHardwareBuffer_unlock(buffer,nullptr)) return 13;
            if (!valid) return 14;
        }
        return 0;
    }
};
}
extern "C" JNIEXPORT jint JNICALL Java_org_flame_gpu_GpuCheck_runBuffer(JNIEnv*,jclass) {
    BufferTest test;
    return test.run();
}
