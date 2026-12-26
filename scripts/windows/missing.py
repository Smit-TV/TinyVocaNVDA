"""Modules of the standard library that the stage's Python files import and NVDA does not have."""
import ast,sys,zipfile
from pathlib import Path
B=Path(sys.argv[1]); stage=Path(sys.argv[2])
def names(z): return {n.rsplit('.',1)[0].replace('/__init__','').replace('/','.') for n in zipfile.ZipFile(z).namelist() if n.endswith('.pyc')}
std=names(B/'pynvda/python313.zip'); nv=names(B/'nvda/$PLUGINSDIR/app/library.zip')
miss=std-nv
found={}
for f in stage.rglob('*.py'):
    try: tree=ast.parse(f.read_text(encoding='utf-8'))
    except Exception as e: print('??',f,e); continue
    for n in ast.walk(tree):
        ms=[]
        if isinstance(n,ast.Import): ms=[a.name for a in n.names]
        elif isinstance(n,ast.ImportFrom) and not n.level and n.module: ms=[n.module]+[n.module+'.'+a.name for a in n.names]
        for m in ms:
            if m in miss: found.setdefault(m,set()).add(str(f.relative_to(stage)))
for m,fs in sorted(found.items()): print(m,len(fs),sorted(fs)[:6])
