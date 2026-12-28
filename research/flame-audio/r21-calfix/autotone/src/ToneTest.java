package org.flame.r21.audiocheck;
class ToneTest {
 public static void main(String[] args){
  short[] s=Tone.samples();int peak=0;
  if(s.length!=768000)throw new AssertionError();
  for(int i=0;i<s.length;i+=2){
   if(s[i]!=s[i+1] || (i/2%48000>=33600 && s[i]!=0))throw new AssertionError();
   peak=Math.max(peak,Math.abs(s[i]));
  }
  if(peak!=512)throw new AssertionError();
  System.out.println("PASS 384000 stereo frames peak=512");
 }
}
