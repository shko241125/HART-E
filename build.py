from pathlib import Path
import hashlib,json,zipfile
folder=Path('/mnt/data')
folder.mkdir(exist_ok=True,parents=True)
with zipfile.ZipFile(folder/'HART-E_v33_replay.zip','w',zipfile.ZIP_DEFLATED) as z:
 for p in sorted(Path('.').rglob('*')):
  if p.is_file() and p.suffix in ('.py','.txt','.json','.jsonl','.log','.md','.sh') and 'raw' not in p.parts:
   z.write(p)
with zipfile.ZipFile(folder/'HART-E_GDELT_export.zip','w',zipfile.ZIP_STORED) as z:
 z.write('manifest.jsonl')
 for t in json.load(open('coverage.json')):z.write(Path('raw',t+'.export.CSV.zip'))
for p in folder.glob('HART-E*.zip'):
 with zipfile.ZipFile(p) as z:assert z.testzip() is None
 print(p,p.stat().st_size)
