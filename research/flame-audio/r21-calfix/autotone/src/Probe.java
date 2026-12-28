package org.flame.r21.audiocheck;

import android.app.Activity;
import android.app.KeyguardManager;
import android.media.*;
import android.os.*;
import android.view.*;
import android.widget.*;
import android.util.Log;

public final class Probe extends Activity {
    private volatile boolean cancelled;
    private boolean started;
    private String token;
    private int cycle;
    private TextView status;
    private void report(String stage,int value){
        Log.i("FlameAuto",token+" "+stage+"="+value);
    }
    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        cycle=getIntent().getIntExtra("cycle",0);
        token=getIntent().getStringExtra("token");
        if(state!=null || !Build.DEVICE.equals("flame") || token==null ||
           !token.matches("[a-f0-9]{32}") || (cycle!=1 && cycle!=2)){finish();return;}
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        LinearLayout box=new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);box.setGravity(Gravity.CENTER);
        box.setBackgroundColor(0xff11212a);
        status=new TextView(this);status.setGravity(Gravity.CENTER);status.setTextSize(22);
        status.setText((cycle==1?"媒体":"铃声")+" · 8 秒试音\n\n请将手机远离耳朵\n如有异常，请立即停止\n");
        box.addView(status);
        Button stop=new Button(this);stop.setText("停止试音");stop.setSoundEffectsEnabled(false);
        stop.setOnClickListener(v->{cancelled=true;finish();});box.addView(stop);
        setContentView(box);
    }
    @Override protected void onResume(){
        super.onResume();
        if(!started&&!isFinishing()){started=true;new Thread(this::runProbe).start();}
    }
    @Override protected void onPause(){cancelled=true;super.onPause();}
    private void runProbe(){
        AudioTrack track=null;
        int result=1;
        try {
            report("begin",cycle);
            AudioManager am=getSystemService(AudioManager.class);
            int stream=cycle==1?AudioManager.STREAM_MUSIC:AudioManager.STREAM_RING;
            int volume=am.getStreamVolume(stream),max=am.getStreamMaxVolume(stream);
            report("volume",volume);report("max",max);
            if(getSystemService(KeyguardManager.class).isKeyguardLocked() || am.getMode()!=AudioManager.MODE_NORMAL ||
               volume<1 || volume>Math.max(1,max/3) || am.isStreamMute(stream) ||
               (cycle==2 && am.getRingerMode()!=AudioManager.RINGER_MODE_NORMAL)) return;
            result=2;
            AudioAttributes attrs=new AudioAttributes.Builder()
                .setUsage(cycle==1?AudioAttributes.USAGE_MEDIA:AudioAttributes.USAGE_NOTIFICATION_RINGTONE)
                .setContentType(cycle==1?AudioAttributes.CONTENT_TYPE_MUSIC:AudioAttributes.CONTENT_TYPE_SONIFICATION).build();
            AudioFormat fmt=new AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                .setSampleRate(Tone.RATE).setChannelMask(AudioFormat.CHANNEL_OUT_STEREO).build();
            short[] data=Tone.samples();
            track=new AudioTrack.Builder().setAudioAttributes(attrs).setAudioFormat(fmt)
                .setTransferMode(AudioTrack.MODE_STREAM).setBufferSizeInBytes(38400).build();
            report("state",track.getState());
            if(track.getState()!=AudioTrack.STATE_INITIALIZED || cancelled)return;
            result=3;
            track.play();
            report("play",track.getPlayState());
            long start=SystemClock.elapsedRealtime();
            int sent=0, last=-1;
            while(!cancelled && SystemClock.elapsedRealtime()-start<11000){
                int head=track.getPlaybackHeadPosition();
                if(head/24000!=last){
                    last=head/24000;report("head",head);report("written",sent/2);
                    AudioDeviceInfo dev=track.getRoutedDevice();
                    report("route",dev==null?0:dev.getType());
                    if(dev!=null && dev.getType()!=AudioDeviceInfo.TYPE_BUILTIN_SPEAKER &&
                       dev.getType()!=AudioDeviceInfo.TYPE_BUILTIN_SPEAKER_SAFE){result=4;return;}
                }
                if(head>=Tone.FRAMES){result=0;break;}
                if(sent<data.length){
                    int n=track.write(data,sent,Math.min(1920,data.length-sent),AudioTrack.WRITE_NON_BLOCKING);
                    if(n<0){report("writeError",n);result=5;return;}
                    sent+=n;
                    if(n>0)continue;
                }
                Thread.sleep(8);
            }
            report("frames",sent/2);
        } catch(Exception e){report("exception",result);}
        finally {
            if(track!=null){
                try{track.pause();track.flush();}catch(Exception ignored){result=6;}
                track.release();
            }
            report("done",cancelled?7:result);
            runOnUiThread(this::finish);
        }
    }
}
