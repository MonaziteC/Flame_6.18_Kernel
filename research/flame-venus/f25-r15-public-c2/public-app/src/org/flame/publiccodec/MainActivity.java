package org.flame.publiccodec;
import android.app.Activity;
import android.graphics.ImageFormat;
import android.graphics.Rect;
import android.media.Image;
import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaCodecList;
import android.media.MediaFormat;
import android.os.Bundle;
import android.os.SystemClock;
import android.os.Process;
import android.util.Log;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.Locale;
import java.util.concurrent.atomic.AtomicBoolean;

/** Ordinary app UID, explicit codec name; no shell/root/hidden APIs or software fallback. */
public final class MainActivity extends Activity {
    private static final String TAG="FlamePublicProof", CODEC="c2.flame.venus.avc.decoder", MIME="video/avc";
    private static final AtomicBoolean STARTED=new AtomicBoolean(false);
    private TextView status;
    private static void need(boolean ok,String reason){if(!ok)throw new IllegalStateException(reason);}
    private void say(String s){Log.i(TAG,s);runOnUiThread(()->status.setText(s));}
    @Override public void onCreate(Bundle b){super.onCreate(b);LinearLayout layout=new LinearLayout(this);layout.setOrientation(LinearLayout.VERTICAL);layout.setPadding(28,28,28,28);status=new TextView(this);status.setText("Wait until the reviewed late Venus public guard is READY. Then tap once. No fallback.");layout.addView(status);Button go=new Button(this);go.setText("Test explicit Flame AVC once");go.setEnabled(!STARTED.get());layout.addView(go);setContentView(layout);
        go.setOnClickListener(v->{if(!STARTED.compareAndSet(false,true))return;go.setEnabled(false);getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);new Thread(()->{try{runProof();}catch(Throwable e){Log.e(TAG,"RESULT status=FAIL reason="+e.getMessage(),e);say("FAIL: "+e.getMessage());}finally{runOnUiThread(()->getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON));}},"flame-avc-proof").start();});}
    private byte[] asset() throws Exception {ByteArrayOutputStream out=new ByteArrayOutputStream();try(InputStream in=getAssets().open("fixture.h264")){byte[] tmp=new byte[4096];int n;while((n=in.read(tmp))!=-1){need(out.size()+n<=Fixture.SIZE,"fixture size");out.write(tmp,0,n);}}
        byte[] b=out.toByteArray();need(b.length==Fixture.SIZE,"fixture length");StringBuilder h=new StringBuilder();for(byte x:MessageDigest.getInstance("SHA-256").digest(b))h.append(String.format(Locale.ROOT,"%02x",x&255));need(h.toString().equals(Fixture.SHA),"fixture hash");return b;}
    private static int sc(byte[] b,int i,int end){if(i+3>end||b[i]!=0||b[i+1]!=0)return 0;if(b[i+2]==1)return 3;return i+4<=end&&b[i+2]==0&&b[i+3]==1?4:0;}
    private static int next(byte[] b,int from,int end){for(int i=from;i<end;i++)if(sc(b,i,end)!=0)return i;return end;}
    private static byte[][] splitFirst(byte[] b){ByteArrayOutputStream first=new ByteArrayOutputStream();byte[] sps=null,pps=null;int end=Fixture.LEN[0];for(int i=0;i<end;){int h=sc(b,i,end);need(h>0&&i+h<end,"Annex-B first");int n=next(b,i+h+1,end);int t=b[i+h]&31;if(t==7){need(sps==null,"duplicate SPS");sps=Arrays.copyOfRange(b,i,n);}else if(t==8){need(pps==null,"duplicate PPS");pps=Arrays.copyOfRange(b,i,n);}else first.write(b,i,n-i);i=n;}need(sps!=null&&pps!=null&&sps.length+pps.length==34&&first.size()==850,"split CSD and first AU");return new byte[][]{sps,pps,first.toByteArray()};}
    private static long pts(int n){return 1000000L+125000L*n;}
    private static int sample(Image.Plane p,int width,int height,int x,int y){int row=p.getRowStride(),col=p.getPixelStride();ByteBuffer b=p.getBuffer();int pos=b.position();long last=(long)(height-1)*row+(long)(width-1)*col;need(row>0&&(col==1||col==2)&&(long)(width-1)*col<row&&last>=0&&last<b.remaining()&&last<64L*1024*1024,"mapped plane bounds");need(x>=4&&y>=4&&x+4<=width&&y+4<=height,"sample location");int sum=0;for(int j=y-4;j<y+4;j++)for(int i=x-4;i<x+4;i++){long idx=pos+(long)j*row+(long)i*col;need(idx>=pos&&idx<b.limit(),"pixel bounds");sum+=b.get((int)idx)&255;}return (sum+32)/64;}
    private void pixels(Image img,int n){need(img!=null,"actual Image not exposed");need(img.getFormat()==ImageFormat.YUV_420_888,"output format");Rect c=img.getCropRect();need(c.left==0&&c.top==0&&c.width()==320&&c.height()==192&&img.getWidth()>=320&&img.getHeight()>=192,"actual image crop");Image.Plane[] p=img.getPlanes();need(p.length==3&&p[0].getPixelStride()==1,"YUV channel layout");int[] y={sample(p[0],320,192,80,48),sample(p[0],320,192,240,48),sample(p[0],320,192,80,144),sample(p[0],320,192,240,144)};int u=sample(p[1],160,96,80,48),v=sample(p[2],160,96,80,48);for(int i=0;i<4;i++)need(Math.abs(y[i]-Fixture.Y[n][i])<=6,"luma mismatch frame "+n);need(Math.abs(u-(90+(n*3)%60))<=6&&Math.abs(v-(145+(n*5)%60))<=6,"chroma mismatch frame "+n);Log.i(TAG,"PUBLIC_PIXELS frame="+n+" Y="+Arrays.toString(y)+" U="+u+" V="+v+" row="+p[0].getRowStride()+","+p[1].getRowStride()+","+p[2].getRowStride()+" col="+p[0].getPixelStride()+","+p[1].getPixelStride()+","+p[2].getPixelStride()+" content=match");}
    private void runProof() throws Exception {
        need(Process.myUid()>=10000,"not an ordinary Android app UID");say("Discover explicit regular hardware AVC component");byte[] bytes=asset();byte[][] split=splitFirst(bytes);
        MediaCodecInfo chosen=null;for(MediaCodecInfo info:new MediaCodecList(MediaCodecList.REGULAR_CODECS).getCodecInfos()){if(CODEC.equals(info.getName())){need(chosen==null,"duplicate codec registration");chosen=info;}}
        need(chosen!=null&&CODEC.equals(chosen.getCanonicalName())&&!chosen.isEncoder()&&chosen.isHardwareAccelerated()&&!chosen.isSoftwareOnly(),"regular actual canonical hardware codec not listed");need(Arrays.asList(chosen.getSupportedTypes()).contains(MIME),"AVC not declared");
        MediaCodecInfo.CodecCapabilities caps=chosen.getCapabilitiesForType(MIME);need(caps.getMaxSupportedInstances()==1,"instance capability mismatch");
        MediaCodecInfo.VideoCapabilities vc=caps.getVideoCapabilities();need(vc!=null&&vc.isSizeSupported(320,192)&&vc.areSizeAndRateSupported(320,192,8.0),"exact size/rate not advertised");
        Log.i(TAG,"PUBLIC_CAPS widths="+vc.getSupportedWidths()+" heights="+vc.getSupportedHeights()+" fps="+vc.getSupportedFrameRatesFor(320,192)+" bitrate="+vc.getBitrateRange());
        need(vc.getSupportedWidths().getLower()==320&&vc.getSupportedWidths().getUpper()==320&&vc.getSupportedHeights().getLower()==192&&vc.getSupportedHeights().getUpper()==192&&vc.getSupportedFrameRatesFor(320,192).getLower()==8.0&&vc.getSupportedFrameRatesFor(320,192).getUpper()==8.0&&vc.getBitrateRange().getUpper()<=43704,"codec overadvertises untested size/rate/bitrate");
        need(chosen.getSupportedTypes().length==1&&!caps.isFeatureSupported(MediaCodecInfo.CodecCapabilities.FEATURE_SecurePlayback)&&!caps.isFeatureSupported(MediaCodecInfo.CodecCapabilities.FEATURE_AdaptivePlayback),"codec overadvertises features or MIME");
        boolean profile=false;for(MediaCodecInfo.CodecProfileLevel pl:caps.profileLevels){need(pl.profile==MediaCodecInfo.CodecProfileLevel.AVCProfileConstrainedBaseline&&pl.level==MediaCodecInfo.CodecProfileLevel.AVCLevel3,"unproved profile/level advertised");profile=true;}need(profile,"exact baseline/level3 not advertised");
        Log.i(TAG,"PUBLIC_DISCOVERY name="+chosen.getName()+" canonical="+chosen.getCanonicalName()+" hardware=true software=false uid="+Process.myUid()+" instances=1");
        MediaCodec codec=null;boolean started=false,stopped=false,released=false,pass=false;int inCount=0,outCount=0;boolean inputEos=false,outputEos=false;
        try {
            codec=MediaCodec.createByCodecName(CODEC);need(CODEC.equals(codec.getName())&&CODEC.equals(codec.getCanonicalName()),"incorrect selected codec");
            MediaFormat fmt=MediaFormat.createVideoFormat(MIME,320,192);fmt.setInteger(MediaFormat.KEY_COLOR_FORMAT,MediaCodecInfo.CodecCapabilities.COLOR_FormatYUV420Flexible);fmt.setInteger(MediaFormat.KEY_FRAME_RATE,8);fmt.setInteger(MediaFormat.KEY_MAX_INPUT_SIZE,2*1024*1024);fmt.setByteBuffer("csd-0",ByteBuffer.wrap(split[0]));fmt.setByteBuffer("csd-1",ByteBuffer.wrap(split[1]));
            codec.configure(fmt,null,null,0);codec.start();started=true;say("Actual ordinary Android decoder running");long deadline=SystemClock.elapsedRealtime()+45000;MediaCodec.BufferInfo info=new MediaCodec.BufferInfo();
            while(!outputEos&&SystemClock.elapsedRealtime()<deadline){
                if(!inputEos){int idx=codec.dequeueInputBuffer(10000);if(idx>=0){ByteBuffer bb=codec.getInputBuffer(idx);need(bb!=null,"no input buffer");bb.clear();if(inCount<Fixture.N){byte[] au=inCount==0?split[2]:Arrays.copyOfRange(bytes,Fixture.OFF[inCount],Fixture.OFF[inCount]+Fixture.LEN[inCount]);need(bb.remaining()>=au.length,"input buffer too short");bb.put(au);codec.queueInputBuffer(idx,0,au.length,pts(inCount),0);inCount++;}else{codec.queueInputBuffer(idx,0,0,pts(Fixture.N),MediaCodec.BUFFER_FLAG_END_OF_STREAM);inputEos=true;}}}
                int idx=codec.dequeueOutputBuffer(info,10000);if(idx==MediaCodec.INFO_OUTPUT_FORMAT_CHANGED){MediaFormat out=codec.getOutputFormat();Log.i(TAG,"PUBLIC_FORMAT "+out);need(out.getInteger(MediaFormat.KEY_WIDTH)>=320&&out.getInteger(MediaFormat.KEY_HEIGHT)>=192,"wrong output dimensions");}
                else if(idx>=0){boolean eos=(info.flags&MediaCodec.BUFFER_FLAG_END_OF_STREAM)!=0;boolean cfg=(info.flags&MediaCodec.BUFFER_FLAG_CODEC_CONFIG)!=0;
                    try{if(!cfg&&!(eos&&info.size==0)){need(outCount<24,"extra output frame");need(info.presentationTimeUs==pts(outCount),"PTS mismatch frame "+outCount);try(Image img=codec.getOutputImage(idx)){pixels(img,outCount);}Log.i(TAG,"PUBLIC_FRAME n="+outCount+" pts_us="+info.presentationTimeUs+" content=match timestamp=match");outCount++;}else if(cfg){need(info.size==0,"unexpected output CSD payload");}if(eos){need(inputEos&&outCount==24,"premature output EOS");outputEos=true;}}finally{codec.releaseOutputBuffer(idx,false);}}
                else need(idx==MediaCodec.INFO_TRY_AGAIN_LATER||idx==MediaCodec.INFO_OUTPUT_BUFFERS_CHANGED,"unexpected output status");
            }
            need(inCount==24&&inputEos&&outCount==24&&outputEos,"incomplete hardware frames/EOS");pass=true;
        }finally{if(codec!=null){try{if(started){codec.stop();stopped=true;Log.i(TAG,"PUBLIC_STOP rc=0");}}finally{codec.release();released=true;Log.i(TAG,"PUBLIC_RELEASE rc=0");}}}
        need(pass&&stopped&&released,"incomplete lifecycle");say("RESULT status=PUBLIC_AVC_APP_OUTPUT_OK submitted=24 frames=24 matched=24 ts_matches=24 eos=1 stop=1 release=1 host_END_required=1");
    }
}
