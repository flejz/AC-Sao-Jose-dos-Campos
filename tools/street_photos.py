"""Walk down a street: prints every wall on both sides in order, and draws the building numbers on photos taken along it.

Usage: python -X utf8 tools/street_photos.py AREA "STREET" TAG [METRES BETWEEN PHOTOS] [PIECE]   writes WORK/photos/strip_TAG_N.jpg, or strip_TAG_PIECE_N.jpg

Each line gives the side, the metres along the street where the wall starts and ends, the building, its width and the way it faces. Photos that look sideways come last, on their own sheets; their compass is often wrong, so trust the order of the shops there.
The numbers can still be up to 6 m off along the street: count the shops and use house numbers. If WORK/drafts/names.json exists (see street_names.py), names of places nearby are listed too.
"""
import glob,json,math,os,pickle,sys,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import numpy as np, shapely
from PIL import Image,ImageDraw,ImageFont
from scipy.spatial import cKDTree
ROOT = Path(__file__).resolve().parent.parent; WORK = Path(os.environ.get("SJC_WORK", "D:/ac-sjc")); DRAFTS = WORK / "drafts"  # one JSON file of fronts per street
sys.path[:0]=[str(ROOT/'pipeline'),str(ROOT/'tools')]
import photos,detail,surface,buildings; from collections import Counter; from photos import TILT,fetch,near
area,name,tag=sys.argv[1:4]; step=float(sys.argv[4]) if len(sys.argv)>4 else 12; part=int(sys.argv[5]) if len(sys.argv)>5 else 0; piece=f'{part}_' if part else ''
net=pickle.load(open(WORK/'build'/area/'heights.pkl','rb')); surface.settle(net); Gd=surface.Ground(net); D=detail.load(str(WORK/'data'),area)['osm']+detail.traced(WORK/'data')
facts=json.load(open(ROOT/'survey'/area/'buildings.json',encoding='utf8')); done=json.load(open(ROOT/'survey'/area/'fronts.json',encoding='utf8'))
names=DRAFTS/'names.json'; near_=json.loads(names.read_text(encoding='utf8')) if names.exists() else {}
C=np.vstack([c['xz'] for c in net['chains']]); T=np.vstack([np.gradient(c['xz'],axis=0) for c in net['chains']]); T/=np.maximum(np.hypot(*T.T),1e-9)[:,None]; street=cKDTree(C)
known={t['name'] for i,k,t,p in D if k=='way' and t.get('highway') and t.get('name')}
if name not in known: import difflib; raise SystemExit(f'no street {name!r} on the map; near names: {difflib.get_close_matches(name,known,6,.5)}')
line=shapely.line_merge(shapely.union_all([shapely.LineString(p) for i,k,t,p in D if k=='way' and t.get('highway') and t.get('name')==name])); parts=sorted(shapely.get_parts(line),key=lambda l:-l.length); line=parts[part]; print(name,'pieces, longest first:',[round(l.length) for l in parts],f'; this is number {part}, run again with the next number for the others')
if line.coords[0][0]>line.coords[-1][0]: line=line.reverse()
REACH=34; road=pickle.load(open(WORK/'build'/area/'scene.pkl','rb'))['road']; shapely.prepare(road)  # shops behind a forecourt stand up to 30 m back
B={i:(t,p) for i,k,t,p in D if 'building' in t and k=='way' and len(p)>3 and line.distance(shapely.Point(p[0]))<REACH+60}; B={i:b for i,(t,p) in B.items() for b in (buildings.trimmed(str(i),t,p,road,Counter()),) if b is not None}; ids=list(B); tree=shapely.STRtree([B[i] for i in ids]); rows=[]
for n in tree.query(line.buffer(REACH)):
    b=ids[n]; ring=shapely.get_coordinates(shapely.geometry.polygon.orient(B[b],1).exterior)
    for A,E in zip(ring,ring[1:]):
        L=float(np.hypot(*(E-A))); m=(A+E)/2
        if L<1.5: continue
        nn=np.array([(E-A)[1],-(E-A)[0]])/L; s=line.project(shapely.Point(m)); q=np.array(line.interpolate(s).coords[0]); v=q-m; d=np.hypot(*v)
        if d>REACH or v@nn/max(d,.1)<.75: continue
        see=shapely.LineString([m+nn*.3,q])
        if any(ids[k]!=b and shapely.intersection(B[ids[k]],see).length>1 for k in tree.query(see,predicate='intersects')): continue
        a,z=line.project(shapely.Point(A)),line.project(shapely.Point(E)); t=np.array(line.interpolate(min(s+1,line.length)).coords[0])-np.array(line.interpolate(max(s-1,0)).coords[0]); side='L' if t[0]*(m-q)[1]-t[1]*(m-q)[0]<0 else 'R'
        rows.append((side,min(a,z),b,L,round(math.degrees(math.atan2(nn[0],-nn[1])))%360,A,E))
rows.sort(key=lambda r:(r[0],r[1]))
RD=[(t['name'],shapely.LineString(p)) for i,k,t,p in D if k=='way' and t.get('highway') and t.get('name') and len(p)>1]; RT=shapely.STRtree([r[1] for r in RD]); mine=lambda b:RD[int(RT.nearest(B[b]))][0]==name
other={k for f in glob.glob(str(DRAFTS/'fronts_*.json')) for k in json.load(open(f,encoding='utf8'))}
for r in rows:
    k=str(r[2]); o=near_.get(k,[]); print(r[0],f'{r[1]:.0f}-{r[1]+r[3]:.0f}m',k,f'{r[3]:.1f}m to {r[4]}','DONE' if k in done or k in other else 'mine' if mine(r[2]) else 'other street',facts.get(k,{}).get('building:levels','-'),facts.get(k,{}).get('sign') or '','|','; '.join(f'{x[1][:26]} ({x[2][-14:]})' for x in o if x[0]<9))
I=[]
for s in np.arange(60,line.length+60,150): I+=near(*line.interpolate(min(s,line.length)).coords[0],95)
I=list({i['id']:i for i in I}.values()); good=[]
for i in I:
    a=math.radians(i['computed_compass_angle']); h=np.array([math.sin(a),-math.cos(a)]); q=np.array([i['x'],i['z']]); d,k=street.query(q,k=60); d=d+40*(np.abs(T[k]@h)<.85); k=k[d.argmin()]; r=np.array([-T[k][1],T[k][0]]); off=(q-C[k])@r; i['p']=q+r*(np.clip(off,-2.5,2.5)-off); i['y']=float(Gd(*i['p'][:,None])[0])+1.5
    s=line.project(shapely.Point(i['p'])); dd=line.distance(shapely.Point(i['p'])); t=np.array(line.interpolate(min(s+2,line.length)).coords[0])-np.array(line.interpolate(max(s-2,0)).coords[0]); t/=max(np.hypot(*t),.1)
    if dd>5 or line.distance(shapely.Point(i['x'],i['z']))>12: continue  # moved onto the street above, a drive along the next street would pass as well
    i['s']=s; i['fw']=None if abs(t@h)<.8 else bool(t@h>0); good.append(i)
new=[i['s'] for i in good if i['captured_at']>=1.6e12]; old=len(good); good=[i for i in good if i['captured_at']>=1.6e12 or not new or min(abs(i['s']-s) for s in new)>25]; print(f"{sum(i['captured_at']<1.6e12 for i in good)} photos from before September 2020 where there are none newer: shops may have changed")
def project(i,P):
    a=math.radians(i['computed_compass_angle']); up=TILT.get((i.get('creator') or {}).get('username'),0); f=np.array([math.sin(a),up,-math.cos(a)]); f/=np.linalg.norm(f); s=np.cross(f,[0,1.,0]); s/=np.linalg.norm(s); u=np.cross(s,f); v=P-np.array([i['p'][0],i['y'],i['p'][1]]); z=v@f; x,y=v@s/np.maximum(z,.1),-(v@u)/np.maximum(z,.1); F,k1,k2=(list(i.get('camera_parameters') or [])+[.8,0,0])[:3]; r2=np.minimum(x*x+y*y,2.2); g=F*(1+k1*r2+k2*r2*r2); return np.c_[x*g+.5,y*g*i['width']/i['height']+.5],z
DRAFTS.mkdir(exist_ok=True); pickle.dump(([(*r,float(Gd(*((r[5]+r[6])/2)[:,None])[0])) for r in rows],good,np.array(line.coords),area),open(DRAFTS/f'walk_{tag}_{part}.pkl','wb'))  # for street_walls.py
pick=[]
for fw in (True,False,None):
    for s in np.arange(0,line.length,step):
        c=[i for i in good if i['fw']==fw and s<=i['s']<s+step]
        if c: pick.append(max(c,key=lambda i:(i['captured_at']>1.62e12)*.3+i['width']/4000+(i.get('quality_score') or 0)))
print(len(good),'photos along it,',len(pick),'picked: forward',sum(i['fw'] is True for i in pick),'sideways',sum(i['fw'] is None for i in pick)); files=list(ThreadPoolExecutor(4).map(lambda i:fetch(i['id']),pick)); W,H=1000,563; F=ImageFont.truetype('arialbd',17)
for n in range(0,len(pick),4):
    O=Image.new('RGB',(2*W,2*H))
    for j,(i,f) in enumerate(zip(pick[n:n+4],files[n:n+4])):
        m=photos.bright(Image.open(f).convert('RGB')); m=m.resize((W,min(H,int(W*m.height/m.width)))); d=ImageDraw.Draw(m)
        for side,s0,b,L,to,A,E in rows:
            c=(A+E)/2; g=float(Gd(*c[:,None])[0]); q,z=project(i,np.array([[A[0],g,A[1]],[E[0],g,E[1]],[A[0],g+4,A[1]],[E[0],g+4,E[1]],[c[0],g+4,c[1]]]))
            if (z<2).any() or np.hypot(*(c-i['p']))>48: continue
            q=q*m.size
            for u,v in ((0,2),(1,3)): d.line((*q[u],*q[v]),fill='yellow',width=2)
            if abs(q[0][0]-q[1][0])>14: d.text((q[4][0]-18,q[4][1]-20),str(b)[-4:],fill='yellow',font=F,stroke_width=2,stroke_fill='black')
        d.text((4,4),f"{i['id']} {time.strftime('%Y-%m',time.gmtime(i['captured_at']/1000))} s={i['s']:.0f} { {True:'forward',False:'back',None:'sideways'}[i['fw']]}",fill='cyan',font=F,stroke_width=2,stroke_fill='black'); O.paste(m,(j%2*W,j//2*H))
    p=f'{WORK}/photos/strip_{tag}_{piece}{n//4}.jpg'; O.save(p,quality=88); print(p)
