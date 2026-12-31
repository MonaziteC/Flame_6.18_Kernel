// SPDX-License-Identifier: Apache-2.0
package org.flame.yuvprobe;
import java.nio.ByteBuffer;
final class TestYuvProof {
    static int count;
    static void check(boolean b){count++;if(!b)throw new AssertionError("fixture "+count);}
    static void bad(Runnable r){try{r.run();throw new AssertionError("expected rejection");}catch(IllegalArgumentException ok){count++;}}
    static YuvProof.Stats makeStats(int delta){
        ByteBuffer b=ByteBuffer.allocate(64);
        for(int i=0;i<64;i++)b.put(i,(byte)(delta+(i%2)*32+50));
        return YuvProof.scan(b,8,8,8,1);
    }
    static YuvProof.Frame frame(long t,int delta){
        return new YuvProof.Frame(t,makeStats(delta),makeStats(0),makeStats(0));
    }
    public static void main(String[]args){
        ByteBuffer b=ByteBuffer.allocateDirect(64);
        b.position(3);b.limit(48);
        for(int y=0;y<4;y++)for(int x=0;x<4;x++)b.put(3+y*10+x*2,(byte)(x+y*4));
        YuvProof.Stats s=YuvProof.scan(b,4,4,10,2);
        check(s.n==16&&s.min==0&&s.max==15&&s.sum==120&&s.sq==1240);
        check(b.position()==3&&b.limit()==48);
        b.limit(39);bad(()->YuvProof.scan(b,4,4,10,2));
        bad(()->YuvProof.scan(b,4,4,6,2));bad(()->YuvProof.scan(b,4,4,10,0));
        bad(()->YuvProof.scan(b,0,4,10,2));bad(()->YuvProof.scan(b,4,4,Integer.MAX_VALUE,2));
        bad(()->YuvProof.scan(null,4,4,10,2));bad(()->frame(0,0));
        YuvProof.Evidence yes=new YuvProof.Evidence(),staticScene=new YuvProof.Evidence(),onlyImages=new YuvProof.Evidence();
        for(int i=0;i<8;i++){
            long t=1+(long)i*80_000_000L;
            // Actual proof accepts either arrival order, but matches exact timestamps.
            if((i&1)==0){yes.image(frame(t,i));yes.result(t,i);}
            else{yes.result(t,i);yes.image(frame(t,i));}
            staticScene.image(frame(t,0));staticScene.result(t,i);
            onlyImages.image(frame(t,i));
            if(i<7)check(!yes.pass());
        }
        check(yes.pass()&&yes.matched==8&&yes.spanNs()==560_000_000L&&yes.sceneChanged);
        check(!staticScene.pass()&&staticScene.matched==8&&!staticScene.sceneChanged);
        check(!onlyImages.pass()&&onlyImages.matched==0);
        YuvProof.Evidence wrong=new YuvProof.Evidence();wrong.image(frame(10,0));wrong.result(11,1);check(!wrong.pass()&&wrong.matched==0);
        wrong.image(frame(10,2));check(wrong.fail&&!wrong.pass());
        YuvProof.Evidence order=new YuvProof.Evidence();order.result(100,1);order.result(99,2);check(order.fail);
        YuvProof.Evidence duplicateNumber=new YuvProof.Evidence();duplicateNumber.result(10,1);duplicateNumber.result(20,1);check(duplicateNumber.fail);
        YuvProof.Evidence bounded=new YuvProof.Evidence();for(int i=0;i<17;i++)bounded.image(frame(i+1,0));check(bounded.fail);
        YuvProof.Evidence shortWindow=new YuvProof.Evidence();for(int i=0;i<8;i++){long t=i+1;shortWindow.image(frame(t,i));shortWindow.result(t,i);}check(!shortWindow.pass());
        System.out.println("PASS "+count+" host YUV extent/timestamp/real-proof-gate fixtures; SYNTHETIC ONLY");
    }
}
