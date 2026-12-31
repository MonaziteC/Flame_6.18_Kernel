// SPDX-License-Identifier: Apache-2.0
package org.flame.yuvprobe;
import java.nio.ByteBuffer;
import java.util.HashSet;
import java.util.TreeMap;

/** Pure checked arithmetic, no Android stubs or synthetic device data. */
final class YuvProof {
    private YuvProof() {}
    static final class Stats {
        final long n,sum,sq;
        final int min,max;
        Stats(long n,long sum,long sq,int min,int max) {
            this.n=n;this.sum=sum;this.sq=sq;this.min=min;this.max=max;
        }
        double average(){return (double)sum/n;}
        double variance(){double a=average();return Math.max(0,(double)sq/n-a*a);}
        boolean textured(){return max-min>=8 && variance()>=4.0;}
    }
    /** Actual view window and row/pixel strides. Full extent validated before
     * scanning a deterministic sparse grid; no image bytes persisted/logged. */
    static Stats scan(ByteBuffer source,int width,int height,int row,int pixel) {
        if(source==null||width<=0||height<=0||width>2048||height>1536||
           row<=0||pixel<=0||pixel>16)throw new IllegalArgumentException("plane shape");
        int pos=source.position(),lim=source.limit();
        long visible=(long)(width-1)*pixel+1;
        long extent=(long)(height-1)*row+visible;
        if(visible>row||extent>lim-pos||extent<=0)throw new IllegalArgumentException("plane extent");
        int dx=Math.max(1,width/48),dy=Math.max(1,height/36);
        long n=0,sum=0,sq=0;int lo=255,hi=0;
        for(int y=0;y<height;y+=dy)for(int x=0;x<width;x+=dx){
            int index=(int)(pos+(long)y*row+(long)x*pixel);
            int v=source.get(index)&255;
            n++;sum+=v;sq+=(long)v*v;lo=Math.min(lo,v);hi=Math.max(hi,v);
        }
        return new Stats(n,sum,sq,lo,hi);
    }
    static final class Frame {
        final long timestamp;final Stats y,u,v;
        Frame(long timestamp,Stats y,Stats u,Stats v){
            if(timestamp<=0||y==null||u==null||v==null)throw new IllegalArgumentException("frame");
            this.timestamp=timestamp;this.y=y;this.u=u;this.v=v;
        }
    }
    static final class Evidence {
        private final TreeMap<Long, Frame> images=new TreeMap<>();
        private final TreeMap<Long, Long> results=new TreeMap<>();
        private final HashSet<Long> seenImage=new HashSet<>(),seenResult=new HashSet<>(),seenNumber=new HashSet<>();
        private long minTs=Long.MAX_VALUE,maxTs;
        private long lastImageTs,lastResultTs,lastResultNumber=-1;
        private double minMean=Double.POSITIVE_INFINITY,maxMean=Double.NEGATIVE_INFINITY;
        int matched=0,textured=0;
        boolean sceneChanged=false,fail=false;
        private double minVar=Double.POSITIVE_INFINITY,maxVar=Double.NEGATIVE_INFINITY;
        void image(Frame frame){
            if(fail)return;
            if(frame.timestamp<=lastImageTs||!seenImage.add(frame.timestamp)||
               images.size()>=16||seenImage.size()>128){fail=true;return;}
            lastImageTs=frame.timestamp;
            images.put(frame.timestamp,frame);match(frame.timestamp);
        }
        void result(long timestamp,long number){
            if(fail)return;
            if(timestamp<=lastResultTs||number<=lastResultNumber||!seenResult.add(timestamp)||
               !seenNumber.add(number)||results.size()>=16||seenResult.size()>128){fail=true;return;}
            lastResultTs=timestamp;lastResultNumber=number;
            results.put(timestamp,number);match(timestamp);
        }
        private void match(long ts){
            Frame f=images.get(ts);Long number=results.get(ts);
            if(f==null||number==null)return;
            images.remove(ts);results.remove(ts);
            matched++;minTs=Math.min(minTs,ts);maxTs=Math.max(maxTs,ts);
            if(f.y.textured()){
                textured++;
                minMean=Math.min(minMean,f.y.average());maxMean=Math.max(maxMean,f.y.average());
                minVar=Math.min(minVar,f.y.variance());maxVar=Math.max(maxVar,f.y.variance());
                // More than trivial noise: user slowly changes the view of a test pattern.
                sceneChanged=(maxMean-minMean>=2.0||maxVar-minVar>=8.0);
            }
        }
        long spanNs(){return matched>1?maxTs-minTs:0;}
        boolean pass(){return !fail&&matched>=8&&textured>=4&&spanNs()>=500_000_000L&&sceneChanged;}
    }
}
