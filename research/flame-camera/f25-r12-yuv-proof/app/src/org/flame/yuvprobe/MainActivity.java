// SPDX-License-Identifier: Apache-2.0
package org.flame.yuvprobe;

import android.Manifest;
import android.app.Activity;
import android.content.pm.PackageManager;
import android.graphics.ImageFormat;
import android.graphics.Rect;
import android.graphics.SurfaceTexture;
import android.hardware.camera2.*;
import android.hardware.camera2.params.OutputConfiguration;
import android.hardware.camera2.params.SessionConfiguration;
import android.hardware.camera2.params.StreamConfigurationMap;
import android.media.Image;
import android.media.ImageReader;
import android.media.MediaCodecInfo;
import android.media.MediaCodecList;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.Looper;
import android.os.SystemClock;
import android.system.Os;
import android.util.Log;
import android.util.Size;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.util.*;
import java.util.concurrent.Executor;
import java.util.concurrent.atomic.AtomicBoolean;

/** Foreground explicit, normal CAMERA permission only. No storage, network,
 * codec creation, synthetic frames, RAW enablement, or app/service changes. */
public final class MainActivity extends Activity {
    private static final String TAG="FlameYuvProof";
    private static final String EXPECTED_KERNEL="6.18.39-4k-g3dd93d5f1d92-dirty-f25-r12-ssc-venus";
    private static final int REQ=41;
    private final Handler main=new Handler(Looper.getMainLooper());
    private Button button;
    private TextView status;
    private Run active;
    private boolean requested=false,destroyed=false;

    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        LinearLayout root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);
        int p=(int)(16*getResources().getDisplayMetrics().density);root.setPadding(p,p,p,p);
        TextView instruction=new TextView(this);
        instruction.setText("Close Google Camera and all video clients. Aim at a textured, well-lit non-private object. Tap once, hold the phone and slowly change the view until the result. No photos or recordings are saved.");
        root.addView(instruction);
        button=new Button(this);button.setText("Read codec list and test real YUV preview");root.addView(button);
        status=new TextView(this);status.setTextIsSelectable(true);ScrollView scroll=new ScrollView(this);
        scroll.addView(status);root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        setContentView(root);
        button.setOnClickListener(v->startRequested());
    }
    private void startRequested(){
        if(active!=null||requested||destroyed)return;
        if(!"flame".equals(Build.DEVICE)||!EXPECTED_KERNEL.equals(Os.uname().release)){
            report("REFUSED device="+Build.DEVICE+" kernel="+Os.uname().release+" (exact R12 expected)");
            return;
        }
        if(checkSelfPermission(Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED){
            requested=true;requestPermissions(new String[]{Manifest.permission.CAMERA},REQ);return;
        }
        begin();
    }
    @Override public void onRequestPermissionsResult(int request,String[] permissions,int[] grants){
        super.onRequestPermissionsResult(request,permissions,grants);
        if(request!=REQ)return;
        requested=false;
        if(grants.length==1&&grants[0]==PackageManager.PERMISSION_GRANTED&&!destroyed&&!isFinishing())
            begin();
        else report("REFUSED CAMERA permission");
    }
    private void begin(){
        if(active!=null||destroyed||isFinishing())return;
        status.setText("");button.setEnabled(false);active=new Run();active.start();
    }
    @Override protected void onPause(){
        super.onPause();
        if(active!=null)active.cancel("activity_paused");
    }
    @Override protected void onDestroy(){
        destroyed=true;
        if(active!=null)active.cancel("activity_destroyed");
        super.onDestroy();
    }
    private void report(String line){
        Log.i(TAG,line);
        main.post(()->{if(!destroyed){
            if(status.length()<30000){status.append(line);status.append("\n");}
        }});
    }
    private void finished(Run r){
        main.post(()->{if(active==r){active=null;if(!destroyed)button.setText("Test ended; close this app");}});
    }
    private static boolean contains(int[] values,int value){
        if(values==null)return false;for(int v:values)if(v==value)return true;return false;
    }
    private static String fmt(Size[] sz){
        if(sz==null)return "null";
        StringBuilder s=new StringBuilder();
        for(int i=0;i<Math.min(sz.length,96);i++){
            if(i>0)s.append(',');s.append(sz[i].getWidth()).append('x').append(sz[i].getHeight());
        }
        if(sz.length>96)s.append(",TRUNCATED");return s.toString();
    }
    private static boolean has(Size[] sz,Size wanted){
        if(sz==null)return false;for(Size s:sz)if(s.equals(wanted))return true;return false;
    }
    private static Size choose(Size[] ys){
        if(ys==null||ys.length>96)return null;
        for(Size preferred:new Size[]{new Size(1024,768),new Size(640,480)})
            if(has(ys,preferred))return preferred;
        Size best=null;
        for(Size s:ys){int w=s.getWidth(),h=s.getHeight();
            if(w<320||h<240||w>1280||h>960||(w&1)!=0||(h&1)!=0)continue;
            if(best==null||(long)w*h>(long)best.getWidth()*best.getHeight())best=s;
        }return best;
    }
    private static <T> boolean present(CameraCharacteristics c,CameraCharacteristics.Key<T> key){
        return c.get(key)!=null;
    }
    private static boolean hasKey(CameraCharacteristics c,String name){
        for(CameraCharacteristics.Key<?> key:c.getKeys())if(name.equals(key.getName()))return true;
        return false;
    }

    private final class Run {
        final HandlerThread thread=new HandlerThread("FlameCamera2Proof");
        final AtomicBoolean cancelled=new AtomicBoolean(false),terminal=new AtomicBoolean(false);
        final YuvProof.Evidence evidence=new YuvProof.Evidence();
        Handler worker;Executor callbackExecutor;
        ImageReader reader;CameraDevice camera;CameraCaptureSession session;
        boolean pendingOpen,closing,framePass;
        volatile boolean cleanupDone;
        final AtomicBoolean cleanupTimedOut=new AtomicBoolean(false);
        String proofLine;
        long startNs;Size selected;
        int captureStarted,captureFailed;
        final Runnable overallDeadline=()->cancel("overall_deadline");
        final Runnable cleanupDeadline=()->{if(!cleanupDone){
            cleanupTimedOut.set(true);
            report("YUV_CLEANUP_UNPROVEN device close callback not observed; no retry or PASS");
        }};

        void start(){
            thread.start();worker=new Handler(thread.getLooper());
            callbackExecutor=r->{if(!worker.post(r))Log.w(TAG,"late callback after device closed");};
            startNs=SystemClock.elapsedRealtimeNanos();
            main.postDelayed(overallDeadline,18000);
            worker.post(this::inspect);
        }
        void cancel(String why){
            cancelled.set(true);
            if(terminal.compareAndSet(false,true))
                report("YUV_PROOF_UNPROVEN reason="+why+" (no pass inferred)");
            if(worker!=null)worker.post(this::closeAll);
        }
        boolean done(){return cancelled.get()||terminal.get();}
        private void finish(boolean pass,String why){
            if(terminal.compareAndSet(false,true)){
                framePass=pass;
                proofLine=" reason="+why+" matched="+evidence.matched+" textured="+evidence.textured+
                    " span_ms="+evidence.spanNs()/1_000_000+" scene_changed="+evidence.sceneChanged+
                    " capture_started="+captureStarted+" capture_failed="+captureFailed+
                    " framework_timestamp_matching_only=true physical_SOE_unproven=true";
                if(pass)report("YUV_REAL_FRAME_EVIDENCE_PASS"+proofLine+" cleanup=pending");
                else report("YUV_PROOF_UNPROVEN"+proofLine);
            }
            cancelled.set(true);closeAll();
        }
        private void closeAll(){
            if(closing)return;closing=true;
            main.removeCallbacks(overallDeadline);
            main.postDelayed(cleanupDeadline,4000);
            if(session!=null){try{session.stopRepeating();}catch(Exception ignored){}session.close();session=null;}
            // Keep ImageReader's Surface valid until the actual device close callback.
            if(camera!=null){CameraDevice c=camera;camera=null;c.close();return;}
            if(pendingOpen)return; // callback must close any late CameraDevice first.
            stopThread();
        }
        private void stopThread(){
            if(cleanupDone)return;cleanupDone=true;
            main.removeCallbacks(cleanupDeadline);
            if(reader!=null){reader.close();reader=null;}
            report("YUV_CLEANUP_COMPLETE");
            if(framePass&&!cleanupTimedOut.get())report("YUV_PROOF_PASS"+proofLine+" cleanup=complete");
            else if(framePass)report("YUV_PROOF_UNPROVEN cleanup_late=true");
            worker.postDelayed(()->{thread.quitSafely();finished(this);},200);
        }
        private void inspect(){
            if(done()){closeAll();return;}
            try {
                report("BEGIN device="+Build.DEVICE+" kernel="+Os.uname().release+
                    " elapsed_ns="+startNs+" no_codec_create=true no_raw_advertise=true");
                CameraManager cm=getSystemService(CameraManager.class);
                if(cm==null)throw new IllegalStateException("no CameraManager");
                String[] ids=cm.getCameraIdList();report("CAMERA_IDS "+Arrays.toString(ids));
                if(!Arrays.asList(ids).contains("0"))throw new IllegalStateException("known rear camera0 missing");
                CameraCharacteristics c=cm.getCameraCharacteristics("0");
                if(!Objects.equals(c.get(CameraCharacteristics.LENS_FACING),CameraCharacteristics.LENS_FACING_BACK))
                    throw new IllegalStateException("camera0 not rear");
                StreamConfigurationMap map=c.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
                if(map==null)throw new IllegalStateException("no stream map");
                Size[] texture=map.getOutputSizes(SurfaceTexture.class),priv=map.getOutputSizes(ImageFormat.PRIVATE);
                Size[] yuv=map.getOutputSizes(ImageFormat.YUV_420_888);
                Size[] raw=null;
                try{raw=map.getOutputSizes(ImageFormat.RAW_SENSOR);}
                catch(IllegalArgumentException e){report("CAMERA0 RAW_SENSOR absent");}
                int[] capabilities=c.get(CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES);
                report("CAMERA0 level="+c.get(CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL)+
                    " capabilities="+Arrays.toString(capabilities)+" raw_cap="+
                    contains(capabilities,CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES_RAW)+
                    " max_raw="+c.get(CameraCharacteristics.REQUEST_MAX_NUM_OUTPUT_RAW)+
                    " pixel_array="+c.get(CameraCharacteristics.SENSOR_INFO_PIXEL_ARRAY_SIZE)+
                    " active_array="+c.get(CameraCharacteristics.SENSOR_INFO_ACTIVE_ARRAY_SIZE)+
                    " timestamp_source="+c.get(CameraCharacteristics.SENSOR_INFO_TIMESTAMP_SOURCE));
                report("CAMERA0 SurfaceTexture="+fmt(texture));
                report("CAMERA0 PRIVATE="+fmt(priv));
                report("CAMERA0 YUV="+fmt(yuv));
                report("CAMERA0 RAW_SENSOR="+fmt(raw));
                try{report("CAMERA0 genuine_raw_metadata_presence cfa="+present(c,CameraCharacteristics.SENSOR_INFO_COLOR_FILTER_ARRANGEMENT)+
                    " white="+present(c,CameraCharacteristics.SENSOR_INFO_WHITE_LEVEL)+
                    " black="+present(c,CameraCharacteristics.SENSOR_BLACK_LEVEL_PATTERN)+
                    " illuminant1="+present(c,CameraCharacteristics.SENSOR_REFERENCE_ILLUMINANT1)+
                    " illuminant2="+present(c,CameraCharacteristics.SENSOR_REFERENCE_ILLUMINANT2)+
                    " calibration1="+present(c,CameraCharacteristics.SENSOR_CALIBRATION_TRANSFORM1)+
                    " calibration2="+present(c,CameraCharacteristics.SENSOR_CALIBRATION_TRANSFORM2)+
                    " color1="+present(c,CameraCharacteristics.SENSOR_COLOR_TRANSFORM1)+
                    " color2="+present(c,CameraCharacteristics.SENSOR_COLOR_TRANSFORM2)+
                    " forward1="+present(c,CameraCharacteristics.SENSOR_FORWARD_MATRIX1)+
                    " forward2="+present(c,CameraCharacteristics.SENSOR_FORWARD_MATRIX2)+
                    " shading_size_public_key="+hasKey(c,"android.lens.info.shadingMapSize"));}
                catch(RuntimeException e){report("RAW_METADATA_PRESENCE_UNPROVEN "+e.getClass().getSimpleName());}
                queryCodec(texture,priv);
                if(done()){closeAll();return;}
                selected=choose(yuv);
                if(selected==null){finish(false,"no_honest_bounded_YUV_size");return;}
                report("CAMERA_OPEN requested=0 YUV="+selected+" crop_required=full");
                reader=ImageReader.newInstance(selected.getWidth(),selected.getHeight(),ImageFormat.YUV_420_888,4);
                reader.setOnImageAvailableListener(this::image,worker);
                pendingOpen=true;
                // The normal runtime permission is the only permission used.
                cm.openCamera("0",callbackExecutor,deviceCallback);
            }catch(Exception e){
                pendingOpen=false;report("QUERY_OR_OPEN_ERROR "+e.getClass().getSimpleName()+":"+e.getMessage());
                finish(false,"query_or_open_exception");
            }
        }
        private void queryCodec(Size[] texture,Size[] priv){
            // Exact GCam rule: first advertised matching hardware ENCODER, not a decoder, REGULAR list order.
            try{
                MediaCodecInfo[] codecs=new MediaCodecList(MediaCodecList.REGULAR_CODECS).getCodecInfos();
                if(codecs.length>256){report("CODEC_LIST_UNPROVEN excessive_count="+codecs.length);return;}
                LinkedHashSet<Size> actual=new LinkedHashSet<>();
                for(Size[] a:new Size[][]{texture,priv})if(a!=null)Collections.addAll(actual,a);
                if(actual.size()>96){report("CODEC_SIZE_MATRIX_UNPROVEN excessive_count="+actual.size());return;}
                for(String mime:new String[]{"video/hevc","video/avc"}){
                    MediaCodecInfo first=null;int index=-1;
                    for(int i=0;i<codecs.length;i++){
                        MediaCodecInfo entry=codecs[i];
                        if(entry.isEncoder()&&entry.isHardwareAccelerated()&&Arrays.asList(entry.getSupportedTypes()).contains(mime)){
                            report("CODEC_HW_MATCH mime="+mime+" regular_index="+i+" name="+entry.getName());
                            if(first==null){first=entry;index=i;}
                        }
                    }
                    if(first==null){report("CODEC_FIRST_HW mime="+mime+" NONE (GCam skips this filter)");continue;}
                    MediaCodecInfo.CodecCapabilities caps=first.getCapabilitiesForType(mime);
                    StringBuilder profiles=new StringBuilder();
                    for(int i=0;i<Math.min(caps.profileLevels.length,64);i++){
                        if(i>0)profiles.append(',');
                        profiles.append(caps.profileLevels[i].profile).append('/').append(caps.profileLevels[i].level);
                    }
                    report("CODEC_FIRST_HW mime="+mime+" regular_index="+index+" name="+first.getName()+
                        " profile_levels_count="+caps.profileLevels.length+" levels="+profiles);
                    MediaCodecInfo.VideoCapabilities vc=caps.getVideoCapabilities();
                    if(vc==null){report("CODEC_VIDEO_CAPS missing mime="+mime);continue;}
                    report("CODEC_VIDEO_CAPS mime="+mime+" widths="+vc.getSupportedWidths()+" heights="+
                        vc.getSupportedHeights()+" rates="+vc.getSupportedFrameRates()+" bitrate="+vc.getBitrateRange()+
                        " alignment="+vc.getWidthAlignment()+"x"+vc.getHeightAlignment());
                    int yes=0,unknown=0;
                    for(Size d:actual){
                        if(done())return;
                        try{
                            boolean ok=vc.isSizeSupported(d.getWidth(),d.getHeight());if(ok)yes++;
                            report("CODEC_SIZE mime="+mime+" size="+d+" isSizeSupported="+ok);
                        }catch(RuntimeException e){unknown++;report("CODEC_SIZE mime="+mime+" size="+d+" UNKNOWN "+e.getClass().getSimpleName());}
                    }
                    report("CODEC_MATRIX mime="+mime+" supported="+yes+" actual_sizes="+actual.size()+" unknown="+unknown+
                        " metadata_only=true no_encode_proof=true");
                }
            }catch(Exception e){report("CODEC_QUERY_UNPROVEN "+e.getClass().getSimpleName()+":"+e.getMessage());}
        }
        private final CameraDevice.StateCallback deviceCallback=new CameraDevice.StateCallback(){
            @Override public void onOpened(CameraDevice d){
                pendingOpen=false;
                if(done()){d.close();return;}
                camera=d;
                try {
                    OutputConfiguration output=new OutputConfiguration(reader.getSurface());
                    output.setTimestampBase(OutputConfiguration.TIMESTAMP_BASE_SENSOR);
                    d.createCaptureSession(new SessionConfiguration(SessionConfiguration.SESSION_REGULAR,
                        Collections.singletonList(output),callbackExecutor,sessionCallback));
                }catch(Exception e){report("SESSION_CREATE_ERROR "+e.getClass().getSimpleName());finish(false,"session_create_exception");}
            }
            @Override public void onDisconnected(CameraDevice d){
                pendingOpen=false;
                if(closing){d.close();return;}
                if(camera==null)camera=d;
                finish(false,"camera_disconnected");
            }
            @Override public void onError(CameraDevice d,int e){
                pendingOpen=false;report("CAMERA_ERROR code="+e);
                if(closing){d.close();return;}
                if(camera==null)camera=d;
                finish(false,"camera_error");
            }
            @Override public void onClosed(CameraDevice d){
                if(!closing){pendingOpen=false;camera=null;finish(false,"unexpected_device_close");}
                else stopThread();
            }
        };
        private final CameraCaptureSession.StateCallback sessionCallback=new CameraCaptureSession.StateCallback(){
            @Override public void onConfigured(CameraCaptureSession s){
                if(done()||camera==null){s.close();return;}
                session=s;
                try{
                    CaptureRequest.Builder b=camera.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW);
                    b.addTarget(reader.getSurface());
                    s.setRepeatingRequest(b.build(),captureCallback,worker);
                    report("STREAM_STARTED requested="+selected+" format=YUV_420_888 only");
                    worker.postDelayed(()->{if(!done())finish(false,"finite_stream_window_no_proof");},8500);
                }catch(Exception e){report("STREAM_ERROR "+e.getClass().getSimpleName());finish(false,"repeating_request_exception");}
            }
            @Override public void onConfigureFailed(CameraCaptureSession s){s.close();finish(false,"configure_failed");}
        };
        private final CameraCaptureSession.CaptureCallback captureCallback=new CameraCaptureSession.CaptureCallback(){
            @Override public void onCaptureStarted(CameraCaptureSession s,CaptureRequest r,long timestamp,long number){
                if(!done())captureStarted++;
            }
            @Override public void onCaptureCompleted(CameraCaptureSession s,CaptureRequest r,TotalCaptureResult result){
                if(done())return;
                Long ts=result.get(CaptureResult.SENSOR_TIMESTAMP);
                if(ts==null){finish(false,"no_result_timestamp");return;}
                evidence.result(ts,result.getFrameNumber());
                evaluate();
            }
            @Override public void onCaptureFailed(CameraCaptureSession s,CaptureRequest r,CaptureFailure f){
                if(!done()){captureFailed++;finish(false,"capture_failed_"+f.getReason());}
            }
        };
        private void image(ImageReader source){
            // Acquire, inspect, close all actual queued images; no saved frame files.
            while(!done()){
                try(Image im=source.acquireNextImage()){
                    if(im==null)return;
                    int w=im.getWidth(),h=im.getHeight();Rect crop=im.getCropRect();
                    if(im.getFormat()!=ImageFormat.YUV_420_888||w!=selected.getWidth()||h!=selected.getHeight()||
                        crop.left!=0||crop.top!=0||crop.right!=w||crop.bottom!=h||(w&1)!=0||(h&1)!=0){
                        finish(false,"unexpected_image_shape_or_crop");return;
                    }
                    Image.Plane[] p=im.getPlanes();
                    if(p.length!=3||p[0].getPixelStride()!=1){finish(false,"unexpected_YUV_planes");return;}
                    YuvProof.Stats y=YuvProof.scan(p[0].getBuffer(),w,h,p[0].getRowStride(),p[0].getPixelStride());
                    YuvProof.Stats u=YuvProof.scan(p[1].getBuffer(),w/2,h/2,p[1].getRowStride(),p[1].getPixelStride());
                    YuvProof.Stats v=YuvProof.scan(p[2].getBuffer(),w/2,h/2,p[2].getRowStride(),p[2].getPixelStride());
                    evidence.image(new YuvProof.Frame(im.getTimestamp(),y,u,v));
                    report("REAL_IMAGE timestamp="+im.getTimestamp()+" y_range="+y.min+".."+y.max+
                        " y_sample_count="+y.n+" u_range="+u.min+".."+u.max+" v_range="+v.min+".."+v.max+
                        " mapped_extents_valid=true sparse_sample=true");
                }catch(Exception e){report("IMAGE_READ_ERROR "+e.getClass().getSimpleName()+":"+e.getMessage());finish(false,"invalid_image");return;}
                // Close the Image before final teardown even when proof passes.
                evaluate();
            }
        }
        private void evaluate(){
            if(evidence.fail){finish(false,"timestamp_pairing_or_bound_failure");return;}
            if(evidence.pass())finish(true,"real_YUV_matched_callback_content_and_stimulus");
        }
    }
}
