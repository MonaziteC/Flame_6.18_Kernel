package org.flame.r16.encoder;
import android.app.Activity;
import android.graphics.ImageFormat;
import android.media.*;
import android.os.*;
import android.widget.*;
import android.util.Log;
import java.io.*;
import java.nio.ByteBuffer;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;

/** No permission, fallback encoder, auto-run, hardware setup, or property changes. */
public final class Encoder extends Activity {
    private TextView status;
    private final AtomicBoolean used=new AtomicBoolean();
    private volatile boolean paused;
    private static void need(boolean ok,String why){
        if(!ok)throw new IllegalStateException(why);
    }
    private void report(String s){
        Log.i("FlameC2Encode",s);
        runOnUiThread(()->status.append("\n"+s));
    }
    @Override protected void onPause(){paused=true;super.onPause();}
    @Override protected void onResume(){super.onResume();paused=false;}
    @Override protected void onCreate(Bundle b){
        super.onCreate(b);
        LinearLayout root=new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);root.setPadding(30,110,30,30);
        status=new TextView(this);status.setTextSize(16);
        status.setText("Flame · Codec2 编码验证\n仅显示已注册并声明支持 YUV 的指定组件。每次启动最多测试一项。");
        root.addView(status);setContentView(root);
        int found=0;
        for(boolean hevc:new boolean[]{false,true})for(int w:new int[]{640,1280}){
            int h=w==640?480:720;
            String mime=hevc?"video/hevc":"video/avc";
            String name="c2.flame.venus."+(hevc?"hevc":"avc")+".encoder."+w+"x"+h;
            try{
                MediaCodecInfo target=null;
                for(MediaCodecInfo c:new MediaCodecList(MediaCodecList.REGULAR_CODECS).getCodecInfos()){
                    if(!name.equals(c.getName()))continue;
                    need(target==null&&!c.isAlias()&&name.equals(c.getCanonicalName())
                         &&c.isEncoder()&&c.isHardwareAccelerated()&&!c.isSoftwareOnly()
                         &&c.isVendor(),"identity");
                    target=c;
                }
                if(target==null)continue;
                MediaCodecInfo.CodecCapabilities cap=target.getCapabilitiesForType(mime);
                need(cap.getVideoCapabilities().areSizeAndRateSupported(w,h,30),"size/rate");
                boolean flexible=false;
                for(int color:cap.colorFormats)if(color==MediaCodecInfo.CodecCapabilities.COLOR_FormatYUV420Flexible)flexible=true;
                need(flexible&&cap.getEncoderCapabilities().isBitrateModeSupported(
                        MediaCodecInfo.EncoderCapabilities.BITRATE_MODE_CBR),"YUV or CBR");
                found++;
                Button btn=new Button(this);btn.setText(name);
                btn.setOnClickListener(v->{
                    if(!used.compareAndSet(false,true))return;
                    report("START "+name);
                    new Thread(()->{
                        try{runOne(name,mime,w,h,hevc);}
                        catch(Exception e){report("STOP "+name+" "+e);}
                    },"FlameC2").start();
                });
                root.addView(btn);
            }catch(Exception e){report("拒绝 "+name+" "+e);}
        }
        if(found==0)report("未发现合格的 Flame 硬件编码器，未启动任何编码会话。");
    }
    private void runOne(String name,String mime,int w,int h,boolean hevc)throws Exception{
        File dir=new File(getExternalFilesDir(null),UUID.randomUUID().toString());
        need(dir.mkdirs(),"storage");
        File file=new File(dir,"out.es");
        MediaFormat f=MediaFormat.createVideoFormat(mime,w,h);
        f.setInteger(MediaFormat.KEY_COLOR_FORMAT,MediaCodecInfo.CodecCapabilities.COLOR_FormatYUV420Flexible);
        f.setInteger(MediaFormat.KEY_BIT_RATE,w==640?2000000:4000000);
        f.setInteger(MediaFormat.KEY_BITRATE_MODE,MediaCodecInfo.EncoderCapabilities.BITRATE_MODE_CBR);
        f.setInteger(MediaFormat.KEY_FRAME_RATE,30);
        f.setInteger(MediaFormat.KEY_I_FRAME_INTERVAL,1);
        f.setInteger(MediaFormat.KEY_MAX_B_FRAMES,0);
        f.setInteger(MediaFormat.KEY_PROFILE,hevc?MediaCodecInfo.CodecProfileLevel.HEVCProfileMain:
            MediaCodecInfo.CodecProfileLevel.AVCProfileConstrainedBaseline);
        f.setInteger(MediaFormat.KEY_LEVEL,hevc?MediaCodecInfo.CodecProfileLevel.HEVCMainTierLevel31:
            MediaCodecInfo.CodecProfileLevel.AVCLevel31);
        MessageDigest sha=MessageDigest.getInstance("SHA-256");
        try(FileOutputStream os=new FileOutputStream(file);
            BufferedWriter trace=new BufferedWriter(new FileWriter(new File(dir,"events.txt")))){
            need(!paused,"not foreground");
            MediaCodec c=MediaCodec.createByCodecName(name);
            boolean started=false;
            try{
                need(c.getName().equals(name)&&c.getCanonicalName().equals(name),"fallback");
                c.configure(f,null,null,MediaCodec.CONFIGURE_FLAG_ENCODE);
                c.start();started=true;
                MediaCodec.BufferInfo bi=new MediaCodec.BufferInfo();
                int sent=0,got=0,total=0;
                boolean eos=false,format=false;
                long until=SystemClock.elapsedRealtime()+45000;
                trace.write("component="+name+"\n");
                while(!eos){
                    need(!paused&&SystemClock.elapsedRealtime()<until,"paused/timeout");
                    if(sent<=24){
                        int i=c.dequeueInputBuffer(5000);
                        if(i>=0){
                            if(sent==24)c.queueInputBuffer(i,0,0,Pattern.pts(sent),MediaCodec.BUFFER_FLAG_END_OF_STREAM);
                            else{
                                Image im=c.getInputImage(i);
                                need(im!=null&&im.getFormat()==ImageFormat.YUV_420_888&&
                                     im.getWidth()==w&&im.getHeight()==h&&im.getPlanes().length==3&&
                                     im.getCropRect().equals(new android.graphics.Rect(0,0,w,h)),"graphic input");
                                Image.Plane[] p=im.getPlanes();
                                for(int k=0;k<3;k++)Pattern.put(p[k].getBuffer(),k==0?w:w/2,k==0?h:h/2,
                                    p[k].getRowStride(),p[k].getPixelStride(),k,sent);
                                c.queueInputBuffer(i,0,w*h*3/2,Pattern.pts(sent),0);
                            }
                            sent++;
                        }
                    }
                    int o=c.dequeueOutputBuffer(bi,5000);
                    if(o==MediaCodec.INFO_OUTPUT_FORMAT_CHANGED){
                        MediaFormat of=c.getOutputFormat();
                        need(!format&&mime.equals(of.getString(MediaFormat.KEY_MIME))&&
                            of.getInteger(MediaFormat.KEY_WIDTH)==w&&of.getInteger(MediaFormat.KEY_HEIGHT)==h,"format");
                        format=true;continue;
                    }
                    if(o<0)continue;
                    try{
                        boolean config=(bi.flags&MediaCodec.BUFFER_FLAG_CODEC_CONFIG)!=0;
                        eos=(bi.flags&MediaCodec.BUFFER_FLAG_END_OF_STREAM)!=0;
                        need(format&&bi.size>=0&&bi.size<=(8<<20)&&
                           (bi.flags&MediaCodec.BUFFER_FLAG_PARTIAL_FRAME)==0,"bad output");
                        if(bi.size>0){
                            ByteBuffer data=c.getOutputBuffer(o);
                            need(data!=null&&data.remaining()==bi.size&&total+bi.size<64*1024*1024,"extent");
                            byte[] chunk=new byte[bi.size];data.get(chunk);
                            if(!config){
                                need(got<sent&&got<24&&bi.presentationTimeUs==Pattern.pts(got),"PTS");
                                if(got==0)need((bi.flags&MediaCodec.BUFFER_FLAG_KEY_FRAME)!=0,"missing sync");
                                got++;
                            }
                            total+=bi.size;os.write(chunk);sha.update(chunk);
                        }else need(eos,"empty output");
                        trace.write(bi.presentationTimeUs+" "+bi.size+" "+bi.flags+"\n");
                    }finally{c.releaseOutputBuffer(o,false);}
                }
                need(sent==25&&got==24&&total>0,"incomplete stream");
            }finally{
                try{if(started)c.stop();}finally{c.release();}
            }
            os.getFD().sync();
            StringBuilder digest=new StringBuilder();
            for(byte v:sha.digest())digest.append(String.format(Locale.ROOT,"%02x",v&255));
            trace.write("CLOSED frames=24 eos=1 sha256="+digest+"\n");
        }
        report("COLLECTED "+dir.getName()+" 24 帧，待复核码流和内核 END");
    }
}
