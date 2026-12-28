"""P7: read frozen predictions only. Each row is one designated pair on two dates."""
import json,hashlib,sqlite3
from pathlib import Path
cases=[('20220224','20220217','RUS-UKR'),('20231007','20230930','ISR-PSE'),('20250613','20250606','IRN-ISR'),('20260228','20260221','IRN-USA'),('20261228','20261221','CUB-USA')]
def score(out,cases):
 rows=[]
 for day,ctrl,pair in cases:
  def found(d):return sorted(x['t'] for x in out if x['pair']==pair and x['t'].startswith(d))
  rows.append([day,pair,found(day),found(ctrl)])
 return rows
def rank(entry):
 pol,out=entry
 train=score(out,cases[:3])
 return (-sum(bool(x[2]) for x in train),sum(bool(x[3]) for x in train),sum(x['t'][:8] in {d for row in cases[:3] for d in row[:2]} for x in out),pol[0],pol[1],pol[2])
if __name__=='__main__':
 src=Path('outputs.json').read_bytes()
 options=json.loads(src)
 pol,out=min(options,key=rank)
 print('archive output hash',hashlib.sha256(src).hexdigest())
 print('train-selected',pol,'total review alerts',len(out))
 print('fit',score(out,cases[:3]),'holdout',score(out,cases[3:]))
 print('K2 reference',score(options[0][1],cases),len(options[0][1]))
 Path('scores.json').write_text(json.dumps([dict(policy=p,training_rank=rank((p,o)),pairs=score(o,cases),all_reviews=len(o)) for p,o in options],indent=1))
 Path('selected.json').write_text(json.dumps(pol))
 Path('reviews.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in out))
