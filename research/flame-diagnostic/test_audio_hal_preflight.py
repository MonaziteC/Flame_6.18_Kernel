# SPDX-License-Identifier: GPL-2.0-only
import contextlib
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import audio_hal_preflight as audio


CARDS = ' 0 [GooglePixel4   ]: sm8150 - Google-Pixel-4\n                      Google-Pixel-4\n'
PCM = '00-00: MultiMedia1 (*) :  : playback 1 : capture 1\n00-01: MultiMedia2 (*) :  : playback 1 : capture 1\n'
BASE = {
    'Top Digital PCM Volume': '608', 'Bottom Digital PCM Volume': '608',
    'Top Analog PCM Volume': '0', 'Bottom Analog PCM Volume': '0',
    'Top Channel Mux': 'RX1', 'Bottom Channel Mux': 'RX2',
    'Top AMP Enable Switch': 'Off', 'Bottom AMP Enable Switch': 'Off',
    'TERT_TDM_RX_0 Audio Mixer MultiMedia1': 'Off',
}


def tinymix(values):
    return '\n'.join(f'{i}\tINT\t1\t{name:<44}  {value}'
                     for i, (name, value) in enumerate(values.items()))


MIXER = b'''<mixer>
<path name="speaker"><ctl name="AMP Enable Switch" value="1"/><ctl name="AMP PCM Gain" value="1"/></path>
<path name="deep-buffer-playback speaker"><ctl name="TERT_TDM_RX_0 Audio Mixer MultiMedia1" value="1"/></path>
<path name="speaker-safe"><path name="speaker"/><path name="speaker-safe"/></path>
</mixer>'''
PLATFORM = b'''<audio_platform_info><pcm_ids>
<usecase name="USECASE_AUDIO_PLAYBACK_LOW_LATENCY" type="out" id="13"/>
</pcm_ids><config_params><param key="snd_card_name" value="sm8150-iaxxx-flame-snd-card"/>
</config_params></audio_platform_info>'''
POLICY = b'''<audioPolicyConfiguration><modules><module><mixPorts>
<mixPort name="primary output"><profile format="AUDIO_FORMAT_PCM_16_BIT" samplingRates="48000" channelMasks="AUDIO_CHANNEL_OUT_STEREO"/></mixPort>
</mixPorts></module></modules></audioPolicyConfiguration>'''


class AudioPreflight(unittest.TestCase):
    def test_parsing(self):
        self.assertIn(0, audio.cards(CARDS))
        self.assertEqual(set(audio.pcms(PCM, 0)), {0, 1})
        self.assertEqual(audio.controls(tinymix(BASE)), BASE)
        self.assertEqual(audio.route_controls(audio.xml(MIXER), 'speaker-safe'),
                         {'AMP Enable Switch', 'AMP PCM Gain'})
        self.assertIsNone(audio.xml(b'<!DOCTYPE mixer [ ]><mixer/>'))
        self.assertIsNone(audio.xml(b'<mixer'))

    def test_cli_offline_idle_and_playback(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            for name, data in {'cards.txt': CARDS.encode(), 'pcm.txt': PCM.encode(),
                'tinymix.txt': tinymix(BASE).encode(), 'pcm0p.status': b'closed',
                'pcm1p.status': b'closed', 'mixer_paths_iaxxx_flame.xml': MIXER,
                'audio_platform_info_iaxxx_flame.xml': PLATFORM,
                'audio_policy_configuration.xml': POLICY}.items():
                (p / name).write_bytes(data)
            argv = [str(Path(audio.__file__)), '--offline', str(p)]
            idle = subprocess.run(['python3', *argv], capture_output=True, text=True, check=True).stdout
            self.assertIn('Safety values: expected 608/0', idle)
            self.assertIn('matches observed: False', idle)
            self.assertIn('PCM 13; present: False', idle)
            self.assertIn('missing controls: AMP Enable Switch, AMP PCM Gain', idle)
            self.assertIn('Idle snapshot: inactive routes are normal', idle)
            (p / 'pcm0p.status').write_text('state: RUNNING\n')
            playback = subprocess.run(['python3', *argv, '--phase', 'playback'],
                                      capture_output=True, text=True, check=True).stdout
            self.assertIn('no tertiary TDM RX0 mixer route observed', playback)
            active = dict(BASE)
            for n in ['TERT_TDM_RX_0 Audio Mixer MultiMedia1', 'Top AMP Enable Switch', 'Bottom AMP Enable Switch']:
                active[n] = 'On'
            (p / 'tinymix.txt').write_text(tinymix(active))
            playback = subprocess.run(['python3', *argv, '--phase', 'playback'],
                                      capture_output=True, text=True, check=True).stdout
            self.assertIn('still require physical verification', playback)
            for stock, old in audio.AMP_ABI:
                active[stock] = active.pop(old)
            (p / 'tinymix.txt').write_text(tinymix(active))
            playback = subprocess.run(['python3', *argv, '--phase', 'playback'],
                                      capture_output=True, text=True, check=True).stdout
            self.assertIn('AMP Enable Switch: On', playback)
            self.assertIn('R AMP Enable Switch: On', playback)
            self.assertNotIn('Top AMP Enable Switch:', playback)
            self.assertIn('still require physical verification', playback)
            active['Top AMP Enable Switch'] = 'On'
            (p / 'tinymix.txt').write_text(tinymix(active))
            playback = subprocess.run(['python3', *argv, '--phase', 'playback'],
                                      capture_output=True, text=True, check=True).stdout
            self.assertIn('AMP switch ABI missing or ambiguous', playback)
            self.assertNotIn('still require physical verification', playback)

    def test_live_command_allowlist(self):
        def run(args, **kwargs):
            if args[-1] == '/proc/asound/cards': data = CARDS.encode()
            elif args[-1] == '/proc/asound/pcm': data = PCM.encode()
            elif args[-3:] == ['tinymix', '-D', '0']: data = tinymix(BASE).encode()
            elif args[-1].endswith('/status'): data = b'closed'
            else: data = b''
            return subprocess.CompletedProcess(args, 0 if data else 1, data, b'')
        with patch.object(audio.subprocess, 'run', side_effect=run) as commands, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(audio.main(['--adb', 'adb']), 0)
        for call in commands.call_args_list:
            command = call.args[0]
            self.assertEqual(command[:2], ['adb', 'shell'])
            self.assertIn(command[2], ('cat', 'tinymix'))
            if command[2] == 'tinymix': self.assertEqual(command[3:], ['-D', '0'])


if __name__ == '__main__':
    unittest.main()
