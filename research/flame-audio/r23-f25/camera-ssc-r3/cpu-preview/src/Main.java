package org.flame.r3cpu;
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
 final Handler ui=new Handler(Looper.getMainLooper());
 SensorManager sm; TextView status,motion; ImageView view;
 CameraDevice camera; ImageReader reader;
 int epoch,frames,ac,gy,rotation; long last,tick;
 String a,g;
 void log(String s){android.util.Log.i("FlameCPU",s);}
 void note(String s){status.setText(s);log(s);}
 TextView label(LinearLayout l){TextView v=new TextView(this);v.setTextSize(17);v.setPadding(20,24,20,24);l.addView(v);return v;}
 public void onCreate(Bundle b){
  super.onCreate(b);log("created");sm=getSystemService(SensorManager.class);
  LinearLayout l=new LinearLayout(this);l.setOrientation(LinearLayout.VERTICAL);l.setPadding(14,48,14,50);
  status=label(l);view=new ImageView(this);l.addView(view,new LinearLayout.LayoutParams(-1,0,1));motion=label(l);
  Button btn=new Button(this);btn.setText("重新打开后摄");btn.setOnClickListener(v->{release();open();});l.addView(btn);setContentView(l);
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
  frames=0;last=0;
  if(checkSelfPermission("android.permission.CAMERA")!=0){note("没有相机权限，请运行电脑上的 Start.cmd");return;}
  final int gen=++epoch;
  try{
   CameraManager cm=getSystemService(CameraManager.class);
   note("后摄 0 · 打开中");log(Arrays.toString(cm.getCameraIdList()));
   CameraCharacteristics c=cm.getCameraCharacteristics("0");
   Integer r=c.get(CameraCharacteristics.SENSOR_ORIENTATION);rotation=r==null?90:r;
   reader=ImageReader.newInstance(640,480,ImageFormat.YUV_420_888,3);
   reader.setOnImageAvailableListener(src->{if(gen==epoch)drawFrame(src);},ui);
   cm.openCamera("0",new CameraDevice.StateCallback(){
    public void onDisconnected(CameraDevice d){d.close();if(gen==epoch)fail("相机断开");}
    public void onError(CameraDevice d,int error){d.close();if(gen==epoch)fail("设备错误 "+error);}
    public void onOpened(CameraDevice d){
     if(gen!=epoch){d.close();return;}camera=d;note("已打开 · 配置 YUV");
     try{d.createCaptureSession(Collections.singletonList(reader.getSurface()),new CameraCaptureSession.StateCallback(){
      public void onConfigureFailed(CameraCaptureSession s){if(gen==epoch)fail("YUV 配置失败");}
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
 static int clamp(int x){return Math.max(0,Math.min(255,x));}
 static class Plane {
  ByteBuffer b;int row,pix;
  Plane(Image.Plane p){b=p.getBuffer().slice();row=p.getRowStride();pix=p.getPixelStride();}
  int at(int x,int y){return b.get(row*y+pix*x)&255;}
 }
 void drawFrame(ImageReader src){
  try(Image img=src.acquireLatestImage()){
   if(img==null)return;
   long now=SystemClock.elapsedRealtime();if(now-last<100)return;last=now;
   Image.Plane[] p=img.getPlanes();Plane y=new Plane(p[0]),u=new Plane(p[1]),v=new Plane(p[2]);
   int w=img.getWidth()/2,h=img.getHeight()/2;int[] pixels=new int[w*h];
   for(int j=0;j<h;j++)for(int i=0;i<w;i++){
    int l=298*(y.at(2*i,2*j)-16)+128,cb=u.at(i,j)-128,cr=v.at(i,j)-128;
    pixels[j*w+i]=Color.rgb(clamp((l+409*cr)>>8),clamp((l-100*cb-208*cr)>>8),clamp((l+516*cb)>>8));
   }
   Bitmap bmp=Bitmap.createBitmap(pixels,w,h,Bitmap.Config.ARGB_8888);
   Matrix m=new Matrix();m.postRotate(rotation);
   view.setImageBitmap(Bitmap.createBitmap(bmp,0,0,w,h,m,false));
   frames++;if(frames==1||frames%10==0)note("CPU 预览 · 已显示 "+frames+" 帧");
  }catch(Exception e){fail("读帧失败 "+e);}
 }
}
