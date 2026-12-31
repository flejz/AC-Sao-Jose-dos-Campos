"""Render the exported KN5 files in Blender to check them without starting the game.

Usage: blender -b --factory-startup -P pipeline/render.py -- MODELS_DIR OUT_PREFIX "x,y,z,dx,dz[,pitch[,vertical fov]]" ...
"""
import math, sys, tempfile
from pathlib import Path
import bpy, mathutils
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
import kn5
src, prefix, *cams = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
shown = []; views = [list(map(float, c.split(","))) for c in cams]
tmp = Path(tempfile.mkdtemp())
for f in Path(src).glob("*.kn5"):
    m = kn5.loads(f.read_bytes()); mats = []
    for _, n, d in m["textures"]: (tmp / n).write_bytes(d)
    for a in m["materials"]:
        b = bpy.data.materials.new(a["name"]); b.use_nodes = True; b.use_backface_culling = True; t = b.node_tree; p = t.nodes["Principled BSDF"]; p.inputs["Roughness"].default_value = .9
        S = {k: f for k, _, f in a["samples"]}; V = {k: v[0] for k, v in a["props"]}

        def picture(name, where=None):
            q = t.nodes.new("ShaderNodeTexImage"); q.image = bpy.data.images.load(str(tmp / S[name]), check_existing=True)
            if name in ("txNormal", "txMask", "txMaps"): q.image.colorspace_settings.name = "Non-Color"
            if where: t.links.new(where, q.inputs["Vector"])
            return q

        def mix(kind, fac, x, y):
            q = t.nodes.new("ShaderNodeMixRGB"); q.blend_type = kind; q.inputs[0].default_value = 1
            if not isinstance(fac, (int, float)): t.links.new(fac, q.inputs[0])
            for k, v in ((1, x), (2, y)):
                if isinstance(v, tuple): q.inputs[k].default_value = v
                else: t.links.new(v, q.inputs[k])
            return q.outputs[0]

        i = picture("txDiffuse"); colour = i.outputs["Color"]
        if "txMask" in S:  # the game's ground: stain map times four photo materials laid out in metres
            pos = t.nodes.new("ShaderNodeNewGeometry").outputs["Position"]; part = t.nodes.new("ShaderNodeSeparateColor"); t.links.new(picture("txMask").outputs["Color"], part.inputs[0]); four = None
            for k, (n, c) in enumerate(zip("RGB", ("Red", "Green", "Blue"))):
                s_ = t.nodes.new("ShaderNodeVectorMath"); s_.operation = "SCALE"; s_.inputs["Scale"].default_value = V["mult" + n]; t.links.new(pos, s_.inputs[0]); q = picture("txDetail" + n, s_.outputs[0]).outputs["Color"]
                four = q if four is None else mix("MIX", part.outputs[c], four, q)
            colour = mix("MULTIPLY", 1, mix("MULTIPLY", 1, colour, four), (V["magicMult"],) * 3 + (1,))
        tone = 2 * (V["ksAmbient"] + V["ksDiffuse"]); t.links.new(mix("MULTIPLY", 1, colour, (tone, tone, tone, 1)), p.inputs["Base Color"])
        if "txNormal" in S:
            q = t.nodes.new("ShaderNodeNormalMap"); q.convention = "DIRECTX"; t.links.new(picture("txNormal").outputs["Color"], q.inputs["Color"]); t.links.new(q.outputs[0], p.inputs["Normal"])
        if "txMaps" in S:
            q = t.nodes.new("ShaderNodeSeparateColor"); t.links.new(picture("txMaps").outputs["Color"], q.inputs[0]); r_ = t.nodes.new("ShaderNodeMapRange"); r_.inputs["To Min"].default_value, r_.inputs["To Max"].default_value = .9, .12; t.links.new(q.outputs["Green"], r_.inputs[0]); t.links.new(r_.outputs[0], p.inputs["Roughness"])
        if a["alpha_test"] or a["blend"]: t.links.new(i.outputs["Alpha"], p.inputs["Alpha"])
        mats.append(b)
    for n in m["root"]["children"]:
        if n["type"] != 2 or not n["renderable"]: continue
        d = [math.hypot(n["sphere"][0] - v[0], n["sphere"][2] - v[2]) for v in views]; seen = {i for i, r in enumerate(d) if r >= n["lod_in"] and (not n["lod_out"] or r <= n["lod_out"]) and r <= 900 + n["sphere"][3]}  # like the game, by the distance to the middle of the piece
        if not seen: continue
        v = np.frombuffer(n["vertices"], "<f4").reshape(-1, 11); t = np.frombuffer(n["indices"], "<u2").reshape(-1, 3).astype(int)
        me = bpy.data.meshes.new(n["name"]); me.from_pydata(np.c_[v[:, 0], -v[:, 2], v[:, 1]].tolist(), [], t.tolist())
        uv = me.uv_layers.new(); q = v[t.ravel(), 6:8].copy(); q[:, 1] = 1 - q[:, 1]; uv.data.foreach_set("uv", q.ravel()); me.materials.append(mats[n["material"]])
        o = bpy.data.objects.new(n["name"], me); bpy.context.collection.objects.link(o); shown.append((o, seen))
s = bpy.context.scene; s.world = bpy.data.worlds.new("w"); s.world.use_nodes = True; s.world.node_tree.nodes["Background"].inputs[0].default_value = (.5, .68, .95, 1); s.world.node_tree.nodes["Background"].inputs[1].default_value = .7
sun = bpy.data.objects.new("s", bpy.data.lights.new("s", "SUN")); sun.data.energy = 3.2; sun.rotation_euler = (.75, .2, .6); bpy.context.collection.objects.link(sun)
cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); cam.data.lens = 24; cam.data.clip_end = 6000; bpy.context.collection.objects.link(cam); s.camera = cam
s.render.resolution_x, s.render.resolution_y = 1100, 620; s.view_settings.view_transform = "Standard"
s.render.engine = next(e.identifier for e in s.render.bl_rna.properties["engine"].enum_items if "EEVEE" in e.identifier)
for i, (x, y, z, dx, dz, *pitch) in enumerate(views):
    for o, seen in shown: o.hide_render = i not in seen
    if len(pitch) > 1: cam.data.sensor_fit = "VERTICAL"; cam.data.angle_y = math.radians(pitch[1])
    cam.location = (x, -z, y); cam.rotation_euler = mathutils.Vector((dx, -dz, math.hypot(dx, dz) * math.tan(math.radians(pitch[0] if pitch else -2)))).to_track_quat("-Z", "Y").to_euler()
    s.render.filepath = f"{prefix}{i}.png"; bpy.ops.render.render(write_still=True)
