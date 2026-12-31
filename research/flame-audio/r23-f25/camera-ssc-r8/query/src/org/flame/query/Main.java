package org.flame.query;

import java.lang.reflect.*;
import java.util.*;

/** Read-only public Camera2/codec/profile questions. No openCamera, codec creation,
 * surface, image request, permissions, package installation, or system writes.
 * Reflection bootstraps a shell Context without bundling platform jars.
 */
public final class Main {
    private static final String CAM = "android.hardware.camera2.CameraCharacteristics";
    private static final String MAP = "android.hardware.camera2.params.StreamConfigurationMap";
    private static final String CODEC = "android.media.MediaCodecInfo";
    private static final String CAP = CODEC + "$CodecCapabilities";
    private static final String VID = CODEC + "$VideoCapabilities";
    private static final TreeMap<String,int[]> sizes = new TreeMap<String,int[]>();
    private static final TreeSet<Integer> rates = new TreeSet<Integer>();
    private static final Map<String,Set<String>> maps = new LinkedHashMap<String,Set<String>>();
    private static final Map<String,Set<String>> byCamera = new LinkedHashMap<String,Set<String>>();
    private static final int MAX_CAMERAS=8, MAX_SIZES=64, MAX_CODECS=32;
    private static Object context;

    static Class<?> cls(String name) throws Exception {return Class.forName(name);}
    static Object call(String cls,Object target,String method,Class<?>[] types,Object... args) throws Exception {
        try {return Class.forName(cls).getMethod(method,types).invoke(target,args);}
        catch (InvocationTargetException e) {Throwable c=e.getCause();if(c instanceof Exception)throw (Exception)c;throw e;}
    }
    static Object no(String cls,Object target,String method)throws Exception{return call(cls,target,method,new Class<?>[0]);}
    static Object make(String cls,Class<?>[] types,Object... args)throws Exception{return Class.forName(cls).getConstructor(types).newInstance(args);}
    static String clean(Object s){String x=String.valueOf(s).replace("\r"," ").replace("\n"," ").replace("\t"," ");return x.length()>1100?x.substring(0,1100)+"[capped]":x;}
    static void out(String key,Object value){System.out.println(key+"="+clean(value));}
    static void fail(String key,Throwable t){if(t instanceof InvocationTargetException&&t.getCause()!=null)t=t.getCause();out(key,"UNAVAILABLE "+t.getClass().getName()+": "+String.valueOf(t.getMessage()));}
    static String fmt(Object v) {
        if(v==null)return "null";
        Class<?> c=v.getClass();
        if(c.isArray()){
            int n=Array.getLength(v);List<String> a=new ArrayList<String>();
            for(int i=0;i<Math.min(n,96);i++)a.add(fmt(Array.get(v,i)));
            if(n>96)a.add("... "+(n-96)+" more");
            return a.toString();
        }
        if(v instanceof Collection){
            List<String>a=new ArrayList<String>();int n=0;
            for(Object x:(Collection<?>)v){if(n++>=128){a.add("...");break;} a.add(fmt(x));}
            return a.toString();
        }
        if(c.getName().contains("$Key")){
            try{return String.valueOf(c.getMethod("getName").invoke(v));}catch(Exception ignored){}
        }
        return String.valueOf(v);
    }
    static String value(Object o,String cls,String name){
        try{return fmt(no(cls,o,name));}catch(Exception e){return "UNAVAILABLE:"+e.getClass().getSimpleName();}
    }
    static void bootContext() {
        try {
            String looper="android.os.Looper";
            if(no(looper,null,"myLooper")==null)no(looper,null,"prepareMainLooper");
            Object at=no("android.app.ActivityThread",null,"currentActivityThread");
            if(at==null)at=no("android.app.ActivityThread",null,"systemMain");
            Object sys=no("android.app.ActivityThread",at,"getSystemContext");
            context=call("android.content.Context",sys,"createPackageContext",new Class<?>[]{String.class,int.class},"com.android.shell",0);
            out("context.package",no("android.content.Context",context,"getPackageName"));
            out("context.uid",no("android.os.Process",null,"myUid"));
        } catch(Throwable e){fail("context",e);}
    }
    static int[] dim(Object s)throws Exception{return new int[]{((Number)no("android.util.Size",s,"getWidth")).intValue(),((Number)no("android.util.Size",s,"getHeight")).intValue()};}
    static String dkey(int[] d){return d[0]+"x"+d[1];}
    static Set<String> addSizes(String key,Object ar,boolean candidate)throws Exception{
        Set<String> keep=new LinkedHashSet<String>();
        if(ar==null){out(key,"null");maps.put(key,keep);return keep;}
        int n=Array.getLength(ar);
        for(int i=0;i<Math.min(n,MAX_SIZES);i++){
            int[] d=dim(Array.get(ar,i));if(d[0]<=0||d[1]<=0)continue;String k=dkey(d);keep.add(k);
            if(candidate&&sizes.size()<MAX_SIZES)sizes.put(k,d);
        }
        out(key,"count:"+n+" sizes:"+keep.toString()+(n>MAX_SIZES?" [capped]":""));maps.put(key,keep);return keep;
    }
    static void ae(Object a){
        if(a==null||!a.getClass().isArray())return;
        for(int i=0;i<Array.getLength(a)&&i<32;i++){
            Object r=Array.get(a,i);
            try{for(String m:new String[]{"getLower","getUpper"}){Object x=no("android.util.Range",r,m);if(x instanceof Number){int f=((Number)x).intValue();if(f>=1&&f<=120)rates.add(f);}}}catch(Exception ignored){}
        }
    }
    static void keyList(String id,Object c,String method) {
        try{Object list=no(CAM,c,method);if(list==null){out("camera."+id+"."+method,"null");return;}
            List<String> names=new ArrayList<String>();
            for(Object o:(Iterable<?>)list){try{names.add(String.valueOf(o.getClass().getMethod("getName").invoke(o)));}catch(Exception e){names.add(fmt(o));}}
            Collections.sort(names);out("camera."+id+"."+method,"count:"+names.size());for(String n:names)out("camera."+id+"."+method+".key",n);
        }catch(Throwable e){fail("camera."+id+"."+method,e);}
    }
    static void queryCamera(String id,Object c) {
        final String base="camera."+id+".";
        try {
            List<?> keys=(List<?>)no(CAM,c,"getKeys");
            Object map=null;
            for(Object k:keys){
                String name=String.valueOf(k.getClass().getMethod("getName").invoke(k));
                out(base+"characteristicKey",name);
                if(!name.startsWith("android."))continue; // names-only for vendor entries
                try {
                    Object val=call(CAM,c,"get",new Class<?>[]{cls(CAM+"$Key")},k);
                    if(name.equals("android.scaler.streamConfigurationMap"))map=val;
                    else if(name.equals("android.control.aeAvailableTargetFpsRanges")){ae(val);out(base+name,fmt(val));}
                    else if(name.matches("android\\.(sensor|lens|flash|control|request|info|logicalMultiCamera|jpeg|scaler|statistics|distortionCorrection|colorCorrection|noiseReduction|sync|tonemap|edge)\\..+")&&!name.contains("availableStreamConfigurations")&&!name.contains("availableMinFrameDurations")&&!name.contains("availableStallDurations"))out(base+name,fmt(val));
                }catch(Throwable e){fail(base+name,e);}
            }
            if(map==null){
                Field f=cls(CAM).getField("SCALER_STREAM_CONFIGURATION_MAP");
                map=call(CAM,c,"get",new Class<?>[]{cls(CAM+"$Key")},f.get(null));
            }
            if(map==null){out(base+"StreamConfigurationMap","null");return;}
            queryMap(id,map);
        } catch(Throwable e){fail(base+"characteristics",e);}
        for(String m:new String[]{"getAvailableCaptureRequestKeys","getAvailableCaptureResultKeys","getAvailableSessionKeys","getAvailablePhysicalCameraRequestKeys"})keyList(id,c,m);
        out(base+"physicalIds",value(c,CAM,"getPhysicalCameraIds"));
    }
    static void queryMap(String id,Object map) {
        final String base="camera."+id+".";
        try {
            int[] outputs=(int[])no(MAP,map,"getOutputFormats");
            out(base+"outputFormats",fmt(outputs));out(base+"inputFormats",value(map,MAP,"getInputFormats"));
            for(int format:outputs){
                if(format!=34&&format!=35&&format!=256&&format!=32&&format!=37&&format!=33)continue;
                String fk=base+"format."+format;
                try{
                    Object ar=call(MAP,map,"getOutputSizes",new Class<?>[]{int.class},format);
                    Set<String> result=addSizes(fk,ar,format==34||format==35);
                    if(format==34)byCamera.put(id,result);
                    if(ar!=null)for(int i=0;i<Array.getLength(ar)&&i<MAX_SIZES;i++){
                        Object sz=Array.get(ar,i);String k=fk+"."+dkey(dim(sz));
                        try{out(k+".minFrameNs",call(MAP,map,"getOutputMinFrameDuration",new Class<?>[]{int.class,cls("android.util.Size")},format,sz));}catch(Throwable e){fail(k+".minFrameNs",e);}
                        try{out(k+".stallNs",call(MAP,map,"getOutputStallDuration",new Class<?>[]{int.class,cls("android.util.Size")},format,sz));}catch(Throwable e){fail(k+".stallNs",e);}
                    }
                    try{addSizes(fk+".highResolution",call(MAP,map,"getHighResolutionOutputSizes",new Class<?>[]{int.class},format),false);}catch(Throwable e){fail(fk+".highResolution",e);}
                }catch(Throwable e){fail(fk,e);}
            }
        }catch(Throwable e){fail(base+"formatInfo",e);}
        for(String cl:new String[]{"android.graphics.SurfaceTexture","android.view.SurfaceHolder","android.media.MediaRecorder","android.media.MediaCodec","android.media.ImageReader"}){
            final String k=base+"class."+cl.substring(cl.lastIndexOf('.')+1);
            try{
                Class<?> c=cls(cl);Object ar=call(MAP,map,"getOutputSizes",new Class<?>[]{Class.class},c);
                addSizes(k,ar,true);
                if(ar!=null)for(int i=0;i<Array.getLength(ar)&&i<MAX_SIZES;i++){
                    Object sz=Array.get(ar,i);String name=k+"."+dkey(dim(sz));
                    try{out(name+".minFrameNs",call(MAP,map,"getOutputMinFrameDuration",new Class<?>[]{Class.class,cls("android.util.Size")},c,sz));}catch(Throwable e){fail(name+".minFrameNs",e);}
                }
            }catch(Throwable e){fail(k,e);}
        }
        try{
            Object hs=no(MAP,map,"getHighSpeedVideoSizes");addSizes(base+"highSpeed",hs,false);
            if(hs!=null)for(int i=0;i<Array.getLength(hs)&&i<MAX_SIZES;i++){
                Object sz=Array.get(hs,i);out(base+"highSpeed."+dkey(dim(sz)),fmt(call(MAP,map,"getHighSpeedVideoFpsRangesFor",new Class<?>[]{cls("android.util.Size")},sz)));
            }
        }catch(Throwable e){fail(base+"highSpeed",e);}
        Set<String> both=null;
        for(String c:new String[]{"SurfaceTexture","SurfaceHolder","MediaRecorder","MediaCodec"}){
            Set<String> a=maps.get(base+"class."+c);
            if(a==null){both=null;break;}
            if(both==null)both=new LinkedHashSet<String>(a);else both.retainAll(a);
        }
        out(base+"all_four_public_class_intersection",both==null?"UNAVAILABLE":both);
    }
    static void features(){
        if(context==null)return;
        try{
            Object pm=no("android.content.Context",context,"getPackageManager");
            final String cls="android.content.pm.PackageManager";
            for(String s:new String[]{"android.hardware.camera","android.hardware.camera.any","android.hardware.camera.front","android.hardware.camera.flash","android.hardware.camera.autofocus","android.hardware.camera.level.full","android.hardware.camera.capability.raw","android.hardware.camera.capability.manual_sensor","android.hardware.camera.capability.manual_post_processing","android.hardware.camera.concurrent"}){
                out("feature."+s,call(cls,pm,"hasSystemFeature",new Class<?>[]{String.class},s));
            }
        }catch(Throwable e){fail("features",e);}
    }
    static String[] cameras(){
        if(context==null){out("camera.list","UNAVAILABLE no shell context");return new String[0];}
        try{
            Object m=call("android.content.Context",context,"getSystemService",new Class<?>[]{String.class},"camera");
            String[] ids=(String[])no("android.hardware.camera2.CameraManager",m,"getCameraIdList");
            out("camera.ids",fmt(ids));
            for(int i=0;i<Math.min(ids.length,MAX_CAMERAS);i++){
                String id=ids[i];try{queryCamera(id,call("android.hardware.camera2.CameraManager",m,"getCameraCharacteristics",new Class<?>[]{String.class},id));}catch(Throwable e){fail("camera."+id,e);}
            }
            return ids;
        }catch(Throwable e){fail("camera.list",e);return new String[0];}
    }
    static void profiles(String[] cameras){
        final String cp="android.media.CamcorderProfile";
        final Set<String> qs=new LinkedHashSet<String>(Arrays.asList("QUALITY_LOW","QUALITY_HIGH","QUALITY_QCIF","QUALITY_CIF","QUALITY_480P","QUALITY_720P","QUALITY_1080P","QUALITY_QVGA","QUALITY_2160P","QUALITY_VGA","QUALITY_4KDCI","QUALITY_QHD","QUALITY_2K","QUALITY_8KUHD","QUALITY_HIGH_SPEED_LOW","QUALITY_HIGH_SPEED_HIGH","QUALITY_HIGH_SPEED_480P","QUALITY_HIGH_SPEED_720P","QUALITY_HIGH_SPEED_1080P","QUALITY_HIGH_SPEED_2160P"));
        for(String id:cameras)for(String q:qs){
            String key="profile."+id+"."+q;
            try{
                int quality=cls(cp).getField(q).getInt(null);
                out(key+".quality",quality);
                if(id.matches("[0-9]{1,8}")){
                    int cid=Integer.parseInt(id);boolean has=(Boolean)call(cp,null,"hasProfile",new Class<?>[]{int.class,int.class},cid,quality);
                    out(key+".has",has);
                    if(has){Object p=call(cp,null,"get",new Class<?>[]{int.class,int.class},cid,quality);
                        for(String n:new String[]{"videoCodec","videoFrameWidth","videoFrameHeight","videoFrameRate","videoBitRate","fileFormat"})out(key+".legacy."+n,p.getClass().getField(n).get(p));
                    }
                }
                try{
                    Object ep=call(cp,null,"getAll",new Class<?>[]{String.class,int.class},id,quality);
                    if(ep==null){out(key+".getAll","null");continue;}
                    List<?> a=(List<?>)no("android.media.EncoderProfiles",ep,"getVideoProfiles");out(key+".getAll.count",a.size());
                    int i=0;for(Object p:a){if(i>=12)break;
                        String k=key+".getAll."+i+++".";
                        for(String n:new String[]{"getMediaType","getCodec","getWidth","getHeight","getFrameRate","getBitrate","getProfile","getBitDepth","getChromaSubsampling","getHdrFormat"})out(k+n,value(p,"android.media.EncoderProfiles$VideoProfile",n));
                    }
                }catch(Throwable e){fail(key+".getAll",e);}
            }catch(Throwable e){fail(key,e);}
        }
    }
    static void codecSummary(){
        rates.addAll(Arrays.asList(18,24,25,30,60));
        for(int[]d:new int[][]{{320,240},{640,480},{960,540},{1024,768},{1280,720},{1280,960},{1440,1080},{1920,1080},{1920,1440},{4024,3024},{4032,3024}})sizes.put(dkey(d),d);
        out("codec.queryRates",rates);out("codec.querySizes",sizes.keySet());
        try {
            Object list=make("android.media.MediaCodecList",new Class<?>[]{int.class},0); // REGULAR_CODECS: exact application selection order, metadata only
            out("codec.listType","REGULAR_CODECS=0");Map<String,String> firstHw=new LinkedHashMap<String,String>();Set<String> unknownHw=new LinkedHashSet<String>();
            Object infos=no("android.media.MediaCodecList",list,"getCodecInfos");int queried=0;
            for(int i=0;i<Array.getLength(infos);i++){
                Object c=Array.get(infos,i);
                if(!(Boolean)no(CODEC,c,"isEncoder"))continue;
                String name=(String)no(CODEC,c,"getName");
                String[] types=(String[])no(CODEC,c,"getSupportedTypes");
                boolean video=false;for(String mime:types)if(mime.startsWith("video/"))video=true;
                if(!video)continue;
                String hardware=value(c,CODEC,"isHardwareAccelerated");String order="codec.regular.index."+i+".";
                out(order+"name",name);out(order+"hardware",hardware);out(order+"types",fmt(types));
                for(String mime:types){
                    if(!mime.equalsIgnoreCase("video/avc")&&!mime.equalsIgnoreCase("video/hevc"))continue;
                    String mt=mime.toLowerCase(Locale.ROOT);
                    if(!firstHw.containsKey(mt)){
                        if("true".equals(hardware))firstHw.put(mt,name+" index="+i);
                        else if(!"false".equals(hardware))unknownHw.add(mt);
                    }
                    if(queried>=MAX_CODECS)continue;
                    queried++;String k="codec."+name+"."+mime+".";
                    try{
                        Object caps=call(CODEC,c,"getCapabilitiesForType",new Class<?>[]{String.class},mime);
                        out(k+"hardware",hardware);out(k+"regularIndex",i);out(k+"software",value(c,CODEC,"isSoftwareOnly"));out(k+"vendor",value(c,CODEC,"isVendor"));out(k+"canonical",value(c,CODEC,"getCanonicalName"));out(k+"alias",value(c,CODEC,"isAlias"));
                        Object vc=no(CAP,caps,"getVideoCapabilities");if(vc==null){out(k+"videoCapabilities","null");continue;}
                        for(String m:new String[]{"getSupportedWidths","getSupportedHeights","getWidthAlignment","getHeightAlignment","getSupportedFrameRates","getBitrateRange","getSupportedPerformancePoints"})out(k+m,value(vc,VID,m));
                        try{out(k+"colorFormats",fmt(caps.getClass().getField("colorFormats").get(caps)));Object pl=caps.getClass().getField("profileLevels").get(caps);
                            out(k+"profileLevels.length",Array.getLength(pl));List<String> lv=new ArrayList<String>();for(int j=0;j<Array.getLength(pl)&&j<32;j++){Object x=Array.get(pl,j);lv.add(x.getClass().getField("profile").get(x)+"/"+x.getClass().getField("level").get(x));}out(k+"profileLevels",lv);
                        }catch(Throwable e){fail(k+"caps",e);}
                        for(Map.Entry<String,int[]> item:sizes.entrySet()){
                            int[] d=item.getValue();
                            try{
                                boolean size=(Boolean)call(VID,vc,"isSizeSupported",new Class<?>[]{int.class,int.class},d[0],d[1]);List<Integer> ok=new ArrayList<Integer>(),unknown=new ArrayList<Integer>();
                                if(size)for(int f:rates){try{if((Boolean)call(VID,vc,"areSizeAndRateSupported",new Class<?>[]{int.class,int.class,double.class},d[0],d[1],(double)f))ok.add(f);}catch(Throwable e){unknown.add(f);}}
                                out(k+item.getKey(),"size="+size+" fps="+ok+" unknownRates="+unknown);
                            }catch(Throwable e){fail(k+item.getKey(),e);}
                        }
                    }catch(Throwable e){fail(k,e);}
                }
            }
            for(String mt:new String[]{"video/avc","video/hevc"}){
                String answer=firstHw.containsKey(mt)?firstHw.get(mt):"none";
                if(unknownHw.contains(mt))answer="UNCERTAIN earlier encoder hardware query unavailable; later candidate="+answer;
                out("codec.firstHardware."+mt,answer);
            }
            out("codec.avcHevcEncoderMimesQueried",queried);
        }catch(Throwable e){fail("codec.list",e);}
    }
    public static void main(String[] args){
        out("query.begin","public metadata only; no camera or encoder created");
        try {bootContext();features();String[] id=cameras();profiles(id);codecSummary();}
        catch(Throwable e){fail("query",e);}
        out("query.end","metadata-only query completed");
        System.out.flush();System.exit(0);
    }
}

