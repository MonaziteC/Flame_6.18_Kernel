package org.flame.r16.encoder;
import java.nio.ByteBuffer;

final class Pattern {
    static void put(ByteBuffer buffer,int width,int height,int row,int step,int plane,int frame) {
        ByteBuffer b=buffer.slice();
        long span=(width-1L)*step+1;
        if (width<2||height<2||step<1||row<span||(height-1L)*row+span>b.remaining()
                ||b.isReadOnly()||frame<0||frame>=24||plane<0||plane>2)
            throw new IllegalArgumentException("invalid writable YUV plane");
        for(int y=0;y<height;y++) {
            int base=plane==0?48+(y>=height/2?40:0)+3*frame:
                96+(plane==2&&y>=height/2?48:0);
            int inc=plane==0?64:plane==1?48:0;
            for(int x=0;x<width;x++)
                b.put(y*row+x*step,(byte)(base+(x>=width/2?inc:0)));
        }
    }
    static long pts(int n){ return 1000000L+n*33333L; }
}
