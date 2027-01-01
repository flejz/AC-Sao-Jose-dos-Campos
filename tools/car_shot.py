"""Look at a vehicle of the traffic without the game, on the processor only:
blender -b --factory-startup -P tools/car_shot.py -- OUT_DIR LEVEL FILE.kn5 ...
Writes OUT_DIR/NAME_VIEW.png. LEVEL: 0 near, 1 from 35 m, 2 from 110 m.
Environment: VIEWS=f,s,r (front, side, rear corner; n nose, t tail, u from above, c and d close), RES=960x600, LIT=1 lamps on, CLAY=1 shape without paint.
"""
import bpy,sys,os,math,tempfile,numpy as np
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','pipeline')); import kn5
from mathutils import Vector
a=sys.argv[sys.argv.index('--')+1:]; out,lev,files=a[0],int(a[1]),a[2:]; LIT=os.environ.get('LIT'); CLAY=os.environ.get('CLAY'); W,H=map(int,os.environ.get('RES','960x600').split('x')); VIEWS=os.environ.get('VIEWS','f,s,r').split(',')
bpy.ops.wm.read_factory_settings(use_empty=True); sc=bpy.context.scene; sc.render.engine='CYCLES'; sc.cycles.device='CPU'; sc.render.threads_mode='FIXED'; sc.render.threads=8; sc.cycles.samples=48; sc.cycles.use_denoising=True; sc.render.resolution_x,sc.render.resolution_y=W,H; sc.view_settings.view_transform='Standard'
w=bpy.data.worlds.new('w'); sc.world=w; w.use_nodes=True; nt=w.node_tree; g=nt.nodes.new('ShaderNodeTexGradient'); co=nt.nodes.new('ShaderNodeTexCoord'); sep=nt.nodes.new('ShaderNodeSeparateXYZ'); ramp=nt.nodes.new('ShaderNodeValToRGB'); nt.links.new(co.outputs['Generated'],sep.inputs[0]); m=nt.nodes.new('ShaderNodeMapRange'); m.inputs[1].default_value=-1; nt.links.new(sep.outputs['Z'],m.inputs[0]); nt.links.new(m.outputs[0],ramp.inputs[0]); nt.links.new(ramp.outputs[0],nt.nodes['Background'].inputs[0]); nt.nodes['Background'].inputs[1].default_value=.75
e=ramp.color_ramp.elements; e[0].position=.49; e[0].color=(.12,.12,.12,1); e[1].position=1; e[1].color=(.28,.45,.8,1)
for q,c in ((.5,(.2,.19,.17,1)),(.525,(.25,.25,.22,1)),(.54,(.8,.85,.9,1)),(.7,(.5,.65,.9,1))): x=e.new(q); x.color=c
s=bpy.data.objects.new('sun',bpy.data.lights.new('sun','SUN')); s.data.energy=2.6; s.data.angle=.02; s.rotation_euler=(math.radians(42),math.radians(12),math.radians(35)); sc.collection.objects.link(s)
bpy.ops.mesh.primitive_plane_add(size=200); gr=bpy.data.materials.new('g'); gr.use_nodes=True; b=gr.node_tree.nodes['Principled BSDF']; b.inputs['Base Color'].default_value=(.11,.11,.115,1); b.inputs['Roughness'].default_value=.85; bpy.context.object.data.materials.append(gr)
TMP=tempfile.TemporaryDirectory(ignore_cleanup_errors=True)  # of its own, so that several can run at once
def walk(n,at=np.zeros(3)):
    if n['type']==1: at=at+np.array(n['matrix'][12:15])
    if n['type']==2: yield n,np.frombuffer(n['vertices'],'<f4').reshape(-1,11),at
    for c in n['children']: yield from walk(c,at)
def load(f,x0):
    K=kn5.loads(open(f,'rb').read()); T={}; M=[]
    for _,n,d in K['textures']: q=os.path.join(TMP.name,n); open(q,'wb').write(d); T[n]=bpy.data.images.load(q,check_existing=False)
    for m in K['materials']:
        mt=bpy.data.materials.new(m['name']); mt.use_nodes=True; nt=mt.node_tree; b=nt.nodes['Principled BSDF']; S={s[0]:s[2] for s in m['samples']}
        if not CLAY:
            t=nt.nodes.new('ShaderNodeTexImage'); t.image=T[S['txDiffuse']]; nt.links.new(t.outputs[0],b.inputs['Base Color'])
        else: b.inputs['Base Color'].default_value=(.4,.4,.4,1)
        b.inputs['Roughness'].default_value=.45 if CLAY else .7
        if 'txMaps' in S and not CLAY:
            t2=nt.nodes.new('ShaderNodeTexImage'); t2.image=T[S['txMaps']]; t2.image.colorspace_settings.name='Non-Color'; sp=nt.nodes.new('ShaderNodeSeparateColor'); nt.links.new(t2.outputs[0],sp.inputs[0]); mr=nt.nodes.new('ShaderNodeMapRange'); mr.inputs[3].default_value=.8; mr.inputs[4].default_value=.03; nt.links.new(sp.outputs[1],mr.inputs[0]); nt.links.new(mr.outputs[0],b.inputs['Roughness'])
        if m['name'] in('lamp','tail','brake','turn_left','turn_right'): nt.links.new(t.outputs[0],b.inputs['Emission Color']) if not CLAY else 0; b.inputs['Emission Strength'].default_value=2
        M.append(mt)
    for n,v,at in walk(K['root']):
        if n['lod_in']!=(0,35,110)[lev]: continue
        if n['name'].split('_')[0] in('lamp','tail','brake','turn') and not LIT: continue
        P=v[:,:3]+at; P=np.c_[P[:,0]+x0,-P[:,2],P[:,1]]; I=np.frombuffer(n['indices'],'<u2').reshape(-1,3); N=np.c_[v[:,3],-v[:,5],v[:,4]]
        me=bpy.data.meshes.new(n['name']); me.from_pydata(P.tolist(),[],I.tolist()); me.polygons.foreach_set('use_smooth',[True]*len(I)); u=me.uv_layers.new(); q=v[I.ravel()][:,6:8].copy(); q[:,1]=1-q[:,1]; u.data.foreach_set('uv',q.ravel()); me.normals_split_custom_set_from_vertices(N.tolist()); mi=n.get('material',0); me.materials.append(M[mi]); me.materials[0].use_backface_culling=True; o=bpy.data.objects.new(n['name'],me); sc.collection.objects.link(o)
os.makedirs(out,exist_ok=True)
cam=bpy.data.objects.new('c',bpy.data.cameras.new('c')); sc.collection.objects.link(cam); sc.camera=cam
for i,f in enumerate(files):
    for o in [o for o in sc.collection.objects if o.type=='MESH' and o.name!='Plane']: bpy.data.objects.remove(o)
    load(f,0); n=os.path.splitext(os.path.basename(f))[0]; L=7.4 if 'truck' in n else 4.1
    k=L/4.1
    for v in VIEWS:  # car faces -Y; its left is +X
        pos,tg,fl={'f':((3.1*k,-4.9*k,1.25),(0,-.1,.62*k),42),'s':((9.5*k,0,1.2),(0,0,.68*k),66),'r':((3.1*k,4.9*k,1.45),(0,.1,.65*k),42),'n':((0,-6.5*k,1.2),(0,0,.65*k),60),'t':((0,6.5*k,1.2),(0,0,.7*k),60),'u':((3*k,-5*k,4.5),(0,0,.5),42),'c':((1.9,-3.9,1.15),(.35,-1.4,.7),50),'d':((1.9,3.9,1.15),(.35,1.4,.8),50)}[v]
        cam.location=pos; cam.data.lens=fl; cam.rotation_euler=(Vector(tg)-Vector(pos)).to_track_quat('-Z','Y').to_euler(); sc.render.filepath=f'{out}/{n}_{v}{"" if not lev else lev}.png'; bpy.ops.render.render(write_still=True)
