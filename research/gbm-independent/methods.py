# SPDX-License-Identifier: Apache-2.0
# Match the pinned V5 NDK signatures verbatim, including nullable types.
import re,sys
from pathlib import Path
methods={
'createLayer':'if(layers.size()>=1024)return fail(6); validated=false; *out=++serial; layers[serial]=Composition::INVALID;',
'destroyLayer':'validated=false; if(!layers.erase(in_layer))return fail(3);',
'executeCommands':'return execute(in_commands,out);',
'getDisplayConfigurations':'''DisplayConfiguration c{}; c.width=1080;c.height=2280;c.vsyncPeriod=period;
c.dpi.emplace();c.dpi->x=c.dpi->y=444;out->push_back(c);''',
'getDisplayAttribute':'''switch(in_attribute){
case DisplayAttribute::WIDTH:*out=1080;break;
case DisplayAttribute::HEIGHT:*out=2280;break;
case DisplayAttribute::VSYNC_PERIOD:*out=period;break;
case DisplayAttribute::DPI_X:case DisplayAttribute::DPI_Y:*out=444000;break;
case DisplayAttribute::CONFIG_GROUP:*out=0;break;
default:return fail(8);}''',
'getDisplayConfigs':'out->push_back(0);',
'getColorModes':'out->push_back(ColorMode::NATIVE);',
'getRenderIntents':'out->push_back(RenderIntent::COLORIMETRIC);',
'getDisplayConnectionType':'*out=DisplayConnectionType::INTERNAL;',
'getDisplayName':'*out="Flame";',
'getDisplayVsyncPeriod':'*out=period;',
'getDisplayPhysicalOrientation':'*out={};',
'registerCallback':'''if(!in_callback)return fail(4);
callback=in_callback; wake.notify_all(); guard.unlock();
return in_callback->onHotplugEvent(0,common::DisplayHotplugEvent::CONNECTED);''',
'setClientTargetSlotCount':'''if(in_clientTargetSlotCount<1||in_clientTargetSlotCount>64)return fail(4);
slots.resize(in_clientTargetSlotCount);''',
'setVsyncEnabled':'vsync=in_enabled; wake.notify_all();',
'setPowerMode':'if(in_mode!=PowerMode::ON&&in_mode!=PowerMode::OFF)return fail(8); powered=in_mode==PowerMode::ON;wake.notify_all();',
'setColorMode':'if(in_mode!=ColorMode::NATIVE||in_intent!=RenderIntent::COLORIMETRIC)return fail(8);',
'setContentType':'if(in_type!=ContentType::NONE)return fail(8);',
'setActiveConfig':'',
'setActiveConfigWithConstraints':'*out={};out->newVsyncAppliedTimeNanos=in_vsyncPeriodChangeConstraints.desiredTimeNanos;',
}
for m in 'getMaxLayerPictureProfiles getActiveConfig getMaxVirtualDisplayCount getPerFrameMetadataKeys getSupportedContentTypes getDisplayCapabilities getHdrCapabilities getOverlaySupport getHdrConversionCapabilities getDisplayDecorationSupport'.split():
    methods[m]='*out={};'
src=Path(sys.argv[1]).read_text()
found=set()
for name,args in re.findall(r'virtual (?:[:\w]+::)?ScopedAStatus (\w+)\(([^;]*)\)\s*(?:override\s*)?=\s*0;',src):
    if name in ('getInterfaceVersion','getInterfaceHash'):continue
    found.add(name)
    print('Status',name+'('+args.replace('_aidl_return','out')+') override {')
    print('std::unique_lock guard(mu);')
    if ' in_display,' in args or args.endswith(' in_display'): print('if(in_display!=0)return fail(2);')
    if ' in_config,' in args or args.endswith(' in_config'): print('if(in_config!=0)return fail(1);')
    print(methods.get(name,'return fail(8);'),'return Status::ok();}')
assert not methods.keys()-found, methods.keys()-found
