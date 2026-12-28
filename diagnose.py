"""Audit evidence and alert load without changing frozen decisions."""
import json
from pathlib import Path
from score import cases,score,rank
options=json.loads(Path('outputs.json').read_text())
selected=min(options,key=rank)[0]
for p,o in options:
 if p not in [selected,[3,3,0,None],[1,8,0,None],[1,2,0,None],[1,3,0,None],[1,5,0,None]]:continue
 rows=score(o,cases)
 print(p,'day pairs',sum(bool(r[2]) for r in rows),'controls',sum(bool(r[3]) for r in rows),'review load',len(o))
 for day,ctrl,pair in cases:
  hit=next((x for x in o if x['t'].startswith(day) and x['pair']==pair),None)
  if hit:
   print(day,pair,hit['k'],hit['share'],hit['urls'][:2])
