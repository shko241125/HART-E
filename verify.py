from pathlib import Path
import json,hashlib,sqlite3,tempfile
from engine import *
from monitor import scan
coverage=json.load(open('coverage.json'))
manifest={t:sha for t,sha,n in map(json.loads,open('manifest.jsonl'))}
files=[Path('raw',t+'.export.CSV.zip') for t in coverage]
for f in files:
 assert hashlib.sha256(f.read_bytes()).hexdigest()==manifest[f.name[:14]]
import monitor
cached=load_bins(files)
monitor.load_bins=lambda paths: cached if paths==files else load_bins(paths)
with tempfile.TemporaryDirectory() as tmp:
 for policy in [json.load(open('selected.json')),[1,12,0,None],[3,3,0,None]]:
  path=Path(tmp,'out.sqlite')
  if path.exists():path.unlink()
  db=sqlite3.connect(path)
  out=scan(files,db,policy,True)
  db.close()
  assert out==next(o for p,o in json.load(open('outputs.json')) if p==policy)
  db=sqlite3.connect(path)
  assert scan(files,db,policy,True)==out
  db.close()
  print(policy,len(out),'outbox verified after restart')
  if policy==[3,3,0,None]:Path('shadow.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in out))
