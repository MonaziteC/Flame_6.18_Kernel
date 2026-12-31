#include <jni.h>
#include <stdint.h>
static int sat(int k){return k<0?0:k>255?255:k;}
static int valid(int w,int h,int row,int stride,jlong n){
 return row>0 && stride>0 && stride<=8 && row>=(w-1)*stride+1 &&
        (jlong)(h-1)*row+(w-1)*stride<n;
}
static void rgb(int w,int h,const uint8_t *y,int yr,int ys,const uint8_t *u,int ur,int us,const uint8_t *v,int vr,int vs,jint *dest,const jint *tone,int du,int dv){
 for(int j=0;j<h;j++){
  const uint8_t *l=y+(jlong)j*yr,*cb=u+(jlong)(j/2)*ur,*cr=v+(jlong)(j/2)*vr;
  for(int i=0;i<w;i+=2){
   int b=cb[i/2*us]-128-du,r=cr[i/2*vs]-128-dv;
   for(int x=i;x<i+2;x++){
    int p=tone[l[x*ys]];
    *dest++=0xff000000u|(sat((p+409*r)>>8)<<16)|(sat((p-100*b-208*r)>>8)<<8)|sat((p+516*b)>>8);
   }
  }
 }
}
JNIEXPORT jboolean JNICALL Java_org_flame_flow_Main_convert(JNIEnv *e,jclass c,jint w,jint h,jobject y,jint yr,jint ys,jobject u,jint ur,jint us,jobject v,jint vr,jint vs,jintArray dst,jintArray table,jint du,jint dv){
 (void)c;
 if(w<2||w>4096||h<2||h>4096||(w|h)&1||(*e)->GetArrayLength(e,dst)<w*h)return 0;
 if(!valid(w,h,yr,ys,(*e)->GetDirectBufferCapacity(e,y))||
    !valid(w/2,h/2,ur,us,(*e)->GetDirectBufferCapacity(e,u))||
    !valid(w/2,h/2,vr,vs,(*e)->GetDirectBufferCapacity(e,v)))return 0;
 uint8_t *a=(*e)->GetDirectBufferAddress(e,y),*b=(*e)->GetDirectBufferAddress(e,u),*d=(*e)->GetDirectBufferAddress(e,v);
 if(!a||!b||!d)return 0;
 jint tone[256]; if((*e)->GetArrayLength(e,table)!=256)return 0; (*e)->GetIntArrayRegion(e,table,0,256,tone);
 jint *p=(*e)->GetPrimitiveArrayCritical(e,dst,0);
 if(!p)return 0;
 rgb(w,h,a,yr,ys,b,ur,us,d,vr,vs,p,tone,du,dv);
 (*e)->ReleasePrimitiveArrayCritical(e,dst,p,0);return 1;
}
