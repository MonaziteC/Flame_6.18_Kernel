# Flame audio HAL / ALSA agreement (engineering)

Baseline: `eda2fbeb48e0b25a10488ad10010caa8db62f167`. This is a
read-only follow-up, not an audio-driver or vendor change.

## Evidence on the test phone

The eda2fbe capture confirms ADSP running, card 0 (`Google-Pixel-4`),
MultiMedia1 and MultiMedia2 playback PCM 0/1, Top RX1 and Bottom RX2,
and digital/analogue settings 608/0 on each amplifier. Audio/effects HIDL
7.0 factories are registered. The old q6asm missing-DAI error no longer
blocks card enumeration. No playback was demonstrated; inactive TDM and
AMP switches at idle are not a fault by themselves. Do not treat the
registered HAL or the control values alone as proof of audible stereo or
access-flag locking.

Public **reference** only: [PixelOS 17 device pin `86de5f04`](https://github.com/its-hecker/pixelos_android_device_google_coral/tree/86de5f04/audio)
and [Google Flame mixer](https://android.googlesource.com/device/google/coral/+/refs/heads/main/audio/mixer_paths_iaxxx_flame.xml)
use tertiary TDM RX0, two channels, 32-bit back-end slots; deep-buffer
uses MultiMedia1 and low-latency uses MultiMedia5. Their speaker route
expects the downstream AMP switch and PCM gain control names, rather than
the mainline Top/Bottom names, and platform info expects the stock sound
card name and low-latency PCM 13. The actual modified vendor image may
differ; installed XML is itself not proof of the HAL's selected config.
Blind duplication of stock control names or arbitrary PCM IDs would not
establish a functioning route and could break safety guarantees.

## Read-only check, with the phone already booted

Run from PowerShell on the host, with ADB connected and Python 3 available:

```powershell
python .\audio_hal_preflight.py --adb .\adb.exe --phase idle
```

Start normal media playback using existing device content at the lowest
comfortable audible volume, without changing any mixer or gain. Run:

```powershell
python .\audio_hal_preflight.py --adb .\adb.exe --phase playback
```

If adb is on PATH, omit `--adb`. If card detection is ambiguous, use the
Flame card number printed from `/proc/asound/cards` with `--card N`.
No USB root request, test wave generation, writes, service restarts, gain
writes, SELinux changes or partition operations are performed. The script
reads only audio card/PCM controls and named vendor audio configurations;
outputs control names and relevant metadata, not full XML or logs.

## Interpretation and next step

* No running PCM while media is actually playing: investigate real vendor
  card recognition, low-latency/default PCM usecase and HAL open errors.
* Running PCM with RX0 route off: investigate the actual selected mixer XML
  speaker path and front-end routing. Missing controls are evidence of an
  interface mismatch, not evidence that aliasing every control will work.
* Running PCM, TDM route and both AMP switches on: assess physical balanced
  output, channel independence, XRUN/noise and thermal stability, without
  raising the existing 4.5V/1600mA/−26dB/0dB limits.
* The stock speaker gain interface must not be emulated or exposed for
  writes. The existing analogue and digital control locks remain mandatory.
  Do not change the sound-card identity or fabricate PCM13 to force legacy
  HAL selection without confirmed active config/usecase evidence.
* ADSP FastRPC/legacy RPC device ABI and SELinux are separate issues. This
  script changes neither. Do not create compatibility device nodes or
  modify permissions as a way to make sound appear functional.

The offline fixture test exercises the same CLI with representative card,
PCM, mixer and small XML files. It is not a real handset playback test.
