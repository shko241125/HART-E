"""P0-P6. GDELT 2.0 export. No country allowlist, case labels or scored dates."""
import zipfile,sqlite3,json,datetime as dt,hashlib,re,sys
from collections import defaultdict,Counter
from pathlib import Path
from urllib.parse import urlsplit
from statistics import median
from itertools import product
from math import log2
from xml.etree import ElementTree as ET
import collector

def stamp(s):return dt.datetime.strptime(s,'%Y%m%d%H%M%S').replace(tzinfo=dt.timezone.utc)
def rss_backup(raw):
    return collector.rss_items(raw,200)
def read_file(path):
    # P0: distinguish invalid data from an empty completed window.
    t=path.name[:14]
    with zipfile.ZipFile(path) as z:
        if z.namelist()!=[path.stem]:raise ValueError('unexpected archive')
        raw=z.read(path.stem)
    valid=0
    for line in raw.decode('utf8','replace').splitlines():
        r=line.split('\t')
        if len(r)!=61 or r[59]>t or not r[59].isdigit() or len(r[59])!=14:
            raise ValueError('schema or future observation')
        valid+=1
        yield r
    if not valid: raise ValueError('empty export')
def evidence(r):
    # P1: use provider actor countries and CAMEO code, never infer attribution from geography alone.
    a,b=r[7],r[17]
    if not a or not b or a==b or r[28]!='19':return
    if not re.fullmatch('[A-Z]{3}',a) or not re.fullmatch('[A-Z]{3}',b):return
    if not (0 <= (stamp(r[59])-stamp(r[1]+'000000')).days <= 1):return
    url=r[60]
    host=(urlsplit(url).hostname or '').lower().removeprefix('www.')
    if not host:return
    slug=re.sub('[^a-z]+',' ',urlsplit(url).path.lower()).strip()
    if re.search(r'\b(may|could|threatens?|plans?|anniversary|denies|rumou?rs?)\b',slug):return
    # P2: source proxies only. Identical long slugs and explicit wire credits count once.
    parts=host.split('.')
    site='.'.join(parts[-3:] if len(parts)>2 and parts[-2] in ('com','co','org','net') else parts[-2:])
    wire=re.search(r'\b(reuters|afp|associated press|apnews)\b',slug+' '+host)
    origin=wire[0] if wire else site
    return '-'.join(sorted([a,b])), origin, slug if len(slug)>30 else url, url, r[0],r[26]
def load_bins(files):
    bins=[]
    for p in sorted(files):
        t=p.name[:14]
        rows=list(read_file(p))
        articles={r[60] for r in rows if r[60]}
        by=defaultdict(list)
        for r in rows:
            e=evidence(r)
            if e:by[e[0]].append(e[1:])
        bins.append((t,len(rows),articles,by))
    return bins
def observe(bins,window):
    # P3-P4: strictly trailing window and prior same-pair history.
    hist=defaultdict(list)
    recent=[]
    for t,n,articles,by in bins:
        now=stamp(t)
        recent=[x for x in recent if (now-stamp(x[0])).total_seconds()<window*3600]
        recent.append((t,articles,by))
        total=set().union(*(x[1] for x in recent))
        if not total:continue
        for key in by:
            origins,seen,links,ids=set(),set(),[],[]
            for _,_,groups in recent:
                for src,slug,url,eid,code in groups.get(key,[]):
                    if slug in seen:continue
                    seen.add(slug)
                    if src in origins:continue
                    origins.add(src);links.append(url);ids.append(eid)
            k=len(origins)
            share=10000*k/len(total)
            prev=[x[1] for x in hist[key] if 0<(now-x[0]).total_seconds()<=86400*14 and (now-x[0]).total_seconds()>=window*3600]
            z=None
            if len(prev)>=8:
                base=median(prev)
                z=(share-base)/max(1.4826*median(abs(i-base) for i in prev),1)
            hist[key].append((now,share))
            yield dict(t=t,pair=key,k=k,share=round(share,3),z=z,urls=links,ids=ids,window=window)
def qualifies(x,policy):
    w,k,p,z=policy
    return x['window']==w and x['k']>=k and x['share']>=p and (z is None or x['z'] is not None and x['z']>=z)
def run(features,policy,db):
    # P5: durable, idempotent local alert outbox. No external delivery.
    db.executescript('CREATE TABLE IF NOT EXISTS state(pair PRIMARY KEY,last);CREATE TABLE IF NOT EXISTS outbox(id PRIMARY KEY,payload);')
    for x in features:
        if not qualifies(x,policy):continue
        key,t=x['pair'],x['t']
        with db:
            old=db.execute('SELECT last FROM state WHERE pair=?',(key,)).fetchone()
            if old and old[0]>=t:continue
            db.execute('INSERT OR REPLACE INTO state VALUES(?,?)',(key,t))
            if old and stamp(t)-stamp(old[0])<dt.timedelta(hours=24):continue
            msg=dict(x,kind='REVIEW',transition='first_observed' if not old else 'renewed_after_gap',policy=policy)
            db.execute('INSERT OR IGNORE INTO outbox VALUES(?,?)',(key+t,json.dumps(msg)))
    return [json.loads(r[0]) for r in db.execute('SELECT payload FROM outbox ORDER BY id')]
def grid():
    return product([1,3],[2,3,5,8,12],[0,10,30,60],[None,3])
if __name__=='__main__':
    # P6: freeze outputs before evaluation. Use a separate DB per policy.
    files=sorted(Path('raw').glob('*.zip'))
    if '--hourly' in sys.argv:files=[p for p in files if p.name[10:14]=='0000']
    bins=load_bins(files)
    print('archives,rows',len(bins),sum(b[1] for b in bins))
    Path('coverage.json').write_text(json.dumps({t:n for t,n,_,_ in bins}))
    results=[]
    for window in [1,3]:
        features=list(observe(bins,window))
        for pol in grid():
            if pol[0]!=window:continue
            with sqlite3.connect(':memory:') as db:
                out=run(features,pol,db)
                results.append([pol,out])
    Path('outputs.json').write_text(json.dumps(results))
