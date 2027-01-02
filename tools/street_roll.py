"""One long straightened picture of each side of a street, made of slices of many photos: the quickest way to note a whole street of houses.

python -X utf8 tools/street_roll.py TAG PIECE [S0 S1] [SIDES=LR] [DIR=both|fw|back] [DX=0]    after the walk of tools/street_photos.py AREA "STREET" TAG

Writes WORK/drafts/roll_TAG_PIECE_N.jpg and pho_TAG_PIECE.json (building -> photo, for "_photo"). Bars below the picture: building (last 5 digits), width, set-back behind
the picture plane; yellow = open, green = in the survey or in a draft. A house set back D metres shows about 0.8 D further along in pictures of the rear camera and 0.8 D
earlier in those of the front one: go by the order of the plots and house numbers, not by the bar right below. DX moves all cameras along the street; SHS='SEQUENCE=S:METRES,S:METRES;...' those of one drive.
OUT=NAME writes both files under another name: use it to try something on a street that is finished.
"""
import sys,glob,json
tag,part=sys.argv[1:3]; opt=sys.argv[3:]+[None]*6; S0=float(opt[0] or 0); S1=float(opt[1] or 1e9); sides=opt[2] or 'LR'; want=opt[3] or 'both'; DX=float(opt[4] or 0)
import os; from pathlib import Path as P0; R0=str(P0(__file__).resolve().parent.parent).replace('\\','/')+'/'; W0=os.environ.get('SJC_WORK','D:/ac-sjc'); src=open(R0+'tools/street_walls.py',encoding='utf8').read().split('def plan():')[0]
sys.argv=['x','none',tag,part]; exec(compile(src.replace("Path(__file__)","Path(R0+'tools/street_walls.py')"),'sw','exec'))
import detail,functools; from concurrent.futures import ThreadPoolExecutor
done=set()
for f in [R0+'survey/centro/fronts.json',R0+'survey/centro/buildings.json',*glob.glob(W0+'/drafts/fronts_*.json'),*glob.glob(W0+'/drafts/facts_*.json')]: done|=set(json.load(open(f,encoding='utf8')))
K=int(os.environ.get('K',32)); LEN=1920//K; UP=float(os.environ.get('UP',7)); UP=int(UP); DN=1; TILE=3.; S1=min(S1,line.length)
raw=detail.load(str(WORK/'data'),area)['osm']; cross=[]
for i,k,t,p in raw:
    if k=='way' and t.get('highway') and t.get('name') and len(p)>1:
        x=line.intersection(shapely.LineString(p))
        if not x.is_empty and x.geom_type=='Point': cross.append((line.project(x),t['name']))
cross=[c for n,c in enumerate(cross) if not any(c[1]==d[1] and abs(c[0]-d[0])<25 for d in cross[:n])]
@functools.lru_cache(12)
def img(i): m=Image.open(fetch(i)).convert('RGB'); m.thumbnail((2600,2600)); return np.asarray(m)
ss=np.arange(0,line.length+.01,1/K); 
def frame(s): p,u=at(float(s)); return p,u
step=np.arange(0,line.length+1,1.); fr=[frame(min(s,line.length)) for s in step]; Pp=np.array([f[0] for f in fr]); Uu=np.array([f[1] for f in fr])
def P_(s,off,sg): p=np.c_[np.interp(s,step,Pp[:,0]),np.interp(s,step,Pp[:,1])]; u=np.c_[np.interp(s,step,Uu[:,0]),np.interp(s,step,Uu[:,1])]; return p+sg*off*np.c_[-u[:,1],u[:,0]]
VP={'yaf1':[.455,.915]}  # where the far end of the street stands in the pictures of this dashcam, as parts of width and height
def aim(i,st):  # compass and tilt that put the far end of the street on the vanishing point seen in the photos of this drive
    from scipy.optimize import fsolve
    vx,vy=VP.get(i['sequence'][:6],VP['yaf1']); far=np.array([[i['p'][0]+math.sin(st)*900,i['y'],i['p'][1]-math.cos(st)*900]])
    def e(v): j=dict(i); j['computed_compass_angle']=math.degrees(st)+v[0]; j['up']=v[1]; q,z=project(j,far); return q[0]-[vx,vy]
    return fsolve(e,[3,.35])
AIM={}; SHS={q.split('=')[0]:[tuple(map(float,x.split(':'))) for x in q.split('=')[1].split(',')] for q in os.environ.get('SHS','').split(';') if q}
def DR(k,s): v=SHS.get(k,SHS.get('all',[(0,0)])); return float(np.interp(s,[a for a,_ in v],[b for _,b in v]))  # SHS='seq=s:metres,s:metres;...' moves the cameras that many metres towards larger s
SH=dict((a,float(b)) for a,b in (q.split(':') for q in os.environ.get('SH','').split(',') if q)); BASE=SH.get('all',0)
good=[i for i in good if line.distance(shapely.Point(i['x'],i['z']))<24]  # the walk snaps photos of parallel streets on to this one
for i in good:  # the windscreen camera of yaf1 looks 5.6 degrees right of the way it drives (vanishing point at .45,.72 of the picture); its compass jumps by up to 40 degrees, the street does not. SH=SEQUENCE:METRES moves the photos of one drive on, in the way it drives
    if i['fw'] is None: continue
    dd=1 if i['fw'] else -1; m=DR(i['sequence'][:6],i['s']); i['s']=float(i['s']+m); i['bad']=not 0<=i['s']<=line.length; i['s']=float(np.clip(i['s'],0,line.length)); c,u=at(i['s']); u=u*dd; i['p']=c+np.array([-u[1],u[0]])*1.
    if (i.get('creator') or {}).get('username')=='yaf1' or i['sequence'][:6] in VP:
        st=math.atan2(u[0],-u[1]); k=i['sequence'],str(i.get('camera_parameters')); 
        if k not in AIM: AIM[k]=aim(i,st)
        i['computed_compass_angle']=math.degrees(st)+AIM[k][0]; i['up']=AIM[k][1]
Q={}
for i in good:
    if i['fw'] is not None: Q.setdefault((i['sequence'][:6],i['fw']),[]).append(i)
print({(k[0],'fw' if k[1] else 'back'):(len(v),round(min(i['s'] for i in v)),round(max(i['s'] for i in v)),v[0]['creator']['username'],time.strftime('%y-%m',time.gmtime(v[0]['captured_at']/1000)),v[len(v)//2]['id'],k[0] in VP) for k,v in Q.items()})
out=[]; pho={}
def info(side):
    B={}
    for r in rows:
        if r[0]!=side: continue
        a,b=sorted((line.project(shapely.Point(r[5])),line.project(shapely.Point(r[6])))); d=line.distance(shapely.LineString([r[5],r[6]])); B.setdefault(str(r[2]),[]).append((a,b,d,r[7]))
    return B
plan=[]
for side in sides:
    B=info(side); sg=1 if side=='R' else -1; allr=[x for v in B.values() for x in v]; 
    if not allr: continue
    off=float(np.clip(np.percentile([x[2] for x in allr],15),4.5,12)); ys=sorted((((x[0]+x[1])/2,x[3]) for x in allr if x[2]<off+5 or min(a[2] for a in allr)>=off+5)); yx=[a for a,_ in ys]; yy=[b for _,b in ys]
    for fw in (True,False):
        if want!='both' and (want=='fw')!=fw: continue
        C=[i for i in good if i['fw'] is fw and not i.get('bad')]; d=1 if fw else -1
        tiles=[]
        for s in np.arange(S0,S1,TILE):
            best=None; m=P_(np.array([s+TILE/2]),off,sg)[0]; g=np.interp(s,yx,yy)
            for i in C:
                lead=(s+TILE/2-(i['s']+DX))*d
                if not 1.5<lead<22: continue
                q,z=project(i,np.array([[m[0],g+1.5,m[1]],[m[0],g+4,m[1]]]));
                a=P_(np.array([s,s+TILE]),off,sg); q2,z2=project(i,np.c_[a[:,0],[g+1,g+1],a[:,1]])
                if z2.min()<1 or q2[:,0].min()<.01 or q2[:,0].max()>.99: continue
                sc=-abs(lead-off*.8)+(i['captured_at']>1.62e12)*1.5+i['width']/3000
                if best is None or sc>best[0]: best=(sc,i)
            tiles.append((s,best and best[1]))
        cov=np.mean([t[1] is not None for t in tiles])
        print(side,'fw' if fw else 'back',f'plane {off:.1f} m, cover {cov:.2f}')
        if cov>.03: plan.append((side,sg,off,fw,tiles,B,yx,yy))
list(ThreadPoolExecutor(4).map(fetch,{t[1]['id'] for p in plan for t in p[4] if t[1]}))
H=(UP+DN)*K; LAB=52
for side,sg,off,fw,tiles,B,yx,yy in plan:
    for a0 in np.arange(S0,S1,LEN):
        R=Image.new('RGB',(LEN*K,H+LAB)); T=[t for t in tiles if a0<=t[0]<a0+LEN]; 
        last=None; d=ImageDraw.Draw(R); X0=(lambda s:(LEN-(s-a0))*K) if side=='R' else (lambda s:(s-a0)*K)
        for s,i in T:
            x0=round((s-a0)*K)
            if i is None: continue
            n=int(TILE*K); sx=s+(np.arange(n)+.5)/K; h=np.arange(UP,-DN,-1/K)[:H]; X=P_(sx,off,sg); g=np.interp(sx,yx,yy)
            j=dict(i); 
            if DX: p,u=at(i['s']); j['p']=i['p']+u*DX
            XX=np.c_[np.tile(X[:,0],H),(np.tile(g,H)+np.repeat(h,n)),np.tile(X[:,1],H)]; q,z=project(j,XX); m=img(i['id']); hh,w=m.shape[:2]; x,y=(q[:,0]*w).astype(int),(q[:,1]*hh).astype(int); ok=(x>=0)&(x<w)&(y>=0)&(y<hh)&(z>.5); o=np.zeros((n*H,3),'u1'); o[ok]=m[y[ok],x[ok]]; o=o.reshape(H,n,3); v=o[H//2:].mean()
            if v<95: o=(255*(o/255.)**(.55 if v<60 else .72)).astype('u1')
            o=o[:,::-1] if side=='R' else o; x0=LEN*K-x0-n if side=='R' else x0; R.paste(Image.fromarray(o),(x0,0)); 
            if i['sequence']!=last: last=i['sequence']; d.text((x0+2,36),last[:6]+time.strftime(' %y-%m',time.gmtime(i['captured_at']/1000)),fill='white',font=F,stroke_width=2,stroke_fill='black')
        for k in range(0,10,3): yk=(UP-k)*K; d.line((0,yk,8,yk),fill='cyan',width=2)
        for s in range(int(a0),int(a0+LEN)+1,10): x=X0(s); d.line((x,H-8,x,H),fill='cyan',width=2); d.text((x+2,H-16),str(s),fill='cyan',font=F,stroke_width=1,stroke_fill='black')
        d.text((4,2),f"{side} {'fw' if fw else 'back'} {tag}",fill='yellow',font=F,stroke_width=2,stroke_fill='black')
        for s,nm in cross:
            if a0<=s<a0+LEN: d.line((min(X0(s-5),X0(s+5)),H-3,max(X0(s-5),X0(s+5)),H-3),fill='#ff40ff',width=5), d.text((X0(s),20),'| '+nm,fill='#ff80ff',font=F,stroke_width=2,stroke_fill='black')
        n=0
        for b,v in sorted(B.items(),key=lambda q:min(x[0] for x in q[1])):
            a,c=min(x[0] for x in v),max(x[1] for x in v); e=min(x[2] for x in v)
            if c<a0 or a>a0+LEN: continue
            y=H+2+(n%2)*25; n+=1; col='#30a040' if b in done else '#ffe000'; xa,xb=sorted((X0(a),X0(c))); d.rectangle((xa,y,xb,y+5),fill=col); d.text((min(max(xa,0),LEN*K-90),y+6),f'{b[-5:]} {c-a:.0f} -{e-off:.0f}',fill=col,font=F)
            near=[i for s,i in tiles if i and a-1<=s+1.5<=c+1]
            if near: pho[b+('f' if fw else 'b')]=near[len(near)//2]['id']
        if np.asarray(R)[:H].mean()>12: out.append(R)
f=DRAFTS/f"pho_{os.environ.get('OUT',tag)}_{part}.json"; old=json.load(open(f)) if f.exists() else {}; json.dump({**old,**pho},open(f,'w'))
N=6
for k in range(0,len(out),N):
    S=Image.new('RGB',(LEN*K,(H+LAB+4)*len(out[k:k+N])))
    for n,o in enumerate(out[k:k+N]): S.paste(o,(0,n*(H+LAB+4)))
    p=DRAFTS/f"roll_{os.environ.get('OUT',tag)}_{part}_{k//N}.jpg"; S.save(p,quality=88); print(p,S.size)
