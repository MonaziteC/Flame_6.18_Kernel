#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read-only Pixel 4 ALSA/Android audio compatibility preflight.

This does not enable a route, change gain, request root, restart services, open
PCM, or modify the handset. Run once idle and again during quiet normal media
playback. The XMLs are candidates; an installed file is not proof that the HAL
selected it. A running PCM is not proof of audible stereo.
"""
import argparse
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

XMLS = {
    'mixer': ('mixer_paths_iaxxx_flame.xml', 'mixer_paths.xml'),
    'platform': ('audio_platform_info_iaxxx_flame.xml', 'audio_platform_info.xml'),
    'policy': ('audio_policy_configuration.xml',),
}
ROUTES = ('speaker', 'speaker-safe', 'deep-buffer-playback speaker',
          'low-latency-playback speaker', 'audio-ull-playback speaker',
          'mmap-playback speaker')
SAFETY = ('Top Digital PCM Volume', 'Top Analog PCM Volume',
          'Bottom Digital PCM Volume', 'Bottom Analog PCM Volume')
AMP_ABI = (('AMP Enable Switch', 'Top AMP Enable Switch'),
           ('R AMP Enable Switch', 'Bottom AMP Enable Switch'))


def amp_switches(ctl):
    # Each physical switch must have exactly one name, never two aliases.
    found = [tuple(n for n in family if n in ctl) for family in AMP_ABI]
    return tuple(names[0] for names in found) if all(len(n) == 1 for n in found) else ()


def cards(text):
    return {int(i): f'{short} {identity}' for i, short, identity in re.findall(
        r'^\s*(\d+)\s+\[([^]]+)\]\s*:\s*(.*)$', text, re.M)}


def pcms(text, card):
    return {int(pcm): name.strip() for idx, pcm, name, count in re.findall(
        r'^\s*(\d+)-(\d+):\s*([^:]+):.*?\bplayback\s+(\d+)', text, re.M)
            if int(idx) == card and int(count) > 0}


def controls(text):
    found = {}
    for line in text.splitlines():
        # tinymix pads the control name; values can contain spaces (Zero Fill).
        m = re.match(r'^\s*\d+\s+\S+\s+\d+\s+(.+?)\s{2,}(.+?)\s*$', line)
        if m:
            name, value = m.groups()
            found[name.strip()] = value.strip()
    return found


def xml(data):
    if not data or len(data) > 2_000_000 or b'<!DOCTYPE' in data.upper():
        return None
    try:
        return ET.fromstring(data)
    except ET.ParseError:
        return None


def route_controls(root, route):
    paths = {n.get('name'): n for n in root.findall('path')}
    seen, names = set(), set()
    if route not in paths:
        return None

    def visit(name):
        if name in seen or name not in paths:
            return
        seen.add(name)
        for node in paths[name]:
            if node.tag == 'ctl' and node.get('name'):
                names.add(node.get('name'))
            elif node.tag == 'path':
                visit(node.get('name'))
    visit(route)
    return names


def describe(cards_found, pcm, ctl, status, roots, phase):
    print('ALSA playback PCM:', ', '.join(f'{i}={n}' for i, n in sorted(pcm.items())) or 'unavailable')
    amps = amp_switches(ctl)
    for name in (*SAFETY, 'Top Channel Mux', 'Bottom Channel Mux',
                 *(amps or tuple(n for family in AMP_ABI for n in family)),
                 'Top BOOST Enable Switch', 'Bottom BOOST Enable Switch',
                 'TERT_TDM_RX_0 Audio Mixer MultiMedia1', 'TERT_TDM_RX_0 Audio Mixer MultiMedia2',
                 'TERT_TDM_RX_0 Audio Mixer MultiMedia5'):
        print(f'  {name}: {ctl.get(name, "unavailable")}')
    if not amps:
        print('AMP switch ABI missing or ambiguous; cannot confirm both routes.')
    expected = dict(zip(SAFETY, ('608', '0', '608', '0')))
    if all(ctl.get(n) == v for n, v in expected.items()):
        print('Safety values: expected 608/0 on both; read-only ABI access flags not verified.')
    else:
        print('Safety values: missing or unexpected; stop playback if any limit looks wrong.')
    root = roots.get('platform')
    if root is not None:
        expected_name = root.find('.//param[@key="snd_card_name"]')
        if expected_name is not None and expected_name.get('value'):
            name = expected_name.get('value')
            print(f'Platform card name: {name}; matches observed: {any(name in v for v in cards_found.values())}')
        for item in root.findall('.//pcm_ids/usecase'):
            name, number = item.get('name', ''), item.get('id', '')
            if item.get('type') == 'out' and 'PLAYBACK' in name and number.isdigit():
                print(f'  {name}: PCM {number}; present: {int(number) in pcm}')
    root = roots.get('mixer')
    if root is not None:
        for route in ROUTES:
            wanted = route_controls(root, route)
            if wanted is None:
                continue
            # Never report stock gain values or emulate missing gain controls.
            missing = sorted(wanted - ctl.keys()) if ctl else None
            print(f'  Mixer route {route}: missing controls: {", ".join(missing) or "none" if missing is not None else "unknown"}')
    root = roots.get('policy')
    if root is not None:
        for mp in root.findall('.//mixPort'):
            if mp.get('name') in ('primary output', 'deep_buffer', 'mmap_no_irq_out'):
                for profile in mp.findall('profile'):
                    print(f'  Policy {mp.get("name")}: {profile.get("format", "?")}, '
                          f'{profile.get("samplingRates", "?")}, {profile.get("channelMasks", "?")}')
    for i, state in sorted(status.items()):
        print(f'  PCM {i} status: {state}')
    if phase != 'playback':
        print('Idle snapshot: inactive routes are normal. Repeat during quiet ordinary media playback.')
        return
    running = {i for i, state in status.items() if state == 'RUNNING'}
    if not running:
        print('No RUNNING playback PCM observed. Confirm the player is active; investigate HAL/card/PCM selection before changing the codec.')
    else:
        active = [n for n, v in ctl.items()
                  if n.startswith('TERT_TDM_RX_0 Audio Mixer ') and v.lower() in ('on', '1')]
        if not active:
            print('Playback PCM is running, but no tertiary TDM RX0 mixer route observed. Investigate Android mixer selection.')
        elif not amps or any(ctl.get(n, '').lower() not in ('on', '1') for n in amps):
            print('TDM route is active, but both codec AMP switches are not enabled; inspect DAPM/HAL routing.')
        else:
            print('PCM and TDM/AMP route observed active. Actual audible independent channels and thermal stability still require physical verification.')


class Source:
    def __init__(self, adb, offline=None):
        self.adb = adb
        self.offline = offline

    def get(self, filename, *command):
        if self.offline:
            p = self.offline / filename
            return p.read_bytes() if p.is_file() and p.stat().st_size <= 2_000_000 else b''
        try:
            p = subprocess.run([self.adb, *command], capture_output=True, timeout=8, check=False)
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return b''
        return p.stdout if p.returncode == 0 and len(p.stdout) <= 2_000_000 else b''

    def text(self, filename, *command):
        return self.get(filename, *command).decode('utf-8', 'replace')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--adb', default='adb', help='path to platform-tools adb')
    ap.add_argument('--offline', type=Path, help='read only named files from a local fixture directory')
    ap.add_argument('--card', type=int, help='explicit ALSA card number')
    ap.add_argument('--phase', choices=('idle', 'playback'), default='idle')
    args = ap.parse_args(argv)
    source = Source(args.adb, args.offline)
    observed = cards(source.text('cards.txt', 'shell', 'cat', '/proc/asound/cards'))
    print('Observed ALSA cards:', observed or 'unavailable')
    matches = [i for i, v in observed.items() if re.search(r'Google-?Pixel-?4|flame', v, re.I)]
    card = args.card if args.card is not None else (matches[0] if len(matches) == 1 else None)
    if card is None or card not in observed:
        print('No uniquely selected Flame card. Check enumerated cards and pass --card N if necessary.')
        return 2
    p = pcms(source.text('pcm.txt', 'shell', 'cat', '/proc/asound/pcm'), card)
    # No value argument: query-only tinymix invocation.
    c = controls(source.text('tinymix.txt', 'shell', 'tinymix', '-D', str(card)))
    states = {}
    for i in p:
        s = source.text(f'pcm{i}p.status', 'shell', 'cat', f'/proc/asound/card{card}/pcm{i}p/sub0/status')
        m = re.search(r'^state:\s*(\S+)', s, re.M)
        states[i] = m.group(1) if m else ('closed' if s.strip() == 'closed' else 'unavailable')
    roots = {}
    for role, names in XMLS.items():
        for name in names:
            data = source.get(name, 'shell', 'cat', '/vendor/etc/' + name)
            tree = xml(data)
            if tree is not None:
                roots[role] = tree
                print(f'{role} XML candidate: {name}; HAL selection not proven')
                break
        if role not in roots:
            print(f'{role} XML unavailable or malformed')
    describe({card: observed[card]}, p, c, states, roots, args.phase)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
