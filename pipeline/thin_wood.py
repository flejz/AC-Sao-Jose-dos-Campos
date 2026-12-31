"""Reduce the wood of a scanned tree with Blender, keeping its texture coordinates.

Usage: blender -b --factory-startup -P pipeline/thin_wood.py -- IN.npz OUT.npz TRIANGLES [TRIANGLES ...]
IN holds pos, uv and tri. OUT holds pos_K, nrm_K and uv_K for each count, three rows per triangle.
"""
import sys
import bpy
import numpy as np

src, out, *counts = sys.argv[sys.argv.index("--") + 1:]
d = np.load(src); result = {}
me = bpy.data.meshes.new("wood"); me.vertices.add(len(d["pos"])); me.vertices.foreach_set("co", d["pos"].ravel()); n = len(d["tri"])
me.loops.add(3 * n); me.loops.foreach_set("vertex_index", d["tri"].ravel()); me.polygons.add(n); me.polygons.foreach_set("loop_start", np.arange(0, 3 * n, 3)); me.update(calc_edges=True)
me.uv_layers.new().data.foreach_set("uv", d["uv"][d["tri"].ravel()].ravel())
ob = bpy.data.objects.new("wood", me); bpy.context.collection.objects.link(ob); bpy.context.view_layer.objects.active = ob; ob.select_set(True)
mod = None


def weld(gap):
    global mod
    if mod: ob.modifiers.remove(mod)
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.mesh.remove_doubles(threshold=gap); bpy.ops.object.mode_set(mode="OBJECT"); mod = ob.modifiers.new("d", "DECIMATE")


gap = 3e-3; weld(gap)
for k, c in enumerate(counts):
    while True:  # scans made of many loose pieces cannot be collapsed far; joining points that lie closer than a growing gap helps
        mod.ratio = min(1, int(c) / len(ob.data.polygons)); e = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()); m = e.to_mesh(); m.calc_loop_triangles(); t = len(m.loop_triangles)
        if t < 1.5 * int(c) or gap > .15: break
        e.to_mesh_clear(); gap *= 1.6; weld(gap)
    v, l = np.empty(3 * t, int), np.empty(3 * t, int); m.loop_triangles.foreach_get("vertices", v); m.loop_triangles.foreach_get("loops", l)
    P, N, U = np.empty(3 * len(m.vertices), "f4"), np.empty(3 * len(m.vertices), "f4"), np.empty(2 * len(m.loops), "f4"); m.vertices.foreach_get("co", P); m.vertices.foreach_get("normal", N); m.uv_layers.active.data.foreach_get("uv", U)
    result |= {f"pos_{k}": P.reshape(-1, 3)[v], f"nrm_{k}": N.reshape(-1, 3)[v], f"uv_{k}": U.reshape(-1, 2)[l]}; print("wood", c, "->", t); e.to_mesh_clear()
np.savez(out, **result)
