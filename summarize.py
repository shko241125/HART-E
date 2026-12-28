import json,collections,hashlib
from pathlib import Path
from score import cases,rank,score
options=json.loads(Path('outputs.json').read_text())
pol,out=min(options,key=rank)
print('coverage',collections.Counter(t[:8] for t in json.load(open('coverage.json'))))
for p,o in options:
 if p not in [pol,[3,3,0,None],[1,8,0,None],[1,2,0,None],[1,3,0,None],[1,5,0,None]]:continue
 rows=score(o,cases)
 print(p,'pairs',sum(bool(r[2]) for r in rows),'controls',sum(bool(r[3]) for r in rows),'review load',len(o))
 if p in [pol,[3,3,0,None]]:
  print(rows)
  for day,ctrl,pair in cases:
   hit=next((x for x in o if x['t'].startswith(day) and x['pair']==pair),None)
   if hit:print(pair,hit['k'],[u.split('/')[2] for u in hit['urls'][:3]])
print('frozen engine',hashlib.sha256(Path('engine.py').read_bytes()).hexdigest())
