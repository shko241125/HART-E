from pathlib import Path
import subprocess,zipfile,hashlib,sys,datetime as dt,concurrent.futures as cf,json
days='20220224 20231007 20250613 20260228 20261228 20220217 20230930 20250606 20260221 20261221'.split()
def get(t):
 p=Path('raw',t+'.export.CSV.zip')
 url='https://data.gdeltproject.org/gdeltv2/'+p.name
 tmp=p.with_suffix('.part')
 try:
  if not p.exists():
   subprocess.run(['curl','-fsSL','--max-time','18',url,'-o',str(tmp)],check=True,stderr=subprocess.PIPE)
   with zipfile.ZipFile(tmp) as z: assert z.testzip() is None and z.namelist()==[p.stem]
   tmp.replace(p)
  return [t,hashlib.sha256(p.read_bytes()).hexdigest(),p.stat().st_size]
 except Exception as e: return [t,None,str(getattr(e,'stderr',e))[:130]]
if __name__=='__main__':
 Path('raw').mkdir(exist_ok=True)
 times=[d+f'{h:02}{m:02}00' for m in [0,30,15,45] for h in range(24) for d in (sys.argv[1:] or days) if d!='20261228' or (h,m)<=(20,0)]
 with cf.ThreadPoolExecutor(10) as pool,open('manifest.jsonl','w') as f:
  for row in pool.map(get,times): print(json.dumps(row),file=f,flush=True)
