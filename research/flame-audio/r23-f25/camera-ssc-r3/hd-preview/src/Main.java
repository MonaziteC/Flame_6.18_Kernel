package org.flame.hd;
import android.app.Activity;
import android.graphics.*;
import android.hardware.*;
import android.hardware.camera2.*;
import android.media.*;
import android.os.*;
import android.widget.*;
import java.nio.ByteBuffer;
import java.util.*;
public class Main extends Activity implements SensorEventListener {
 static {System.loadLibrary("flamehd");}
 static native boolean convert(int w,int h,ByteBuffer y,int yr,int ys,ByteBuffer u,int ur,int us,ByteBuffer v,int vr,int vs,int[] pixels);
 int width=1280,orientation,extra=180;
 int[] pixels;Bitmap raw,screen;Canvas canvas;Matrix matrix;
 Paint paint=new Paint(Paint.FILTER_BITMAP_FLAG);
 Button size;
 public void dump(String prefix,java.io.FileDescriptor fd,java.io.PrintWriter writer,String[] args){
  writer.println("FlameHD frames="+frames+" sensorOrientation="+orientation+" rotation="+rotation+" requested="+width+" acc="+ac+" gyro="+gy+" status="+status.getText()+" motion="+motion.getText());
 }
 final Handler ui=new Handler(Looper.getMainLooper());
 SensorManager sm; TextView status,motion; ImageView view;
 CameraDevice camera; ImageReader reader;
 int epoch,frames,ac,gy,rotation; long last,tick;
 String a,g;
 void log(String s){android.util.Log.i("FlameHD",s);}
 void note(String s){status.setText(s);log(s);}
 TextView label(LinearLayout l){TextView v=new TextView(this);v.setTextSize(17);v.setPadding(20,24,20,24);l.addView(v);return v;}
 public void onCreate(Bundle b){
  super.onCreate(b);log("created");sm=getSystemService(SensorManager.class);
  LinearLayout l=new LinearLayout(this);l.setOrientation(LinearLayout.VERTICAL);l.setPadding(14,48,14,50);
  status=label(l);view=new ImageView(this);l.addView(view,new LinearLayout.LayoutParams(-1,0,1));motion=label(l);
  LinearLayout row=new LinearLayout(this);l.addView(row);
  size=new Button(this);size.setText("换 640");size.setOnClickListener(v->{release();width=width==640?1280:640;open();});row.addView(size);
  Button turn=new Button(this);turn.setText("旋转 90°");turn.setOnClickListener(v->{extra=(extra+90)%360;rotation=(orientation+extra)%360;screen=null;});row.addView(turn);
  Button btn=new Button(this);btn.setText("重开");btn.setOnClickListener(v->{release();open();});row.addView(btn);setContentView(l);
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
 protected void onResume(){super.onResume();ac=gy=0;a=sub(1);g=sub(4);show();log("acc="+a+" gyro="+g);open();}
 void release(){epoch++;if(camera!=null)camera.close();camera=null;if(reader!=null)reader.close();reader=null;view.setImageDrawable(null);}
 protected void onPause(){log("pause frames="+frames+" acc="+ac+" gyro="+gy);sm.unregisterListener(this);release();super.onPause();}
 void fail(String s){release();note(s);}
 void open(){
  frames=0;last=0;screen=null;raw=null;canvas=null;pixels=null;size.setText(width==640?"换 1280":"换 640");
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
   reader.setOnImageAvailableListener(src->{if(gen==epoch)drawFrame(src);},ui);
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
        s.setRepeatingRequest(b.build(),new CameraCaptureSession.CaptureCallback(){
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

 void drawFrame(ImageReader src){
  try(Image img=src.acquireLatestImage()){
   if(img==null)return;
   long now=SystemClock.elapsedRealtime();if(now-last<55)return;last=now;
   int w=img.getWidth(),h=img.getHeight();
   if(raw==null||raw.getWidth()!=w||raw.getHeight()!=h){
    raw=Bitmap.createBitmap(w,h,Bitmap.Config.ARGB_8888);pixels=new int[w*h];screen=null;
   }
   Image.Plane[] p=img.getPlanes();
   if(!convert(w,h,p[0].getBuffer().slice(),p[0].getRowStride(),p[0].getPixelStride(),
    p[1].getBuffer().slice(),p[1].getRowStride(),p[1].getPixelStride(),
    p[2].getBuffer().slice(),p[2].getRowStride(),p[2].getPixelStride(),pixels)){
    fail("YUV 缓冲区格式不匹配");return;
   }
   raw.setPixels(pixels,0,w,0,0,w,h);
   if(screen==null){
    boolean swap=rotation%180!=0;int dw=swap?h:w,dh=swap?w:h;
    screen=Bitmap.createBitmap(dw,dh,Bitmap.Config.ARGB_8888);canvas=new Canvas(screen);
    matrix=new Matrix();matrix.setRotate(rotation,w/2f,h/2f);matrix.postTranslate((dw-w)/2f,(dh-h)/2f);
    view.setImageBitmap(screen);
   }
   canvas.drawBitmap(raw,matrix,paint);view.invalidate();
   if(++frames==1||frames%10==0)note(w+" × "+h+"   ·   "+rotation+"°   ·   "+frames+" 帧");
  }catch(Exception e){fail("读帧失败 "+e);}
 }
}
