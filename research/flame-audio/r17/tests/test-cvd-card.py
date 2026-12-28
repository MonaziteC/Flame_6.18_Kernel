#!/usr/bin/env python3
from pathlib import Path
import sys,subprocess,tempfile
p=Path(__file__).resolve().parent;ack=Path(sys.argv[1]);s=(ack/'sound/soc/qcom/qdsp6/flame-cvd-card.c').read_text()
actual=s[s.index('struct flame_cvd_ctl {'):s.index('static const struct snd_kcontrol_new')]
with tempfile.TemporaryDirectory(prefix='flame-cvd-card-') as d:
 t=Path(d);f=t/'test.c';f.write_text((p/'card-prefix.c').read_text()+actual+(p/'card-suffix.c').read_text())
 subprocess.run(['cc','-std=gnu11','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-fsanitize=undefined','-fno-sanitize-recover=all',str(f),'-o',str(t/'test')],check=True)
 subprocess.run([str(t/'test')],check=True)
