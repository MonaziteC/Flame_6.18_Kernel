package org.flame.r16.pair;
import java.util.HashSet;
final class Match {
    private final HashSet<Long> frames=new HashSet<>();
    private long result, jpeg, last;
    int count(){return frames.size();}
    void frame(long t){
        if(t<=last || frames.size()>=180)throw new IllegalStateException("stale YUV or frame limit");
        frames.add(t); last=t;
    }
    void jpeg(long t){
        if(t<=0 || jpeg!=0)throw new IllegalStateException("bad JPEG timestamp");
        jpeg=t;
    }
    void result(long t){
        if(t<=0 || result!=0)throw new IllegalStateException("bad still result");
        result=t;
    }
    boolean matched(){
        if(result!=0 && jpeg!=0 && result!=jpeg)throw new IllegalStateException("timestamp mismatch");
        return result!=0 && result==jpeg && frames.contains(result);
    }
}
