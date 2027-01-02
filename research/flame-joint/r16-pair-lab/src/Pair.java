package org.flame.r16.pair;
import android.app.Activity;
import android.graphics.*;
import android.hardware.camera2.*;
import android.hardware.camera2.params.StreamConfigurationMap;
import android.media.*;
import android.os.*;
import android.util.*;
import android.widget.TextView;
import java.nio.ByteBuffer;
import java.util.*;

public final class Pair extends Activity {
    private final Handler h=new Handler(Looper.getMainLooper());
    private final Match match=new Match();
    private TextView out;
    private CameraDevice device;
    private CameraCaptureSession session;
    private ImageReader y,j;
    private boolean done,requested,started;
    private Size size;
    private int stillW,stillH;
    private long stillFrame;
    private void say(String s){out.append("\n"+s);Log.i("FlamePair",s);}
    private void stop(String reason){
        if(done)return;
        done=true;
        say(reason);
        if(session!=null)session.close();
        if(device!=null)device.close();
        if(y!=null)y.close();
        if(j!=null)j.close();
    }
    @Override protected void onPause(){if(started)stop("STOP activity paused");super.onPause();}
    @Override protected void onCreate(Bundle b){
        super.onCreate(b);
        out=new TextView(this);out.setPadding(36,120,36,50);out.setTextSize(16);
        setContentView(out);
        say("R16  ·  后摄同帧验证\n点此采集 YUV 和 JPEG。仅记录尺寸、时间和能力，不保存照片。");
        out.setOnClickListener(v->{
            if(started||done)return;
            if(checkSelfPermission("android.permission.CAMERA")!=0)
                requestPermissions(new String[]{"android.permission.CAMERA"},1);
            else start();
        });
    }
    @Override public void onRequestPermissionsResult(int code,String[] names,int[] r){
        if(code==1&&r.length==1&&r[0]==0)start();else stop("STOP camera permission");
    }
    private void capabilities(StreamConfigurationMap map,String mime){
        for(MediaCodecInfo c:new MediaCodecList(MediaCodecList.REGULAR_CODECS).getCodecInfos()){
            if(!c.isEncoder()||!c.isHardwareAccelerated()||c.isSoftwareOnly()||
                    !Arrays.asList(c.getSupportedTypes()).contains(mime))continue;
            MediaCodecInfo.VideoCapabilities vc=c.getCapabilitiesForType(mime).getVideoCapabilities();
            int total=0,ok=0;
            Size[] sizes=map.getOutputSizes(SurfaceTexture.class);
            if(sizes!=null)for(Size s:sizes){
                total++;
                if(vc.isSizeSupported(s.getWidth(),s.getHeight()))ok++;
            }
            say(mime+" "+c.getName()+" preview="+ok+"/"+total+
                " 480p30="+vc.areSizeAndRateSupported(640,480,30)+
                " 720p30="+vc.areSizeAndRateSupported(1280,720,30));
            return;
        }
        say(mime+" no public HW encoder");
    }
    private void start(){
        if(done||started)return;
        started=true;
        h.postDelayed(()->stop("STOP timeout yuv="+match.count()),20000);
        try{
            CameraManager m=getSystemService(CameraManager.class);
            for(String id:m.getCameraIdList()){
                CameraCharacteristics c=m.getCameraCharacteristics(id);
                if(!Integer.valueOf(CameraCharacteristics.LENS_FACING_BACK).equals(c.get(CameraCharacteristics.LENS_FACING)))continue;
                StreamConfigurationMap map=c.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
                if(map==null)continue;
                List<Size> ys=Arrays.asList(map.getOutputSizes(ImageFormat.YUV_420_888));
                List<Size> js=Arrays.asList(map.getOutputSizes(ImageFormat.JPEG));
                for(Size s:new Size[]{new Size(640,480),new Size(1280,720)})
                    if(ys.contains(s)&&js.contains(s)){size=s;break;}
                if(size==null)continue;
                say("camera="+id+" YUV+JPEG "+size);
                for(String mime:new String[]{"video/avc","video/hevc"})
                    try{capabilities(map,mime);}catch(Exception e){say(mime+" UNKNOWN "+e);}
                y=ImageReader.newInstance(size.getWidth(),size.getHeight(),ImageFormat.YUV_420_888,4);
                j=ImageReader.newInstance(size.getWidth(),size.getHeight(),ImageFormat.JPEG,2);
                y.setOnImageAvailableListener(this::read,h);
                j.setOnImageAvailableListener(this::read,h);
                m.openCamera(id,new CameraDevice.StateCallback(){
                    public void onDisconnected(CameraDevice d){d.close();stop("STOP disconnected");}
                    public void onError(CameraDevice d,int n){d.close();stop("STOP error "+n);}
                    public void onOpened(CameraDevice d){
                        if(done){d.close();return;}
                        device=d;
                        try{d.createCaptureSession(Arrays.asList(y.getSurface(),j.getSurface()),configured,h);}
                        catch(Exception e){stop("STOP open "+e);}
                    }
                },h);
                return;
            }
            stop("STOP no common rear YUV/JPEG tuple");
        }catch(Exception e){stop("STOP setup "+e);}
    }
    private final CameraCaptureSession.StateCallback configured=new CameraCaptureSession.StateCallback(){
        public void onConfigureFailed(CameraCaptureSession s){s.close();stop("STOP configure");}
        public void onConfigured(CameraCaptureSession s){
            if(done){s.close();return;}
            session=s;
            try{
                CaptureRequest.Builder b=device.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW);
                b.addTarget(y.getSurface());s.setRepeatingRequest(b.build(),callback,h);
            }catch(Exception e){stop("STOP preview "+e);}
        }
    };
    private final CameraCaptureSession.CaptureCallback callback=new CameraCaptureSession.CaptureCallback(){
        public void onCaptureFailed(CameraCaptureSession s,CaptureRequest r,CaptureFailure f){
            stop("STOP capture "+f.getReason());
        }
        public void onCaptureCompleted(CameraCaptureSession s,CaptureRequest r,TotalCaptureResult t){
            if(done||!"pair".equals(r.getTag()))return;
            try{
                stillFrame=t.getFrameNumber();match.result(t.get(CaptureResult.SENSOR_TIMESTAMP));check();
            }catch(Exception e){stop("STOP result "+e);}
        }
    };
    private void check(){
        if(match.matched())stop("PASS YUV+JPEG only  frame="+stillFrame+" yuv="+match.count()+" jpeg="+stillW+"x"+stillH);
    }
    private void read(ImageReader reader){
        if(done)return;
        try(Image im=reader.acquireNextImage()){
            if(im==null)return;
            Image.Plane[] p=im.getPlanes();
            if(reader==j){
                ByteBuffer b=p[0].getBuffer();
                byte[] data=new byte[b.remaining()];b.get(data);
                if(data.length<4||data[0]!=-1||data[1]!=-40||data[data.length-2]!=-1||data[data.length-1]!=-39)
                    throw new Exception("JPEG markers");
                Bitmap bmp=BitmapFactory.decodeByteArray(data,0,data.length);
                if(bmp==null)throw new Exception("JPEG decode");
                stillW=bmp.getWidth();stillH=bmp.getHeight();bmp.recycle();
                if(stillW!=size.getWidth()||stillH!=size.getHeight())throw new Exception("JPEG dimensions");
                match.jpeg(im.getTimestamp());
            }else{
                if(p.length!=3||im.getWidth()!=size.getWidth()||im.getHeight()!=size.getHeight())throw new Exception("YUV layout");
                for(int k=0;k<3;k++){
                    int w=im.getWidth()/(k==0?1:2),height=im.getHeight()/(k==0?1:2);
                    int row=p[k].getRowStride(),step=p[k].getPixelStride();
                    ByteBuffer b=p[k].getBuffer().slice();
                    long span=(w-1L)*step+1;
                    if(step<1||row<span||(height-1L)*row+span>b.remaining())throw new Exception("YUV extent");
                    if(k==0){
                        int min=255,max=0;
                        for(int a=0;a<height;a+=8)for(int x=0;x<w;x+=8){
                            int v=b.get(a*row+x*step)&255;min=Math.min(min,v);max=Math.max(max,v);
                        }
                        if(max-min<3){if(requested)throw new Exception("flat Y");return;}
                    }
                }
                match.frame(im.getTimestamp());
                if(!requested&&match.count()>=12){
                    requested=true;
                    CaptureRequest.Builder b=device.createCaptureRequest(CameraDevice.TEMPLATE_STILL_CAPTURE);
                    b.setTag("pair");b.addTarget(y.getSurface());b.addTarget(j.getSurface());
                    session.capture(b.build(),callback,h);
                }
            }
            check();
        }catch(Exception e){stop("STOP image "+e);}
    }
}
