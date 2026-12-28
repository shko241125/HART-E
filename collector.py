#!/usr/bin/env python3
"""HART-E source-led collector MVP. Candidates, not confirmed alerts."""
import argparse
import hashlib
import json
import sqlite3
import sys
import time
import urllib.request
import urllib.parse
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

UTC = timezone.utc
USGS = 'https://earthquake.usgs.gov/fdsnws/event/1/query'
EMSC = 'https://www.seismicportal.eu/fdsnws/event/1/query'
GDACS = 'https://www.gdacs.org/xml/rss.xml'
LIMIT = 20000


def iso(dt):
    return dt.astimezone(UTC).isoformat(timespec='seconds').replace('+00:00', 'Z')


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def open_db(path):
    db = sqlite3.connect(path, timeout=30)
    db.execute('PRAGMA journal_mode=WAL')
    db.executescript('''
    CREATE TABLE IF NOT EXISTS fetches(id INTEGER PRIMARY KEY, source TEXT, url TEXT,
        fetched TEXT, status TEXT, raw BLOB, sha256 TEXT, error TEXT, counts TEXT);
    CREATE TABLE IF NOT EXISTS events(source TEXT, event_id TEXT, first_seen TEXT,
        last_seen TEXT, version TEXT, payload TEXT, PRIMARY KEY(source,event_id));
    CREATE TABLE IF NOT EXISTS revisions(source TEXT, event_id TEXT, version TEXT,
        observed TEXT, payload TEXT, PRIMARY KEY(source,event_id,version));
    CREATE TABLE IF NOT EXISTS outcomes(fetch_id INTEGER, item_index INTEGER, event_id TEXT,
        outcome TEXT, reason TEXT, PRIMARY KEY(fetch_id,item_index));
    ''')
    return db


def get(url):
    request = urllib.request.Request(url, headers={'User-Agent':'HART-E-collector/0.1 (public disaster monitoring)', 'Accept':'application/json, application/rss+xml, application/xml, */*'})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=25) as res:
                raw = res.read(32*1024*1024+1)
                if len(raw)>32*1024*1024:
                    raise ValueError('response exceeds size limit')
                return raw, res.status
        except urllib.error.HTTPError as exc:
            if exc.code == 204:
                return b'', 204
            if exc.code not in (429, 500, 502, 503, 504) or attempt==2:
                raise
            retry = exc.headers.get('Retry-After','')
            if retry and (not retry.isdigit() or int(retry)>60):
                raise  # honor provider's longer backoff by stopping this run
            time.sleep(max(2**attempt, int(retry or 0)))
        except (urllib.error.URLError, TimeoutError):
            if attempt==2:
                raise
            time.sleep(2**attempt)


def features(raw, status):
    if status==204:
        return []
    obj=json.loads(raw)
    if not isinstance(obj,dict) or obj.get('type')!='FeatureCollection' or not isinstance(obj.get('features'),list):
        raise ValueError('not a GeoJSON FeatureCollection')
    rows=obj['features']
    count=(obj.get('metadata') or {}).get('count')
    if count is not None and count!=len(rows):
        raise ValueError('metadata count mismatch')
    if len(rows)>=LIMIT:
        raise ValueError('query may be truncated; split time range')
    return rows


def rss_items(raw, status):
    if status==204:
        return []
    root=ET.fromstring(raw)
    if root.tag.split('}')[-1]!='rss' or root.find('channel') is None:
        raise ValueError('not an RSS channel')
    rows=[]
    for item in root.findall('./channel/item'):
        fields={child.tag: (child.text or '').strip() for child in item}
        rows.append(fields)
    return rows


def normalize(source, item):
    if not isinstance(item,dict):
        raise ValueError('item not object')
    if source in ('USGS','EMSC'):
        p=item.get('properties')
        if not isinstance(p,dict):
            raise ValueError('missing properties')
        eid=item.get('id') or p.get('unid') or p.get('source_id')
        kind=p.get('type') or p.get('eventtype') or 'unknown'
        summary={'source':source,'event_id':eid,'category':kind,'magnitude':p.get('mag'),
                 'place':p.get('place') or p.get('flynn_region'), 'occurred':p.get('time'),
                 'updated':p.get('updated') or p.get('lastupdate'), 'provider_alert':p.get('alert'),
                 'url':p.get('url'), 'geometry':item.get('geometry')}
    else:
        eid=item.get('guid') or item.get('link')
        summary={'source':source,'event_id':eid,'category':'rss_candidate', 'title':item.get('title'),
                 'published':item.get('pubDate'),'url':item.get('link')}
    if not isinstance(eid,(str,int)) or not str(eid).strip():
        raise ValueError('no stable source ID')
    summary['event_id']=str(eid)
    summary['traffic_confidence']='UNKNOWN'
    summary['detector_hit']='UNVERIFIED'
    return str(eid), {'summary':summary,'original':item}


def ingest(db, source, url, raw, status, now):
    counts={k:0 for k in ('inserted','updated','unchanged','rejected','failed')}
    with db:
        fid=db.execute('INSERT INTO fetches(source,url,fetched,status,raw,sha256) VALUES(?,?,?,?,?,?)',
                       (source,url,now,str(status),raw,digest(raw))).lastrowid
        try:
            rows=features(raw,status) if source in ('USGS','EMSC') else rss_items(raw,status)
        except Exception as exc:
            db.execute('UPDATE fetches SET status=?,error=? WHERE id=?',('PARSE_ERROR',str(exc),fid))
            return {'source':source,'status':'PARSE_ERROR','received':None,'error':str(exc)}
        for idx,item in enumerate(rows):
            eid=None
            reason=None
            try:
                eid,payload=normalize(source,item)
                serialized=canonical(payload)
                version=digest(serialized.encode())
                old=db.execute('SELECT version FROM events WHERE source=? AND event_id=?',(source,eid)).fetchone()
                outcome='inserted' if old is None else ('unchanged' if old[0]==version else 'updated')
                db.execute('SAVEPOINT item')
                try:
                    db.execute('INSERT INTO events VALUES(?,?,?,?,?,?) ON CONFLICT(source,event_id) DO UPDATE SET last_seen=excluded.last_seen,version=excluded.version,payload=excluded.payload',
                               (source,eid,now,now,version,serialized))
                    db.execute('INSERT OR IGNORE INTO revisions VALUES(?,?,?,?,?)',(source,eid,version,now,serialized))
                except Exception:
                    db.execute('ROLLBACK TO item')
                    raise
                finally:
                    db.execute('RELEASE item')
            except ValueError as exc:
                outcome='rejected'; reason=str(exc)
            except Exception as exc:
                outcome='failed'; reason=str(exc)
            counts[outcome]+=1
            db.execute('INSERT INTO outcomes VALUES(?,?,?,?,?)',(fid,idx,eid,outcome,reason))
        assert len(rows)==sum(counts.values())
        quality='PARTIAL' if counts['failed'] or counts['rejected'] else 'PARSED'
        db.execute('UPDATE fetches SET status=?,counts=? WHERE id=?',(quality,canonical(counts),fid))
    return {'source':source,'status':quality,'received':len(rows),**counts}


def impact(deaths=None, injuries=None, displaced=None, service=None):
    pairs=((deaths,5),(injuries,50),(displaced,1000),(service,10000))
    if any(v is not None and (not isinstance(v,int) or isinstance(v,bool) or v<0) for v,_ in pairs):
        raise ValueError('impact counts must be nonnegative integers or null')
    vals=[v/n for v,n in pairs if v is not None]
    return {'H_lower_bound':max(vals) if vals else None,'complete':len(vals)==4,
            'threshold_met':any(v>=1 for v in vals)}


def query_url(base, fmt, start, end, updated=None):
    params={'format':fmt,'starttime':iso(start),'endtime':iso(end),'limit':LIMIT,'minmagnitude':2.5}
    if updated:
        params['updatedafter']=iso(updated)
    return base+'?'+urllib.parse.urlencode(params)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--db',default='state/hart.sqlite')
    ap.add_argument('--hours',type=int,choices=(3,72,168),default=3)
    ap.add_argument('--updates',action='store_true',help='USGS updates within seven-day occurrence window; 3h overlap')
    ap.add_argument('--rss-config',help='JSON object mapping additional unique source names to public RSS URLs')
    args=ap.parse_args()
    path=Path(args.db); path.parent.mkdir(parents=True,exist_ok=True)
    db=open_db(path)
    now=datetime.now(UTC); start=now-timedelta(hours=args.hours)
    sources=[('USGS',query_url(USGS,'geojson',start,now)),('EMSC',query_url(EMSC,'json',start,now)),('GDACS',GDACS)]
    if args.updates:
        sources.append(('USGS',query_url(USGS,'geojson',now-timedelta(days=7),now,now-timedelta(hours=3))))
    if args.rss_config:
        cfg=json.loads(Path(args.rss_config).read_text())
        for name,url in cfg.items():
            if name in ('USGS','EMSC','GDACS') or urllib.parse.urlparse(url).scheme!='https':
                raise ValueError('unique RSS source name and HTTPS required')
            sources.append((name,url))
    results=[]
    for name,url in sources:
        try:
            raw,status=get(url)
        except Exception as exc:
            with db:
                db.execute('INSERT INTO fetches(source,url,fetched,status,error) VALUES(?,?,?,?,?)',(name,url,iso(datetime.now(UTC)),'ACCESS_ERROR',str(exc)))
            results.append({'source':name,'status':'ACCESS_ERROR','received':None,'error':str(exc)})
            continue
        results.append(ingest(db,name,url,raw,status,iso(datetime.now(UTC))))
    print(json.dumps({'run_at':iso(now),'hours':args.hours,'results':results},ensure_ascii=False,indent=2))
    return int(any(r['status']!='PARSED' for r in results))


if __name__=='__main__':
    sys.exit(main())
