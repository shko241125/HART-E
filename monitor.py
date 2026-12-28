"""Run a 72-hour overlapping GDELT scan. Only local REVIEW messages."""
import argparse,datetime as dt,sqlite3,sys,json,os
from pathlib import Path
from engine import load_bins,observe,run,stamp
from fetch import get

def scan(files,db,policy,allow_gap=False):
    seen={p.name[:14] for p in files}
    if not seen: raise ValueError('no data')
    missing=int((stamp(max(seen))-stamp(min(seen))).total_seconds()/900)+1-len(seen)
    if missing and not allow_gap:raise ValueError('missing exports '+str(missing))
    bins=load_bins(files)
    return run(observe(bins,policy[0]),policy,db)
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--db',default='monitor.sqlite')
    ap.add_argument('--hours',type=int,default=72)
    ap.add_argument('--policy',default='[3,3,0,null]')
    args=ap.parse_args()
    Path('raw').mkdir(exist_ok=True)
    db=sqlite3.connect(args.db)
    db.execute('CREATE TABLE IF NOT EXISTS fetch_log(observed,t,sha,error)')
    db.execute('CREATE TABLE IF NOT EXISTS config(policy PRIMARY KEY)')
    policy=json.loads(args.policy)
    if db.execute('SELECT count(*) FROM config WHERE policy<>?',(json.dumps(policy),)).fetchone()[0]:
        raise ValueError('use a separate db for a different policy')
    db.execute('INSERT OR IGNORE INTO config VALUES(?)',(json.dumps(policy),));db.commit()
    now=dt.datetime.now(dt.timezone.utc)
    end=now.replace(minute=now.minute//15*15,second=0,microsecond=0)-dt.timedelta(minutes=15)
    files=[]
    for n in reversed(range(4*args.hours)):
        t=(end-dt.timedelta(minutes=n*15)).strftime('%Y%m%d%H%M%S')
        _,sha,value=get(t)
        with db:db.execute('INSERT INTO fetch_log VALUES(?,?,?,?)',(now.isoformat(),t,sha,None if sha else value))
        if sha:files.append(Path('raw',t+'.export.CSV.zip'))
    incomplete=len(files)!=args.hours*4
    if incomplete:print('DEGRADED: missing archives',args.hours*4-len(files),file=sys.stderr)
    before=db.execute("SELECT count(*) FROM sqlite_master WHERE name='outbox'").fetchone()[0]
    last=db.execute('SELECT coalesce(max(rowid),0) FROM outbox').fetchone()[0] if before else 0
    scan(files,db,policy,True)
    for (msg,) in db.execute('SELECT payload FROM outbox WHERE rowid>?',(last,)):
        print(msg)
    return int(incomplete)
if __name__=='__main__':sys.exit(main())
