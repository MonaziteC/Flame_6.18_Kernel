#!/usr/bin/env python3
"""Create reviewed R10 joint test from exact R9 HostFix2 and passive sensor helpers."""
import argparse,hashlib,json,pathlib as p
H=lambda b:hashlib.sha256(b).hexdigest()
def replace(s,a,b,n=1):
 assert s.count(a)==n, (a,s.count(a),n)
 return s.replace(a,b)
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--out',type=p.Path,required=True);ap.add_argument('--hostfix2',type=p.Path,required=True);ap.add_argument('--payload-lock',type=p.Path,required=True);a=ap.parse_args()
 o=a.out;h=a.hostfix2
 camera=(h/'Test-R9-Camera.ps1').read_bytes()
 assert H(camera)=='9882e1055723e46863df0201cbaa570e2fe60f99e7a586c7c88383ca1999cf64'
 cam=camera.replace(b'R9',b'R10').replace(b'r9',b'r10')
 (o/'Test-R10-Camera.ps1').write_bytes(cam); camsha=H(cam)
 raw=(h/'Test-R9-Venus.ps1').read_bytes()
 assert H(raw)=='236c9db44f280f4dd4319cc340145a42591f4a2c4d91d7c2a6bb01029f9fb208'
 s=raw.decode().replace('R9','R10').replace('r9','r10')
 s=replace(s,'$stage=\'preflight\'','$stage=\'preflight\';$sg=$null;$sgDone=$false;$motionCode=-1')
 s=replace(s,"Assert-Fields $m @('schema','reviewed','kernel_release','dt_mode','profile','files')","Assert-Fields $m @('schema','reviewed','kernel_release','dt_mode','profile','files','vendor_payloads')")
 s=replace(s,"'Venus/venus-firmware.sha256')\n Assert-Fields $m.files $paths","'Venus/venus-firmware.sha256','SensorGuard.ps1','R10-SensorIntegration.ps1','MotionStep.ps1','motion/flame-r10-motion')\n Assert-Fields $m.files $paths")
 s=replace(s,'9882e1055723e46863df0201cbaa570e2fe60f99e7a586c7c88383ca1999cf64',camsha,2)
 s=replace(s,f"'{camsha}' 26699",f"'{camsha}' {len(cam)}")
 s=replace(s,"Need ([double]::Parse($up[0],[Globalization.CultureInfo]::InvariantCulture) -ge 300) 'Wait at least five stable minutes in desktop'","Need ([double]::Parse($up[0],[Globalization.CultureInfo]::InvariantCulture) -gt 0) 'Invalid boot uptime' # 420s continuous passive guard below replaces an unobserved pre-wait")
 s=replace(s, ' foreach($k in @(\'registry_ready\',\'listener_registered\',\'ssc_ready\')){Need ((S "getprop vendor.flame.sensor.$k" "ssc-$k") -eq \'1\') "SSC $k not ready"}', ' foreach($k in @(\'registry_ready\',\'listener_registered\',\'ssc_ready\')){Need ((S "getprop vendor.flame.sensor.$k" "ssc-$k") -eq \'1\') "SSC $k not ready"}\n Need ((S \'getprop vendor.flame.sensor.first_hal_started\' \'ssc-first-hal-started\') -ceq \'1\') \'Sensor HAL startup unverified\'\n Need ((S \'getprop vendor.flame.sensor.recovery_attempted\' \'ssc-recovery-attempted\') -ceq \'0\') \'SSC recovery occurred on this boot; no Venus gate\'')
 anchor=" Step 'Confirm you heard working speaker sound, saw real motion/rotation sensor response, camera evidence was saved and all camera/video apps are CLOSED.'"
 pre=""" $stage='sensor-stability'
 . (Join-Path $root 'R10-SensorIntegration.ps1')
 Healthy;No-Early
 # Exact release-specific vendor hashes: pinned by external candidate-lock SHA.
 $vendorPaths=@($m.vendor_payloads.PSObject.Properties.Name)
 Need ($vendorPaths.Count -gt 0 -and $vendorPaths.Count -le 30) 'Missing or excessive exact vendor payload list'
 foreach($vp in $vendorPaths){Need ($vp -cmatch '^/vendor/[A-Za-z0-9_./@-]+$' -and $vp -notmatch '\\.\\.') 'Bad vendor path lock';$vh=[string]$m.vendor_payloads.PSObject.Properties[$vp].Value;Need ($vh -cmatch '^[0-9a-f]{64}$') 'Bad vendor payload SHA';Check-Hash $vp $vh}
 Step 'Observe SSC continuously for seven minutes (no additional root or module load).'
 $sensorGuardPath=Join-Path $root 'SensorGuard.ps1'
 $sg=Start-R10SensorGuard $sensorGuardPath (Join-Path $run 'sensor-guard') $adb $Serial $release.kernel_release $boot $systemPid 420
 Wait-R10SensorReady $sg
 $motionStepPath=Join-Path $root 'MotionStep.ps1';$motionPath=Join-Path $root 'motion/flame-r10-motion'
 & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $motionStepPath -Adb $adb -Serial $Serial -MotionBinary $motionPath -ExpectedSHA ([string]$m.files.'motion/flame-r10-motion') -OutputDir (Join-Path $run 'motion') -Reviewed
 $motionCode=$LASTEXITCODE
 Need (@(0,4) -contains $motionCode) 'Sensor sampling transport/identity/cleanup failure; no Venus action'
 if($motionCode -eq 4){Step 'Some physical sensor stimuli unproven; stability gate remains independently required.'}
 Same-Boot;Healthy;No-Early
"""
 s=replace(s,anchor,pre+anchor)
 old=" foreach($x in @(@('/vendor/lib64/libflame_chre_sdsp.so','e08dcf7bae7e41f74cda44e74c82e13460092bb4c908b723bebc2bf0dbea89d9'),@('/vendor/bin/flame_sscrpcd','992ddad87cf120d8c1d163536950f88537ab9badd89986d6573071805dfac184'))){Check-Hash $x[0] $x[1]}"
 s=replace(s,old," Check-Hash '/vendor/lib64/libflame_chre_sdsp.so' 'e08dcf7bae7e41f74cda44e74c82e13460092bb4c908b723bebc2bf0dbea89d9'")
 for phrase,stage in [("Healthy;No-Early;Check-Alerts 'before-gate'",'before-gate'),("Gate-Ready $true;Healthy;Check-Alerts 'after-gate'",'after-gate'),("Healthy;Check-Alerts 'after-core'",'after-core'),("Check-Alerts 'after-decoder'",'after-decoder'),("Check-Alerts 'after-native'",'after-native')]:
  s=replace(s,phrase,phrase+f"\n Request-R10SensorStage $sg '{stage}'")
 s=replace(s," $liveEnd=$live.Host.End(0,$true)"," Complete-R10SensorGuard $sg;$sgDone=$true\n $liveEnd=$live.Host.End(0,$true)")
 s=replace(s, " Step 'Optional: reopen original GCam normally, check preview, close; no concurrent native work or auto-launch. GCam crash is separate evidence, not hardware failure.'\n $cam=Read-Host 'Enter preview_ok, crash_or_fail, or skipped';if(@('preview_ok','crash_or_fail','skipped') -cnotcontains $cam){$cam='not_reported'}", " $cam='skipped_pretest_collected'")
 s=replace(s,"candidate_lock_sha256=$expected}","candidate_lock_sha256=$expected;motion_exit=$motionCode;sensor_stability='PASS_OBSERVED_WINDOW'}")
 s=replace(s,"} finally {\n Stop-Host $live","} finally {\n if(!$sgDone -and $null -ne $sg){Cancel-R10SensorGuard $sg}\n Stop-Host $live")
 assert "992ddad87" not in s and "Start-Process" not in s
 (o/'Test-R10-Venus.ps1').write_text(s)
 # All payloads locked by root externally published candidate SHA.
 base=json.loads((o/'release-lock.json').read_text())
 files={n:H((o/n).read_bytes()) for n in ('modules/flame_venus_gate.ko','modules/venus-core.ko','modules/venus-dec.ko','Venus/Probe-Venus.ps1','Venus/venus_probe','Venus/fixture.h264','Venus/venus-firmware.sha256','SensorGuard.ps1','R10-SensorIntegration.ps1','MotionStep.ps1','motion/flame-r10-motion')}
 payloads=json.loads(a.payload_lock.read_text())
 assert isinstance(payloads,dict) and payloads and all(k.startswith('/vendor/') and len(v)==64 for k,v in payloads.items())
 m={'schema':1,'reviewed':True,'kernel_release':base['kernel_release'],'dt_mode':'direct-disabled','profile':'456','files':files,'vendor_payloads':payloads}
 data=(json.dumps(m,indent=2)+'\n').encode();assert len(data)<8192;(o/'candidate-lock.json').write_bytes(data)
 print('camera',camsha,len(cam),'candidate',H(data),'outer',H((o/'Test-R10-Venus.ps1').read_bytes()))
if __name__=='__main__':main()
