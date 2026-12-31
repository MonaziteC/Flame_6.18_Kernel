package org.flame.flow;
import android.app.Activity;
import android.graphics.*;
import android.hardware.*;
import android.hardware.camera2.*;
import android.media.*;
import android.view.*;
import android.os.*;
import android.widget.*;
import java.nio.ByteBuffer;
import java.util.*;
public class Main extends Activity implements SensorEventListener {
 static {System.loadLibrary("flamehd");}
 static native boolean convert(int w,int h,ByteBuffer y,int yr,int ys,ByteBuffer u,int ur,int us,ByteBuffer v,int vr,int vs,int[] pixels,int[] table,int du,int dv);
 int width=1280,orientation,extra=180;
 final HandlerThread pipe=new HandlerThread("YuvPreview");
 Handler worker;
 volatile boolean enhanced=true;
 boolean resumed;
 volatile int rotation;
 volatile int epoch,frames;
 int captures;
 long start;
 SurfaceView view;
 Paint paint=new Paint(Paint.FILTER_BITMAP_FLAG);
 Button size;
 public void dump(String prefix,java.io.FileDescriptor fd,java.io.PrintWriter writer,String[] args){
  writer.println("FlameFlow frames="+frames+" sensorOrientation="+orientation+" rotation="+rotation+" requested="+width+" acc="+ac+" gyro="+gy+" status="+status.getText()+" motion="+motion.getText());
 }
 final Handler ui=new Handler(Looper.getMainLooper());
 SensorManager sm; TextView status,motion; 
 CameraDevice camera; ImageReader reader;
 int ac,gy; long tick;
 String a,g;
 void log(String s){android.util.Log.i("FlameFlow",s);}
 void note(String s){status.setText(s);log(s);}
 TextView label(LinearLayout l){TextView v=new TextView(this);v.setTextSize(17);v.setPadding(20,24,20,24);l.addView(v);return v;}
 public void onCreate(Bundle b){
  super.onCreate(b);log("created");sm=getSystemService(SensorManager.class);
  LinearLayout l=new LinearLayout(this);l.setOrientation(LinearLayout.VERTICAL);l.setPadding(14,48,14,50);
  status=label(l);pipe.start();worker=new Handler(pipe.getLooper());
  view=new SurfaceView(this);l.addView(view,new LinearLayout.LayoutParams(-1,0,1));
  view.getHolder().addCallback(new SurfaceHolder.Callback(){
   public void surfaceCreated(SurfaceHolder h){if(resumed)open();}
   public void surfaceChanged(SurfaceHolder h,int f,int w,int t){}
   public void surfaceDestroyed(SurfaceHolder h){release();}
  });motion=label(l);
  LinearLayout row=new LinearLayout(this);l.addView(row);
  size=new Button(this);size.setText("换 640");size.setOnClickListener(v->{release();width=width==640?1280:640;open();});row.addView(size);
  Button turn=new Button(this);turn.setText("旋转 90°");turn.setOnClickListener(v->{extra=(extra+90)%360;rotation=(orientation+extra)%360;});row.addView(turn);
  Button adj=new Button(this);adj.setText("增强开");adj.setOnClickListener(v->{enhanced=!enhanced;adj.setText(enhanced?"增强开":"增强关");});row.addView(adj);
  Button btn=new Button(this);btn.setText("重开");btn.setOnClickListener(v->{release();open();});row.addView(btn);for(int i=0;i<4;i++){Button k=(Button)row.getChildAt(i);k.setTextSize(13);k.setPadding(1,1,1,1);k.setLayoutParams(new LinearLayout.LayoutParams(0,-2,1));}setContentView(l);
 }
 String sub(int type){try{Sensor s=sm.getDefaultSensor(type);return s==null?"未枚举":sm.registerListener(this,s,50000)?"等待":"注册失败";}catch(Exception e){return e.getClass().getSimpleName();}}
 void show(){motion.setText("加速度计  "+a+"  ×"+ac+"\n陀螺仪      "+g+"  ×"+gy);}
 public void onSensorChanged(SensorEvent e){
  if(e.values.length<3)return;
  String v=String.format(Locale.US,"%.2f  %.2f  %.2f",e.values[0],e.values[1],e.values[2]);
  if(e.sensor.getType()==1){a=v;if(++ac==1)log("ACC_FIRST");}
  else if(e.sensor.getType()==4){g=v;if(++gy==1)log("GYRO_FIRST");}
  if(SystemClock.elapsedRealtime()-tick>250){tick=SystemClock.elapsedRealtime();show();}
 }
 public void onAccuracyChanged(Sensor s,int n){}
 protected void onResume(){super.onResume();resumed=true;ac=gy=0;a=sub(1);g=sub(4);show();log("acc="+a+" gyro="+g);open();}
 void release(){epoch++;if(camera!=null)camera.close();camera=null;if(reader!=null){ImageReader old=reader;reader=null;old.setOnImageAvailableListener(null,null);worker.post(old::close);}}
 protected void onPause(){resumed=false;log("pause frames="+frames+" acc="+ac+" gyro="+gy);sm.unregisterListener(this);release();super.onPause();}
 protected void onDestroy(){pipe.quitSafely();super.onDestroy();}
 void fail(String s){release();note(s);}
 void open(){
  if(!resumed||!view.getHolder().getSurface().isValid()||reader!=null)return;
  frames=0;captures=0;start=0;size.setText(width==640?"换 1280":"换 640");
  if(checkSelfPermission("android.permission.CAMERA")!=0){note("没有相机权限，请运行电脑上的 Start.cmd");return;}
  final int gen=++epoch;
  try{
   CameraManager cm=getSystemService(CameraManager.class);
   note("后摄 0 · 打开中");log(Arrays.toString(cm.getCameraIdList()));
   CameraCharacteristics c=cm.getCameraCharacteristics("0");
   Integer r=c.get(CameraCharacteristics.SENSOR_ORIENTATION);orientation=r==null?90:r;rotation=(orientation+extra)%360;
   android.hardware.camera2.params.StreamConfigurationMap map=c.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
   if(map!=null&&width==1280){
    android.util.Size[] dims=map.getOutputSizes(ImageFormat.YUV_420_888);
    if(dims!=null&&!Arrays.asList(dims).contains(new android.util.Size(1280,960))){width=640;size.setText("换 1280");}
   }
   reader=ImageReader.newInstance(width,width*3/4,ImageFormat.YUV_420_888,3);
   reader.setOnImageAvailableListener(new Renderer(gen),worker);
   try{log("orientation="+orientation+" AF="+Arrays.toString(c.get(CameraCharacteristics.CONTROL_AF_AVAILABLE_MODES))+" minFocus="+c.get(CameraCharacteristics.LENS_INFO_MINIMUM_FOCUS_DISTANCE)+" fps="+Arrays.toString(c.get(CameraCharacteristics.CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES))+" minDuration="+(map==null?0:map.getOutputMinFrameDuration(ImageFormat.YUV_420_888,new android.util.Size(width,width*3/4))));}catch(Exception ex){log("metadata "+ex);}
   cm.openCamera("0",new CameraDevice.StateCallback(){
    public void onDisconnected(CameraDevice d){d.close();if(gen==epoch)fail("相机断开");}
    public void onError(CameraDevice d,int error){d.close();if(gen==epoch)fail("设备错误 "+error);}
    public void onOpened(CameraDevice d){
     if(gen!=epoch){d.close();return;}camera=d;note("已打开 · 配置 YUV");
     try{d.createCaptureSession(Collections.singletonList(reader.getSurface()),new CameraCaptureSession.StateCallback(){
      public void onConfigureFailed(CameraCaptureSession s){if(gen==epoch){if(width==1280){release();width=640;open();}else fail("YUV 配置失败");}}
      public void onConfigured(CameraCaptureSession s){
       if(gen!=epoch){s.close();return;}
       try{CaptureRequest.Builder b=d.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW);b.addTarget(reader.getSurface());
        int[] modes=c.get(CameraCharacteristics.CONTROL_AF_AVAILABLE_MODES);
        if(modes!=null)for(int mode:modes)if(mode==CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_PICTURE)b.set(CaptureRequest.CONTROL_AF_MODE,mode);
        s.setRepeatingRequest(b.build(),new CameraCaptureSession.CaptureCallback(){
         public void onCaptureCompleted(CameraCaptureSession session,CaptureRequest request,TotalCaptureResult result){
          if(gen!=epoch)return;
          long now=SystemClock.elapsedRealtime();if(++captures==1)start=now;
          if(captures==1||captures%15==0)log("n="+captures+" submitted="+frames+" elapsedMs="+(now-start)+" exposureNs="+result.get(CaptureResult.SENSOR_EXPOSURE_TIME)+" frameNs="+result.get(CaptureResult.SENSOR_FRAME_DURATION)+" ISO="+result.get(CaptureResult.SENSOR_SENSITIVITY)+" AF="+result.get(CaptureResult.CONTROL_AF_STATE)+" AE="+result.get(CaptureResult.CONTROL_AE_STATE));
         }
         public void onCaptureFailed(CameraCaptureSession ss,CaptureRequest req,CaptureFailure f){if(gen==epoch&&frames==0)note("请求失败 "+f.getReason());}
        },ui);note("已提交 · 等待首帧");
       }catch(Exception e){fail("提交失败 "+e);}
      }
     },ui);}catch(Exception e){fail("建流失败 "+e);}
    }
   },ui);
   ui.postDelayed(()->{if(gen==epoch)log("summary frames="+frames+" acc="+ac+" gyro="+gy+" status="+status.getText());},6000);
  }catch(Exception e){fail("打开失败 "+e);}
 }

 final class Renderer implements ImageReader.OnImageAvailableListener{
  final int gen;
  Renderer(int n){gen=n;}
  int[] pixels,table=new int[256],hist=new int[256];
  int count,du,dv; Bitmap bmp;
  Matrix matrix=new Matrix(); long begin,work,waiting;
  double low=16,high=235,blue,red;
  // Bounded percentile contrast and neutral-pixel cast correction, smoothed across frames.
  void adjust(Image.Plane[] p,int w,int h){
   boolean on=enhanced;
   if(on&&count%4==0){
    ByteBuffer y=p[0].getBuffer().slice(),u=p[1].getBuffer().slice(),v=p[2].getBuffer().slice();
    Arrays.fill(hist,0);int n=0,neutral=0,su=0,sv=0;
    for(int j=4;j<h;j+=16)for(int i=4;i<w;i+=16){
     int l=y.get(j*p[0].getRowStride()+i*p[0].getPixelStride())&255;
     hist[l]++;n++;
     int b=(u.get((j/2)*p[1].getRowStride()+(i/2)*p[1].getPixelStride())&255)-128;
     int r=(v.get((j/2)*p[2].getRowStride()+(i/2)*p[2].getPixelStride())&255)-128;
     if(l>50&&l<220&&Math.abs(b)<22&&Math.abs(r)<22){su+=b;sv+=r;neutral++;}
    }
    int lo=0,hi=255,cut=n/100;
    while(lo<255&&(cut-=hist[lo])>=0)lo++;
    cut=n/100;while(hi>0&&(cut-=hist[hi])>=0)hi--;
    low+=.24*(Math.max(12,Math.min(33,lo-4))-low);
    high+=.24*(Math.max(201,Math.min(246,hi+5))-high);
    blue+=.2*((neutral>n/6?.6*su/neutral:0)-blue);
    red+=.2*((neutral>n/6?.6*sv/neutral:0)-red);
    if(count%24==0)log("luma1="+lo+" luma99="+hi+" neutral="+neutral+"/"+n+" cast="+blue+","+red);
   }
   du=on?(int)Math.round(blue):0;dv=on?(int)Math.round(red):0;
   for(int i=0;i<256;i++)table[i]=on?(int)((i-low)*65280/(high-low)+128):298*(i-16)+128;
  }
  public void onImageAvailable(ImageReader src){
   if(gen!=epoch)return;
   try{
    long t=System.nanoTime();int w,h;
    try(Image img=src.acquireLatestImage()){
     if(img==null)return;
     w=img.getWidth();h=img.getHeight();
     if(bmp==null||bmp.getWidth()!=w||bmp.getHeight()!=h){
      bmp=Bitmap.createBitmap(w,h,Bitmap.Config.ARGB_8888);pixels=new int[w*h];
     }
     Image.Plane[] p=img.getPlanes();adjust(p,w,h);
     if(!convert(w,h,p[0].getBuffer().slice(),p[0].getRowStride(),p[0].getPixelStride(),
       p[1].getBuffer().slice(),p[1].getRowStride(),p[1].getPixelStride(),
       p[2].getBuffer().slice(),p[2].getRowStride(),p[2].getPixelStride(),pixels,table,du,dv))
       throw new IllegalArgumentException("YUV stride");
    }
    bmp.setPixels(pixels,0,w,0,0,w,h);
    long t1=System.nanoTime();
    if(epoch!=gen)return;
    SurfaceHolder holder=view.getHolder();Canvas canvas=holder.lockCanvas();
    if(canvas==null)return;
    try{
     int angle=rotation;boolean swap=angle%180!=0;
     int cw=canvas.getWidth(),ch=canvas.getHeight();
     float scale=Math.min((float)cw/(swap?h:w),(float)ch/(swap?w:h));
     matrix.setTranslate(-w*.5f,-h*.5f);matrix.postRotate(angle);matrix.postScale(scale,scale);matrix.postTranslate(cw*.5f,ch*.5f);
     canvas.drawColor(Color.BLACK);canvas.drawBitmap(bmp,matrix,paint);
    }finally{holder.unlockCanvasAndPost(canvas);}
    if(epoch!=gen)return;
    long end=System.nanoTime();if(count==0)begin=end;
    work+=t1-t;waiting+=end-t1;frames=++count;
    if(count==1||count%10==0){
     int k=count;double fps=(k-1)*1e9/Math.max(1L,end-begin);
     String line=String.format(Locale.US,"%d×%d   ·   %.1f fps   ·   %d°",w,h,fps,rotation);
     log(line+" posted="+k+" convertUs="+work/k/1000+" drawUs="+waiting/k/1000);
     ui.post(()->{if(gen==epoch)status.setText(line);});
    }
   }catch(Exception e){ui.post(()->{if(gen==epoch)fail("预览失败 "+e);});}
  }
 }
}
