// SPDX-License-Identifier: Apache-2.0
package org.flame.gpu;

import android.app.Activity;
import android.opengl.GLES20;
import android.opengl.GLSurfaceView;
import android.os.Bundle;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import javax.microedition.khronos.egl.EGLConfig;
import javax.microedition.khronos.opengles.GL10;

public final class FrameActivity extends Activity implements GLSurfaceView.Renderer {
    GLSurfaceView surface;
    private volatile int requested;
    private volatile String failure;
    volatile String renderer;
    private volatile CountDownLatch pending;
    private int program, color;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        surface = new GLSurfaceView(this);
        surface.setEGLContextClientVersion(3);
        surface.setEGLConfigChooser(8,8,8,8,0,0);
        surface.setRenderer(this);
        surface.setRenderMode(GLSurfaceView.RENDERMODE_WHEN_DIRTY);
        setContentView(surface);
    }
    @Override protected void onPause() { surface.onPause(); super.onPause(); }
    @Override protected void onResume() { super.onResume(); surface.onResume(); }

    private int compile(int type, String source) {
        int shader = GLES20.glCreateShader(type);
        GLES20.glShaderSource(shader,source);
        GLES20.glCompileShader(shader);
        int[] ok = new int[1];
        GLES20.glGetShaderiv(shader,GLES20.GL_COMPILE_STATUS,ok,0);
        if (ok[0] == 0) failure = "shader compile";
        return shader;
    }
    @Override public void onSurfaceCreated(GL10 gl, EGLConfig config) {
        renderer = GLES20.glGetString(GLES20.GL_RENDERER);
        int vs = compile(GLES20.GL_VERTEX_SHADER,
            "#version 300 es\nvoid main(){vec2 p[3]=vec2[3](vec2(-.8,-.8),vec2(.8,-.8),vec2(0.,.8));gl_Position=vec4(p[gl_VertexID],0.,1.);}");
        int fs = compile(GLES20.GL_FRAGMENT_SHADER,
            "#version 300 es\nprecision mediump float;uniform vec3 rgb;out vec4 c;void main(){c=vec4(rgb,1.);}");
        program=GLES20.glCreateProgram();
        GLES20.glAttachShader(program,vs);
        GLES20.glAttachShader(program,fs);
        GLES20.glLinkProgram(program);
        int[] ok = new int[1];
        GLES20.glGetProgramiv(program,GLES20.GL_LINK_STATUS,ok,0);
        color=GLES20.glGetUniformLocation(program,"rgb");
        if (ok[0]==0 || color<0) failure="shader link";
        GLES20.glDeleteShader(vs);
        GLES20.glDeleteShader(fs);
    }
    @Override public void onSurfaceChanged(GL10 gl,int w,int h) { GLES20.glViewport(0,0,w,h); }
    @Override public void onDrawFrame(GL10 gl) {
        CountDownLatch latch=pending;
        int n=requested;
        GLES20.glClearColor(0,0,0,1);
        GLES20.glClear(GLES20.GL_COLOR_BUFFER_BIT);
        GLES20.glUseProgram(program);
        GLES20.glUniform3f(color,n==0?1:0,n==1?1:0,n==2?1:0);
        GLES20.glDrawArrays(GLES20.GL_TRIANGLES,0,3);
        if (GLES20.glGetError()!=GLES20.GL_NO_ERROR) failure="GLES draw";
        if (latch!=null) latch.countDown();
    }
    void draw(int n) throws Exception {
        requested=n;
        CountDownLatch latch=new CountDownLatch(1);
        pending=latch;
        surface.requestRender();
        if (!latch.await(5,TimeUnit.SECONDS)) throw new Exception("GLES timeout");
        if (failure!=null) throw new Exception(failure);
    }
}
