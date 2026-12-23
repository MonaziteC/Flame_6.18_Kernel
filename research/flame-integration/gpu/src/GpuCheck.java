// SPDX-License-Identifier: Apache-2.0
package org.flame.gpu;

import android.app.Instrumentation;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.PixelCopy;
import java.util.Locale;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.TimeUnit;

public final class GpuCheck extends Instrumentation {
    private static native int runVulkan();
    private static native int runBuffer();
    private int bufferStatus(FrameActivity a) throws Exception {
        ArrayBlockingQueue<Integer> result=new ArrayBlockingQueue<>(1);
        a.surface.queueEvent(()->{
            try { result.offer(runBuffer()); }
            catch (LinkageError e) { result.offer(-2); }
        });
        Integer code=result.poll(45,TimeUnit.SECONDS);
        return code==null ? -1 : code;
    }
    @Override public void onCreate(Bundle args) { super.onCreate(args); start(); }
    private static boolean color(int got, int expected) {
        return Math.abs(Color.red(got)-Color.red(expected))<20 &&
            Math.abs(Color.green(got)-Color.green(expected))<20 &&
            Math.abs(Color.blue(got)-Color.blue(expected))<20;
    }
    private void check(FrameActivity a) throws Exception {
        Handler main=new Handler(Looper.getMainLooper());
        Bitmap pixels=Bitmap.createBitmap(64,64,Bitmap.Config.ARGB_8888);
        int[] colors={Color.RED,Color.GREEN,Color.BLUE};
        for (int frame=0;frame<12;frame++) {
            int n=(frame+1)%3;
            a.draw(n);
            String driver=String.valueOf(a.renderer).toLowerCase(Locale.ROOT);
            if (!driver.contains("640") || !(driver.contains("adreno") || driver.contains("fd640")))
                throw new Exception("unexpected GLES device");
            boolean valid=false;
            for (int retry=0;retry<20 && !valid;retry++) {
                ArrayBlockingQueue<Integer> done=new ArrayBlockingQueue<>(1);
                PixelCopy.request(a.surface,pixels,done::offer,main);
                Integer result=done.poll(1,TimeUnit.SECONDS);
                if (result==null) throw new Exception("PixelCopy timeout");
                valid=result==PixelCopy.SUCCESS && color(pixels.getPixel(32,32),colors[n])
                    && color(pixels.getPixel(2,2),Color.BLACK);
                if (!valid) SystemClock.sleep(25);
            }
            if (!valid) throw new Exception("wrong pixels at frame "+frame);
        }
    }
    @Override public void onStart() {
        Bundle report=new Bundle();
        boolean vk=false,gl=false,ahb=false;
        try {
            System.loadLibrary("flame_vk_check");
            int code=runVulkan();
            vk=code==0;
            report.putInt("vk_status",code);
        } catch (LinkageError e) { report.putString("vk_error",e.getClass().getSimpleName()); }
        FrameActivity a=null;
        try {
            a=(FrameActivity)startActivitySync(new Intent(getTargetContext(),FrameActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            waitForIdleSync();
            check(a);
            gl=true;
            report.putString("gles_renderer",a.renderer);
            int code=bufferStatus(a);
            report.putInt("ahb_status",code);
            ahb=code==0;
        } catch(Exception e) { report.putString("gles_error",e.toString()); }
        finally { if(a!=null) runOnMainSync(a::finish); }
        report.putInt("gles_verified_frames",gl?12:0);
        finish(gl&&vk&&ahb? -1:0,report);
    }
}
