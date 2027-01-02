"""Drafts of shop fronts (made with street_items.py): look at them, put them into the survey, find a place to photograph them from.

python -X utf8 tools/street_draw.py draw AREA TAG [BUILDING ...]    every wall and every sign that sticks out, flat on WORK/drafts/flat_TAG_N.jpg; reports what does not fit and walls that are not there
python -X utf8 tools/street_draw.py merge AREA TAG ...              into survey/AREA/fronts.json; buildings with a model of their own are skipped
python -X utf8 tools/street_draw.py walls AREA BUILDING ...         its walls as they get built, as direction:length, * for a road in front; what `to` and `len` must match
python -X utf8 tools/street_draw.py spots AREA BUILDING ...         camera places on the road for tools/look.sh
"""
import json,math,os,pickle,re,sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent; WORK = Path(os.environ.get("SJC_WORK", "D:/ac-sjc")); DRAFTS = WORK / "drafts"  # one JSON file of fronts per street
sys.path[:0]=[str(ROOT/'pipeline')]


def job(a):
    import shopfront; k,w,L=a; w=dict(w); w['items']=list(w['items'])
    if 'part' in w: L=w['part'][1]-w['part'][0]
    class Stub:
        def add(self,*a): pass
    try:
        shopfront.build(Stub(),{**w,'items':list(w['items'])},np.array([a[2],0.]),np.array([0.,0.]),np.array([0.,1.]),0.,1500)
        return k,[shopfront.picture(w,L,w['h'])[0].convert('RGB'),*map(shopfront.blade,w.get('blades',[]))],L
    except Exception as e: return k,f'{type(e).__name__}: {e}',L


def draw(area,n,*only):
    import shapely,detail,buildings,shopfront
    from PIL import Image,ImageDraw
    F=json.loads((DRAFTS/f'fronts_{n}.json').read_text(encoding='utf8')); F={k:v for k,v in F.items() if not only or k in only}
    OSM={str(i):(t,p) for i,k,t,p in detail.load(str(WORK/'data'),area)['osm']+detail.traced(WORK/'data') if 'building' in t and len(p)>3}; road=pickle.load(open(WORK/'build'/area/'scene.pkl','rb'))['road']; shapely.prepare(road); shopfront.survey().update(F); J=[]
    for k,b in F.items():
        if OSM[k][0].get('building')=='roof': print(k,'is an open roof on the map: walls drawn for it are not built, petrol stations come from stations.py'); continue
        Pn=buildings.trimmed(k,*OSM[k],road,Counter())
        if Pn is None: print(k,'LEFT OUT'); continue
        r=shapely.get_coordinates(Pn.exterior); d=r[1:]-r[:-1]; L=np.hypot(*d.T); d=d[L>.05]; L=L[L>.05]; nn=np.c_[d[:,1],0*L,-d[:,0]]/L[:,None]
        try: f=shopfront.faces(b,d,L,nn)
        except AssertionError as e: print(k,e); continue
        J+=[(k,{**w,'h':min(w['h'],b.get('top',99))},float(L[i])) for i,w in f.items()]  # as the build does
        for i in set(range(len(L)))-set(f) if 'rest' not in b else ():  # nothing else would tell that a wall people see was forgotten
            m=(r[:-1][np.hypot(*(r[1:]-r[:-1]).T)>.05][i]+d[i]/2); far=m+nn[i,[0,2]]*9
            if L[i]>5 and road.intersects(shapely.LineString([m+nn[i,[0,2]]*.3,far])): print(k,f'has no picture for its wall of {L[i]:.1f} m to {math.degrees(math.atan2(nn[i,0],-nn[i,2]))%360:.0f}, which faces a street')
    with ProcessPoolExecutor(3) as x: O=list(x.map(job,J))
    [print(k,L,o) for k,o,L in O if isinstance(o,str)]; O=[(k if not n_ else k+' sign',p,L if not n_ else p.width/96) for k,o,L in O if not isinstance(o,str) for n_,p in enumerate(o)]
    X=Y=row=0; sh=Image.new('RGB',(2000,1500),(90,120,160)); no=0
    def out():
        p=DRAFTS/f"flat_{n}{'_some' if only else ''}_{no}.jpg"; sh.save(p,quality=88); print(p)
    for k,i,L in O:
        z=34/96; i=i.resize((max(1,int(i.width*z)),max(1,int(i.height*z))),Image.LANCZOS)
        if X+i.width>1995: X=0; Y+=row+22; row=0
        if Y+i.height+18>1500: out(); no+=1; sh=Image.new('RGB',(2000,1500),(90,120,160)); X=Y=row=0
        sh.paste(i,(X,Y+16)); ImageDraw.Draw(sh).text((X+2,Y+2),f'{k} {L:.1f}m',fill='yellow'); X+=i.width+10; row=max(row,i.height)
    out()


def dump(F):
    j=lambda v: json.dumps(v,ensure_ascii=False); out=[]
    for k,b in F.items():
        W=[]
        for w in b["walls"]:
            head=", ".join(f"{j(a)}: {j(v)}" for a,v in w.items() if a not in ("items","blades")); s=f"  {{{head}, \"items\": [\n   "+",\n   ".join(j(i) for i in w["items"])+"]"
            W.append(s+(f", \"blades\": {j(w['blades'])}" if "blades" in w else "")+"}")
        head=", ".join(f"{j(a)}: {j(v)}" for a,v in b.items() if a!="walls"); out.append(f" {j(k)}: {{{head}, \"walls\": [\n"+",\n".join(W)+"]}")
    return "{\n"+",\n".join(out)+"\n}\n"


PHONE=re.compile(r'\d{4}[-. ]?\d{4}\b|\d{5}[-. ]?\d{4}\b')


def private(items):
    """Telephone numbers become plain bars: a number can belong to somebody else by now."""
    out=[]
    for i in items:
        if i.get('k')!='text' and PHONE.search(i.get('t','')): i={**i,'t':PHONE.sub('',i['t']).strip(' -/()0123456789\n')}  # lettering on an awning or board: only the name stays
        if i.get('k')=='text' and PHONE.search(i['t']):
            t=PHONE.sub('',i['t']).strip(' -/()0123456789\n'); a=i['at']
            if len(t)>3 and not re.fullmatch(r'(?i)(tele)?(tel|fones?|whats(app)?)[.: ]*',t): out.append({**i,'t':t}); continue
            i={'k':'panel','at':a if None in a or min(a)<0 else [a[0],round(a[1]+(a[3]-a[1])*.3,2),a[2],round(a[3]-(a[3]-a[1])*.3,2)],'c':i.get('ink','#404040')}
        out.append(i)
    return out


def merge(area,*tags):
    f=ROOT/'survey'/area/'fronts.json'; F=json.loads(f.read_text(encoding='utf8')) if f.exists() else {}; n=len(F); L=(ROOT/'pipeline/landmarks.py').read_text(encoding='utf8'); own=set(re.findall(r'(\d{6,}): \w+',L[L.index('WHAT = {'):].split('}')[0]))
    import detail; traced={str(i):p.mean(0) for i,_,_,p in detail.traced(WORK/'data')}
    for t in tags:
        for k,v in json.loads((DRAFTS/f'fronts_{t}.json').read_text(encoding='utf8')).items():
            if k in own: print('has its own model, skipped:',k); continue
            if k in traced: v={'at':[round(float(c),1) for c in traced[k]],**v}  # the number of a traced building can change with a later download, its place does not
            if k in F and F[k]!=v: print('replaced:',k)
            F[k]=v
    for v in F.values():
        for w in v['walls']:
            w['items']=private(w['items']); [k.update(items=private(k['items'])) for k in w.get('blades',[])]
    t=dump(F); assert json.loads(t)==F; f.write_text(t,encoding='utf8',newline='\n'); print(n,'->',len(F))


def spots(area,*ids):
    import detail
    ch=pickle.load(open(WORK/'build'/area/'heights.pkl','rb'))['chains']; P=np.vstack([c['xz'] for c in ch]); D=np.vstack([np.gradient(c['xz'],axis=0) for c in ch]); D/=np.maximum(np.hypot(*D.T),1e-9)[:,None]
    O={str(i):p for i,k,t,p in detail.load(str(WORK/'data'),area)['osm']+detail.traced(WORK/'data') if k=='way' and str(i) in ids}
    for a in ids:
        c=O[a].mean(0); k=np.hypot(*(P-c).T).argmin(); q=P[k]-D[k]*20; q=P[np.hypot(*(P-q).T).argmin()]; v=c-q; print(f"{q[0]:.1f},{q[1]:.1f},{math.degrees(math.atan2(v[0],-v[1]))%360:.0f},6")


def walls(area,*ids):
    import shapely,detail,buildings,shopfront
    O={str(i):p for i,k,t,p in detail.load(str(WORK/'data'),area)['osm']+detail.traced(WORK/'data') if 'building' in t and len(p)>3}; road=pickle.load(open(WORK/'build'/area/'scene.pkl','rb'))['road']; shapely.prepare(road)
    for k in ids:
        if k not in O: print(k,'is no building of this map'); continue
        shopfront.survey().setdefault(k,{'walls':[]}); P=buildings.trimmed(k,{},O[k],road,Counter())
        if P is None: print(k,'left out'); continue
        r=shapely.get_coordinates(P.exterior); out=[]
        for a,v in zip(r,r[1:]-r[:-1]):
            l=np.hypot(*v)
            if l<1: continue
            n=np.array([v[1],-v[0]])/l; m=a+v/2; out.append(f"{(180-math.degrees(math.atan2(n[0],n[1])))%360:.0f}:{l:.1f}{'*' if road.intersects(shapely.LineString([m+n*.3,m+n*9])) else ''}")
        print(k,' '.join(out))


if __name__=='__main__': {'walls':walls,'draw':draw,'merge':merge,'spots':spots}[sys.argv[1]](*sys.argv[2:])
