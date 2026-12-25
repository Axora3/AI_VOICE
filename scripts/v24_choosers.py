"""Could a better chooser make checking worth its time? One recogniser picks among the stored readings, the OTHER one judges. Usage: v24_choosers.py <system with takes.json>"""
import json,sys; from pathlib import Path; import numpy as np
f=Path.home()/f".cache/mvs-v24/bench/{sys.argv[1]}/takes.json"; o=json.load(open(f,encoding="utf-8"))
P=[(x["sentence"],p) for x in o.values() for p in x["parts"] if all(t["score"] is not None for t in p["takes"])]
bz=lambda t:t["buzz"]["edits"]/max(1,t["buzz"]["letters"]); W=np.array([p["takes"][0]["buzz"]["letters"] for _,p in P])
rng=np.random.default_rng(1); S=np.array([s for s,_ in P]); G=[np.flatnonzero(S==s) for s in sorted(set(S))]
def rep(name,pick,judge):
    a=np.array([judge(p["takes"][0]) for _,p in P]); b=np.array([judge(p["takes"][pick(p["takes"])]) for _,p in P]); d=(b-a)*W
    bs=[d[i].sum()/W[i].sum() for i in (np.concatenate([G[q] for q in rng.integers(0,len(G),len(G))]) for _ in range(3000))]
    print(f"{name:52} {100*(a*W).sum()/W.sum():.2f}% -> {100*(b*W).sum()/W.sum():.2f}%  {100*d.sum()/W.sum():+.2f} [{100*np.percentile(bs,2.5):+.2f},{100*np.percentile(bs,97.5):+.2f}] better {(d<0).sum()} worse {(d>0).sum()} replaced {sum(pick(p['takes'])>0 for _,p in P)}")
def by(key,margin=0):
    def f(ts):
        k=0
        for i in range(1,len(ts)):
            if key(ts[i])<key(ts[k])-margin: k=i
        return k
    return f
for m in (0,.03,.06): rep(f"choose by large (margin {m}), judge small",by(bz,m),lambda t:t["score"])
rep("choose by small, judge large",by(lambda t:t["score"],0),bz)
rep("choose by both added, judge small (not independent)",by(lambda t:bz(t)+t["score"],0),lambda t:t["score"])
# only parts the large one finds wrong are read again
def gate(th):
    def f(ts):
        k=0
        for i in range(len(ts)):
            if bz(ts[k])<=th: return k
            if i and bz(ts[i])<bz(ts[k]): k=i
        return k
    return f
for th in (.05,.1,.15): rep(f"read again only while large hears >{th}, judge small",gate(th),lambda t:t["score"]); print("    extra readings",sum(next((i for i in range(len(p['takes'])) if min(bz(t) for t in p['takes'][:i+1])<=th),len(p['takes'])-1) for _,p in P),"of",len(P))
a=np.array([p["takes"][0]["score"] for _,p in P]); b=np.array([bz(p["takes"][0]) for _,p in P]); print("agreement of the two recognisers over sentences r=",round(float(np.corrcoef(a,b)[0,1]),2)); 
w=[(t["score"]-np.mean([u["score"] for u in p["takes"]]),bz(t)-np.mean([bz(u) for u in p["takes"]])) for _,p in P for t in p["takes"]]; print("agreement between readings of one sentence r=",round(float(np.corrcoef(*np.array(w).T)[0,1]),2))
