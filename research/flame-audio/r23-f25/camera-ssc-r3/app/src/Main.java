package org.flame.r3;
import android.app.Activity;
import android.content.*;
import android.graphics.*;
import android.hardware.*;
import android.hardware.camera2.*;
import android.os.*;
import android.view.*;
import android.widget.*;
import android.provider.MediaStore;
import android.net.Uri;
import java.io.*;
import java.util.*;
public class Main extends Activity implements SensorEventListener,TextureView.SurfaceTextureListener {
 TextureView view; TextView status,motion; Button save;
 SensorManager sm; CameraDevice cam; Surface out;
 Handler ui=new Handler(Looper.getMainLooper());
 boolean active,opening,asked; int generation,frames,ac,gy; long stamp;
 String step="等待相机授权",acc="等待",gyro="等待";
 void note(String s){step=s;android.util.Log.i("FlameR3",s);display();}
 void display(){status.setText("后摄  ·  "+step+"    "+frames+" 帧");}
 TextView label(LinearLayout l){TextView t=new TextView(this);t.setTextSize(17);t.setPadding(20,22,20,22);l.addView(t);return t;}
 public void onCreate(Bundle b){
  super.onCreate(b);sm=getSystemService(SensorManager.class);
  LinearLayout l=new LinearLayout(this);l.setOrientation(LinearLayout.VERTICAL);l.setPadding(18,30,18,20);
  status=label(l);view=new TextureView(this);view.setSurfaceTextureListener(this);
  l.addView(view,new LinearLayout.LayoutParams(-1,getResources().getDisplayMetrics().widthPixels*4/3));
  motion=label(l);save=new Button(this);save.setText("保存当前预览帧");save.setEnabled(false);l.addView(save);
  save.setOnClickListener(v->snapshot());setContentView(l);display();
 }
 void snapshot(){
  Bitmap b=view.getBitmap(480,640);if(b==null)return;
  new Thread(()->{
   ContentResolver cr=getContentResolver();Uri uri=null;String msg="已保存到相册";
   try{ContentValues cv=new ContentValues();cv.put("_display_name","Flame-"+System.currentTimeMillis()+".jpg");
    cv.put("mime_type","image/jpeg");cv.put("is_pending",1);
    uri=cr.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI,cv);
    try(OutputStream os=cr.openOutputStream(uri)){if(!b.compress(Bitmap.CompressFormat.JPEG,94,os))throw new IOException();}
    cv.clear();cv.put("is_pending",0);if(cr.update(uri,cv,null,null)!=1)throw new IOException();
   }catch(Exception e){msg="保存失败";if(uri!=null)try{cr.delete(uri,null,null);}catch(Exception ignored){}}
   b.recycle();String text=msg;ui.post(()->Toast.makeText(this,text,Toast.LENGTH_SHORT).show());
  }).start();
 }
 String sub(int type){Sensor s=sm.getDefaultSensor(type);return s==null?"未枚举":sm.registerListener(this,s,50000)?"等待事件":"注册失败";}
 void update(){motion.setText("加速度计   "+acc+"   × "+ac+"\n陀螺仪       "+gyro+"   × "+gy);}
 public void onSensorChanged(SensorEvent e){
  String v=String.format(Locale.US,"%.2f  %.2f  %.2f",e.values[0],e.values[1],e.values[2]);
  if(e.sensor.getType()==1){acc=v;if(++ac==1)android.util.Log.i("FlameR3","ACC_FIRST");}
  else{gyro=v;if(++gy==1)android.util.Log.i("FlameR3","GYRO_FIRST");}
  if(SystemClock.elapsedRealtime()-stamp>200){stamp=SystemClock.elapsedRealtime();update();}
 }
 public void onAccuracyChanged(Sensor s,int a){}
 protected void onResume(){super.onResume();active=true;ac=gy=0;acc=sub(1);gyro=sub(4);update();
  if(checkSelfPermission("android.permission.CAMERA")==0)open();
  else if(!asked){asked=true;requestPermissions(new String[]{"android.permission.CAMERA"},3);}
  else note("相机权限未授予");
 }
 public void onRequestPermissionsResult(int r,String[] p,int[] g){super.onRequestPermissionsResult(r,p,g);if(g.length>0&&g[0]==0)open();else note("相机权限未授予");}
 void close(){generation++;opening=false;save.setEnabled(false);if(cam!=null)cam.close();cam=null;if(out!=null)out.release();out=null;}
 protected void onPause(){active=false;sm.unregisterListener(this);close();super.onPause();}
 void open(){
  if(!active||opening||cam!=null||!view.isAvailable()||checkSelfPermission("android.permission.CAMERA")!=0)return;
  final int gen=++generation;opening=true;frames=0;note("打开 0");
  try{getSystemService(CameraManager.class).openCamera("0",new CameraDevice.StateCallback(){
   public void onDisconnected(CameraDevice d){d.close();if(gen==generation){close();note("已断开");}}
   public void onError(CameraDevice d,int e){d.close();if(gen==generation){close();note("设备错误 "+e);}}
   public void onOpened(CameraDevice d){
    if(gen!=generation){d.close();return;}cam=d;note("已打开，配置流");
    try{SurfaceTexture t=view.getSurfaceTexture();t.setDefaultBufferSize(640,480);out=new Surface(t);
     d.createCaptureSession(Collections.singletonList(out),new CameraCaptureSession.StateCallback(){
      public void onConfigureFailed(CameraCaptureSession s){if(gen==generation){close();note("配置失败");}}
      public void onConfigured(CameraCaptureSession s){
       if(gen!=generation){s.close();return;}
       try{CaptureRequest.Builder b=d.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW);b.addTarget(out);
        s.setRepeatingRequest(b.build(),new CameraCaptureSession.CaptureCallback(){
         public void onCaptureFailed(CameraCaptureSession sess,CaptureRequest req,CaptureFailure f){if(gen==generation&&!step.startsWith("请求失败"))note("请求失败 "+f.getReason());}
        },ui);note("请求已提交，等待首帧");
       }catch(Exception e){close();note("提交失败 "+e.getClass().getSimpleName());}
      }
     },ui);
    }catch(Exception e){close();note("建流失败 "+e.getClass().getSimpleName());}
   }
  },ui);}catch(Exception e){close();note("打开失败 "+e.getClass().getSimpleName());}
 }
 public void onSurfaceTextureAvailable(SurfaceTexture s,int w,int h){open();}
 public boolean onSurfaceTextureDestroyed(SurfaceTexture s){close();return true;}
 public void onSurfaceTextureSizeChanged(SurfaceTexture s,int w,int h){}
 public void onSurfaceTextureUpdated(SurfaceTexture s){if(cam==null)return;if(++frames==1){note("预览首帧");save.setEnabled(true);}if(frames%15==0)display();if(frames==15)note("持续预览");}
}
