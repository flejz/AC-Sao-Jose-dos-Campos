"""Three aids for drawing the shops of a street, after street_photos.py has walked it.

python -X utf8 tools/street_walls.py plan TAG PIECE                     the street from above with every building number, name and the metres along it: WORK/drafts/plan_TAG_PIECE_N.jpg
python -X utf8 tools/street_walls.py walls TAG PIECE OUT ID[:TO[:PHOTO[:SHIFT]]] ...    walls seen straight on, with a metre scale: WORK/drafts/OUT_TAG_N.jpg
python -X utf8 tools/street_walls.py sheet TAG PIECE [ID,ID...]          two photos of every building not surveyed yet, the wall framed up to 6 m: WORK/drafts/sh_TAG_PIECE_N.jpg

ID is the building, TO the way the wall faces (without it, the widest wall), PHOTO one photo instead of the best two, SHIFT metres to move the picture along the wall when the photo sits wrong.
"""
import json,math,os,pickle,sys,time
from pathlib import Path
import numpy as np,shapely
from PIL import Image,ImageDraw,ImageFont
ROOT=Path(__file__).resolve().parent.parent; WORK=Path(os.environ.get('SJC_WORK','D:/ac-sjc')); DRAFTS=WORK/'drafts'
sys.path[:0]=[str(ROOT/'pipeline'),str(ROOT/'tools')]
from photos import TILT,fetch
do,tag,part,*rest=sys.argv[1:]; rows,good,line,area=pickle.load(open(DRAFTS/f'walk_{tag}_{part}.pkl','rb')); line=shapely.LineString(line); F=ImageFont.truetype('arialbd',14)
for i in good:
    if (i.get('creator') or {}).get('username')=='and_eng':  # sits about 15 m too far back and its compass is up to 15 degrees off: the direction of the street is better. The vanishing point was seen at .47 of the width and .70 of the height
        p,q=(np.array(line.interpolate(min(line.length,max(0,i['s']+d))).coords[0]) for d in (0,-25)); v=q-p
        if np.hypot(*v)>1: i['computed_compass_angle']=math.degrees(math.atan2(v[0],-v[1]))+2.1; i['up']=.19; i['p']=i['p']+6*v/np.hypot(*v)


def at(s): p=np.array(line.interpolate(s).coords[0]); q=np.array(line.interpolate(s-6).coords[0]); r=np.array(line.interpolate(s+6).coords[0]); u=(r-q)/np.hypot(*(r-q)); return p,u


def project(i,P):
    a=math.radians(i['computed_compass_angle']); up=i.get('up',TILT.get((i.get('creator') or {}).get('username'),0)); f=np.array([math.sin(a),up,-math.cos(a)]); f/=np.linalg.norm(f); s=np.cross(f,[0,1.,0]); s/=np.linalg.norm(s); u=np.cross(s,f); v=P-np.array([i['p'][0],i['y'],i['p'][1]]); z=v@f; x,y=v@s/np.maximum(z,.1),-(v@u)/np.maximum(z,.1); K,k1,k2=(list(i.get('camera_parameters') or [])+[.8,0,0])[:3]; r2=np.minimum(x*x+y*y,2.2); g=K*(1+k1*r2+k2*r2*r2); return np.c_[x*g+.5,y*g*i['width']/i['height']+.5],z
def cams(A,E,y0,n,ext=2):
    out=[]; L=np.hypot(*(E-A)); m=(A+E)/2; nn=np.array([(E-A)[1],-(E-A)[0]])/L
    for i in good:
        v=m-i['p']; d=np.hypot(*v)
        if d>50 or -(v@nn)/d<.2: continue
        t=np.linspace(-ext/L,1+ext/L,9); P=np.array([[*(A+(E-A)*k),0] for k in t]); q,z=project(i,np.c_[P[:,0],P[:,0]*0+y0+2,P[:,1]]); ok=(z>2)&(q[:,0]>.01)&(q[:,0]<.99); c=ok.mean()
        out.append((c*1.5-.012*d+(.6 if 'up' in i else 0)-abs((v@nn)/d+.6),i))
    out.sort(key=lambda t:-t[0]); pick=[]
    for s,i in out:
        if all(np.hypot(*(i['p']-j['p']))>5 for _,j in pick): pick.append((s,i))
    return [i for _,i in pick[:n]]
def straight(i,A,E,y0,shift,H,ext,k):
    L=float(np.hypot(*(E-A))); u=(A-E)/L; a,b=np.meshgrid(np.arange(-ext,L+ext,1/k),np.arange(H,-1,-1/k)); P=np.c_[E[0]+u[0]*(a.ravel()+shift),y0+b.ravel(),E[1]+u[1]*(a.ravel()+shift)]; q,z=project(i,P); m=Image.open(fetch(i['id'])).convert('RGB'); w,h=m.size; x,y=(q[:,0]*w).astype(int),(q[:,1]*h).astype(int); ok=(x>=0)&(x<w)&(y>=0)&(y<h)&(z>1); o=np.zeros((len(P),3),'u1'); o[ok]=np.asarray(m)[y[ok],x[ok]]; S=Image.fromarray(o.reshape(*a.shape,3)); d=ImageDraw.Draw(S)
    if np.asarray(S).mean()<70: S=S.point([min(255,int(255*(v/255)**.65)) for v in range(256)]*3); d=ImageDraw.Draw(S)
    for v in range(0,int(L)+1): d.line(((v+ext)*k,S.height-(k*(1.3 if v%5 else 2)),(v+ext)*k,S.height),fill='yellow'); v%5==0 and d.text(((v+ext)*k+2,S.height-16),str(v),fill='yellow',font=F)
    for v in range(0,int(H)+1,3): d.line((0,(H-v)*k,14,(H-v)*k),fill='cyan',width=2); d.text((16,(H-v)*k-8),str(v),fill='cyan',font=F); d.line((0,(H-v)*k,S.width,(H-v)*k),fill=(0,140,140))
    for v in (0,L): d.line(((v+ext)*k,0,(v+ext)*k,S.height),fill='red',width=2)
    return S


def plan():
    import detail,network,rasterio; from rasterio.warp import transform as tr
    raw=detail.load(str(WORK/'data'),area)['osm']+detail.traced(WORK/'data'); B={i:(p,t) for i,k,t,p in raw if 'building' in t and k=='way' and len(p)>3 and line.distance(shapely.Point(p.mean(0)))<70}
    roads=[(t['name'],shapely.LineString(p)) for i,k,t,p in raw if k=='way' and t.get('highway') and t.get('name') and len(p)>1]
    ds=rasterio.open(next((WORK/'data').glob('inpe_*_202_142.tif'))); K=9.5; LEN=200; H=110
    out=[]
    for s0 in np.arange(0,line.length,LEN):
        a,_=at(s0); b,_=at(min(s0+LEN,line.length)); u=(b-a)/np.hypot(*(b-a)); v=np.array([-u[1],u[0]])   # v: right of travel
        W=int((LEN+10)*K); h=int(H*K); X,Y=np.meshgrid(np.arange(0,W,4),np.arange(0,h,4)); P=a+(X.ravel()/K-5)[:,None]*u+(Y.ravel()/K-H/2)[:,None]*v
        x,y=tr(network._TM.target_crs,ds.crs,P[:,0],-P[:,1]); c,r=~ds.transform*(np.array(x),np.array(y)); r=r.astype(int);c=c.astype(int); w=rasterio.windows.Window(c.min(),r.min(),np.ptp(c)+1,np.ptp(r)+1); A=ds.read([1,2,3],window=w); im=A[:,r-r.min(),c-c.min()].T.reshape(*X.shape,3); S=Image.fromarray(im).resize((W,h),Image.BICUBIC); d=ImageDraw.Draw(S)
        f=lambda p:[(float(((q-a)@u+5)*K),float(((q-a)@v+H/2)*K)) for q in np.atleast_2d(p)]
        for name,l in roads:
            if l.distance(shapely.Point((a+b)/2))<150: d.line(f(shapely.get_coordinates(l)),fill='#ff60ff',width=2); q=f(l.interpolate(.5,normalized=True).coords[0])[0]; d.text(q,name[:22],fill='#ffb0ff',font=F,stroke_width=1,stroke_fill='black')
        for i,(p,t) in B.items():
            q=f(p); d.line(q+[q[0]],fill='yellow' if int(i)>0 else 'orange',width=2); m=np.mean(q,0); d.text((m[0]-28,m[1]-8),f"{i}\n{t.get('name','')[:16]}{t.get('addr:housenumber','')} {t.get('building:levels','')}",fill='white',font=F,stroke_width=2,stroke_fill='black')
        for s in np.arange(s0,s0+LEN+1,10):
            if s<line.length: q=f(line.interpolate(s).coords[0])[0]; d.text(q,f'{s:.0f}',fill='cyan',font=F,stroke_width=2,stroke_fill='black')
        out.append(S)
    for k in range(0,len(out),2):
        O=Image.new('RGB',(out[0].width,sum(o.height+6 for o in out[k:k+2]))); y=0
        for o in out[k:k+2]: O.paste(o,(0,y)); y+=o.height+6
        p=DRAFTS/f'plan_{tag}_{part}_{k//2}.jpg'; O.save(p,quality=85); print(p,O.size)



def walls(out,*spec):
    T=[]
    for s in spec:
        b,to,ph,sh=(s.split(':')+['','',''])[:4]
        for r in rows:
            if str(r[2])!=b or (to and str(r[4])!=to): continue
            if not to and r[3]<max(q[3] for q in rows if str(q[2])==b): continue
            A,E,y0=r[5],r[6],r[7]; cs=[i for i in good if i['id']==ph] if ph else cams(A,E,y0,2); k=min(40,960/(r[3]+6))
            for i in cs:
                t=straight(i,A,E,y0,float(sh or 0),11 if r[3]<26 else 14,3,k); U=Image.new('RGB',(max(t.width,330),t.height+18)); U.paste(t,(0,18)); ImageDraw.Draw(U).text((2,1),f"{b} {r[3]:.1f}m to {r[4]} {r[0]}{r[1]:.0f} {i['id']} {time.strftime('%y-%m',time.gmtime(i['captured_at']/1000))}",fill='yellow',font=F); T.append(U)
            if not cs: print(s,'no photo')
    W=2000; x=y=h=n=0; S=Image.new('RGB',(W,2000))
    def put():
        nonlocal n; p=DRAFTS/f'{out}_{tag}_{n}.jpg'; S.crop((0,0,W,y+h)).save(p,quality=88); print(p); n+=1
    for t in T:
        if x+t.width>W: x=0; y+=h+4; h=0
        if y+t.height>2000: put(); S=Image.new('RGB',(W,2000)); x=y=h=0
        S.paste(t,(x,y)); x+=t.width+6; h=max(h,t.height)
    put()


def sheet(ids=''):
    """Residential streets: two photos of every building without facts or a front, in order along the street."""
    import glob; from concurrent.futures import ThreadPoolExecutor
    only=ids.split(',') if ids else None; done=set().union(*(json.load(open(f,encoding='utf8')) for f in [*(ROOT/'survey').glob('*/fronts.json'),*(ROOT/'survey').glob('*/buildings.json'),*glob.glob(str(DRAFTS/'fronts_*.json')),*glob.glob(str(DRAFTS/'facts_*.json'))])); best={}; W,H=500,340
    for r in rows:
        b=str(r[2])
        if b in only if only else b not in done:
            if b not in best or r[3]>best[b][3]: best[b]=r
    def ok(r,i):
        A,E,y0=r[5:8]; q,z=project(i,np.array([[*(A*(1-k)+E*k),0] for k in (0,.25,.5,.75,1)])[:,[0,2,1]]+[0,y0+3,0]); return z.min()>1 and ((q[:,0]>-.05)&(q[:,0]<1.05)).sum()>=3
    T=[(b,r,[i for i in cams(r[5],r[6],r[7],9,0) if ok(r,i)][:2]) for b,r in best.items()]; list(ThreadPoolExecutor(4).map(lambda i:fetch(i['id']),list({i['id']:i for t in T for i in t[2]}.values())))
    print(len(T),'buildings; no photo:',[t[0] for t in T if not t[2]]); T=[t for t in T if t[2]]
    for s in range(0,len(T),10):
        S=Image.new('RGB',(4*W,5*H)); g=ImageDraw.Draw(S)
        for n,(b,r,cs) in enumerate(T[s:s+10]):
            for k,i in enumerate(cs):
                A,E,y0=r[5:8]; m=Image.open(fetch(i['id'])).convert('RGB'); m.thumbnail((2400,2400)); w,h=m.size
                q,z=project(i,np.array([[A[0],y0,A[1]],[E[0],y0,E[1]],[E[0],y0+6,E[1]],[A[0],y0+6,A[1]]])); q=q*(w,h)
                if (z<.5).any(): continue
                d=ImageDraw.Draw(m); d.polygon([tuple(v) for v in q],outline='yellow',width=3)
                x0,x1=np.clip([q[:,0].min(),q[:,0].max()],0,w); y0_,y1=np.clip([q[:,1].min(),q[:,1].max()],0,h); cx,cy=(x0+x1)/2,(y0_+y1)/2; cw=max((x1-x0)*1.9,(y1-y0_)*1.75*W/(H-16),420); cw=min(cw,w); ch=cw*(H-16)/W
                a=min(max(cx-cw/2,0),w-cw); c=min(max(cy-ch*.64,0),max(h-ch,0)); m=m.crop((int(a),int(c),int(a+cw),int(c+ch))).resize((W-4,H-16),Image.LANCZOS); v=np.asarray(m.crop((60,120,440,300))).mean(); m=m.point([min(255,int(255*(u/255)**(.55 if v<60 else .72))) for u in range(256)]*3) if v<90 else m
                x=(n%2*2+k)*W; y=n//2*H; S.paste(m,(x,y+15)); g.text((x+2,y-1),f"{b if k==0 else ''} {r[0]}{r[1]:.0f} {r[3]:.0f}m {i['id']} {time.strftime('%y-%m',time.gmtime(i['captured_at']/1000))}",fill='yellow',font=F)
        p=DRAFTS/f'sh_{tag}_{part}_{s//10}.jpg'; S.crop((0,0,2000,H*((len(T[s:s+10])+1)//2))).save(p,quality=86); print(p)


{'plan':plan,'walls':walls,'sheet':sheet}[do](*rest)
