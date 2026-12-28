#!/usr/bin/env python3
import argparse, hashlib
from pathlib import Path
def sha(b):return hashlib.sha256(b).hexdigest()
p=argparse.ArgumentParser(description='Append standard memfd capability to the exact isolated R17 vendor CIL. Do not edit live loaded policy.')
p.add_argument('old',type=Path);p.add_argument('new',type=Path);a=p.parse_args()
b=a.old.read_bytes();new=b+b'(policycap memfd_class)\n'
if sha(b)!='bf012a08318503fd4985ffa59def43eb4876f9adcebf4ac0c7ae302671a4c973' or sha(new)!='4b9fac3cfac5d330bd211f2b4fdfd93399fb1a782eea886e3575cbfcce142039':raise SystemExit('Wrong R17 vendor policy; refusing change.')
with a.new.open('xb') as dest:dest.write(new)
print(sha(new))
