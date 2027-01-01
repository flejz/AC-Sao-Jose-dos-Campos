"""Short words to write fronts.json by hand: every function returns one item, a = [left, bottom, right, top] in metres (see pipeline/shopfront.py).
SP is an open shop: glazed="#rrggbb" (or True) puts glass with frames of that colour in front; inside="shelves", "cars", "food", "office" or "clothes" says what stands behind it, else the words on the sign decide, and shelves when they say nothing.

    from street_items import *
    F = {"655422063": front("PHOTO", 9, wall(260, 8.9, "#e2571e", P([0, 4, None, 5], "#23306e", .3), T([.5, 4.2, 5, 4.8], "LOJAS CEM"), SH([.4, 0, 6, 3])))}
    save(F, "TAG")      # writes WORK/drafts/fronts_TAG.json, for street_draw.py
"""
import json, os
from pathlib import Path

def _(k,a,**o): return {"k":k,"at":[None if v is None else round(v,2) for v in a],**o}
def P(a,c,out=None,**o): return _("panel",a,c=c,**({} if out is None else {"out":out}),**o)
def T(a,t,ink="#ffffff",font="bold",**o): return _("text",a,t=t,ink=ink,font=font,**o)
def L(a,name,**o): return _("logo",a,name=name,**o)
def SH(a,c="#a8aaac",out=-.18,**o): return _("shutter",a,c=c,out=out,**o)
def SP(a,glazed=None,out=-.9,**o): return _("shop",a,out=out,**({"glazed":"#3a3e42" if glazed is True else glazed} if glazed else {}),**o)
def G(a,panes=(2,1),frame="#d8d8d4",out=-.14,**o): return _("glass",a,panes=list(panes),frame=frame,out=out,**o)
def W(a,n,size,frame="#d8d8d4",panes=(2,1),**o): return _("windows",a,n=list(n),size=list(size),frame=frame,panes=list(panes),**o)
def C(a,c="#55585c",out=1.3,**o): return _("canopy",a,c=c,out=out,**o)
def A(a,c,out=1.1,**o): return _("awning",a,c=c,out=out,**o)
def D(a,c="#5c6066",out=-.1,**o): return _("door",a,c=c,out=out,**o)
def GT(a,c="#8a9094",out=-.12,**o): return _("gate",a,c=c,out=out,**o)
def LV(a,c="#8c9094",**o): return _("louvre",a,c=c,**o)
def DS(a,c,**o): return _("disc",a,c=c,**o)
def PL(a,c,pts,**o): return _("poly",a,c=c,pts=pts,**o)
def wall(to,h,paint,*items,**o): return {"to":to,**({"len":o.pop("len")} if "len" in o else {}),"h":h,"paint":paint,**{k:v for k,v in o.items() if k!="blades"},"items":list(items),**({"blades":o["blades"]} if "blades" in o else {})}
def front(photo,top,*walls,date="2021-07"): return {"photo":str(photo),"date":date,"top":top,"walls":list(walls)}
def save(F, tag):
    f = Path(os.environ.get("SJC_WORK", "D:/ac-sjc")) / f"drafts/fronts_{tag}.json"; f.parent.mkdir(exist_ok=True); f.write_text(json.dumps(F, ensure_ascii=False), encoding="utf8"); print(f, len(F), "fronts")
