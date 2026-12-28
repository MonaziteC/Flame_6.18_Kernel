package org.flame.r21.audiocheck;

final class Tone {
    static final int RATE=48000, FRAMES=RATE*8;
    static short[] samples() {
        short[] pcm=new short[2*FRAMES];
        for(int i=0;i<FRAMES;i++){
            int t=i%RATE;
            double edge=Math.max(0,Math.min(1,Math.min(t,33599-t)/1440.0));
            short v=(short)Math.round(512*edge*Math.sin(2*Math.PI*750*i/RATE));
            pcm[2*i]=pcm[2*i+1]=v;
        }
        return pcm;
    }
}
