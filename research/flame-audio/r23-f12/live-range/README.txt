Pixel 4 flame F12 + F7 temporary low-volume test
Extract the three executable files together next to adb.exe. Run Repair.cmd.
Close other players. Disconnect headphones, Bluetooth and USB audio. Keep the phone away from your ear.
Use normal ringer mode with Do Not Disturb off. Do not change volume during the test.
The helper requests the existing AudioSystem service to restore the observed missing ranges
for unmuted RING and MUSIC, then sets speaker indexes capped at 2/7 and 4/25 respectively.
Android settings are not edited. The policy changes may be reset by a server restart,
a framework volume update or reboot. Reboot to discard the temporary state.
No flash, root request, mixer access, HAL restart, SELinux or amplifier changes.
The local helper is deleted on exit. ADB interruption can prevent cleanup.
VERIFIED refers to policy state only. It does not mean the speaker has produced sound.
If STOP appears, keep the Flame-Repair-*.txt file. Do not bypass the checks.
