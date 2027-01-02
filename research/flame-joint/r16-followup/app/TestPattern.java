package org.flame.r16.encoder;
import java.nio.ByteBuffer;
public class TestPattern{
 public static void main(String[] args){
  int n=0;
  for(int w:new int[]{640,1280})for(int step:new int[]{1,2})for(int i=0;i<24;i++){
   int h=w==640?480:720;
   for(int k=0;k<3;k++){
    int x=k==0?w:w/2,y=k==0?h:h/2;
    int pitch=k==0?1:step,row=x*pitch+9;
    ByteBuffer b=ByteBuffer.allocate(row*y+2);b.position(2);
    Pattern.put(b,x,y,row,pitch,k,i);
    for(int r=0;r<y;r++)for(int a=0;a<x;a++){
     int expect=k==0?48+64*(a*2/x)+40*(r*2/y)+3*i:96+48*(k==1?a*2/x:r*2/y);
     if((b.get(2+r*row+a*pitch)&255)!=expect)throw new AssertionError();
    }
    n++;
   }
  }
  try{Pattern.put(ByteBuffer.allocate(2),2,2,2,1,0,0);throw new AssertionError();}catch(IllegalArgumentException good){}
  System.out.println(n+" planes verified and short plane refused");
 }
}
