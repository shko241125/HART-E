"""Optional aligned sensor inputs. No filling missing values."""
from statistics import median
from math import isfinite
from collector import impact

def traffic(x,baseline,representative,resolution,ratio=.08,k=3.5):
    if x is None or len(baseline)<8 or any(v is None or not isfinite(v) or v<0 for v in [x,representative,resolution,*baseline]):return None
    b=median(baseline)
    sigma=max(1.4826*median(abs(i-b) for i in baseline),.01*b,.001*representative)
    threshold=max(resolution,.01*representative,k*sigma,ratio*b)
    return (x-b)/threshold if threshold>0 else None

def evaluate(item):
    # Caller supplies completed matched bins and past-only baselines.
    s=[traffic(**b) if b else None for b in item.get('bins',[])[-2:]]
    a=None
    if s and s[-1] is not None:
        if abs(s[-1])>=2:a=True
        elif len(s)==2 and s[0] is not None:a=abs(s[-1])>=1 and abs(s[0])>=1 and s[0]*s[-1]>0
        elif abs(s[-1])<1:a=False
    h=impact(**item.get('impact',{}))
    b=True if h['threshold_met'] else False if h['complete'] else None
    c=item.get('geo_review')
    values=[a,b,c]
    return dict(A=a,B=b,C=c,S=s,H=h,review=any(values) if any(values) or None not in values else None)
if __name__=='__main__':
    import json,sys
    for line in sys.stdin:print(json.dumps(evaluate(json.loads(line))))
