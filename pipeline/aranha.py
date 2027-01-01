"""Parque Vicentina Aranha: the pavilions and the chapel of the old sanatorium (1924), from photos on Wikimedia Commons (categories Parque Vicentina Aranha and Sanatório Vicentina Aranha)."""
import numpy as np
import shapely

from buildings import hip_roof
from grounds import bandstand


def pavilion(name, floors, body, foot, trim="white", tall=4.0, every=3.1, porch=None):
    """A wing with tall windows in rows, a coloured foot, a moulding between the storeys and a clay roof with wide eaves. porch: which sides, as a direction (x, z), get a veranda with a clay roof."""
    def build(k, P):
        P = P.simplify(.2); y0, y = k.base(P); c, e, o, w = max(k.fronts(P, 6), key=lambda f: f[3]); line = lambda g=0.0: k.outline(P, c, e, o, g); top = floors * tall + .6; cut, glass, edge = [], [], []
        for box_, arch, l, spot in k.walls(P, c, e, o, 2.2):
            n = max(1, int((l - .8) // every)); st = (l - .6) / n
            for i in range(n):
                u = (i + .5 - n / 2) * st
                for f in range(floors):
                    h = min(tall - 1.7, 2.3 if f < floors - 1 or floors == 1 else 1.8); mid = .6 + f * tall + 1.1 + h / 2; cut.append(box_(1.15, .7, h, u, 0, mid)); glass.append(box_(1.25, .05, h + .1, u, .2, mid)); edge += [box_(1.5, .22, .14, u, 0, mid - h / 2 - .07), box_(.05, .08, h, u, .17, mid), box_(1.15, .08, .05, u, .17, mid + h * .2)]
        belts = "\n".join(f'belt{f} = extrude2d({line(.16)}, {.6 + f * tall - .12:.2f}, {.6 + f * tall + .12:.2f}) | mat("{trim}")' for f in range(1, floors))
        many = "\n".join(f'edge{i} = union([{",".join(edge[i:i + 400])}]) | mat("{trim}")' for i in range(0, len(edge), 400))  # Sculta joins at most 512 parts
        k.place(f"""
body = extrude2d({line()}, {y0 - y - .6:.2f}, {top:.2f}) | cut([{",".join(cut)}]) | mat("{body}")
foot = extrude2d({line(.1)}, {y0 - y - .6:.2f}, .75) | mat("{foot}")
glass = union([{",".join(glass)}]) | mat("slate")
{many}
{belts}
""", c, e, o, y)
        if hip_roof(k.m, P, y + top, .44, .8) is None: k.plain(P.buffer(.5), y + top, y + top + .25, "clay", "clay")
        if porch:
            A, D, L, d, n = k.ring(P)
            for a, b, l, t, q in zip(A, D, L, d, n[:, [0, 2]]):
                if l < 7 or q @ np.array(porch) < .8: continue
                deep = 2.8; p = lambda s, v, h: np.array([[*(a + t * s + q * v)[:1], y + h, (a + t * s + q * v)[1]]]); g = np.array([[q[0] * .28, .96, q[1] * .28]]); k.B.add(("clay", "VIS", 1, 0), p(l, deep + .3, 2.9), p(0, deep + .3, 2.9), p(0, .05, 3.8), p(l, .05, 3.8), [np.array([v]) for v in ((0, .8), (l / 4, .8), (l / 4, 0), (0, 0))], g); k.B.add(("slab", "VIS", 1, 200), p(0, deep + .3, 2.86), p(l, deep + .3, 2.86), p(l, .05, 3.76), p(0, .05, 3.76), [np.array([v]) for v in ((0, .8), (l / 4, .8), (l / 4, 0), (0, 0))], -g)
                m = (a + b) / 2 + q * deep / 2; k.bar(m, t, l / 2, deep / 2, y0 - y + y - .3, y + .5, "brick"); k.bar((a + b) / 2 + q * deep, t, l / 2, .06, y + 2.72, y + 2.9, trim)
                for s in np.linspace(.1, l - .1, max(2, int(l / 2.6) + 1)): k.bar(a + t * s + q * deep, t, .07, .07, y + .5, y + 2.75, trim)
                k.bar((a + b) / 2 + q * deep, t, l / 2, .03, y + 1.3, y + 1.38, trim); k.bar((a + b) / 2 + q * deep, t, l / 2, .03, y + .65, y + .71, trim)
                for s in np.arange(.25, l, .25): k.bar(a + t * s + q * deep, t, .018, .018, y + .7, y + 1.3, trim)
    build.__name__ = name; return build


def chapel(k, P):
    """Capela do Sagrado Coração de Jesus: cream, with a square tower over a round-arched door, a grey-green spire, stepped gable shoulders, arched side windows and a clay roof; the rounded end lies to the south."""
    y0, y = k.base(P); c, e, o, w = max(k.fronts(P, 8), key=lambda f: f[2] @ (.33, -.94)); line = lambda g=0.0: k.outline(P, c, e, o, g); cut, glass, trim = [], [], []
    for box_, arch, l, spot in k.walls(P, c, e, o, 12):
        if abs(spot(0, 0)[1]) < 1: continue  # the front
        for i in range(5): u = (i - 2) * l / 5.4; cut.append(arch(.8, .8, 1.7, u, 0, 2.2)); glass.append(box_(.9, .05, 2.2, u, .24, 3.3)); trim.append(box_(.4, .4, 5.4, u + l / 10.8, -.05, 2.7))
    k.place(f"""
body = extrude2d({line()}, {y0 - y - .6:.2f}, 6.0) | cut([{",".join(cut)}]) | mat("cream")
foot = extrude2d({line(.1)}, {y0 - y - .6:.2f}, .7) | mat("stone")
glass = union([{",".join(glass)}]) | mat("slate")
trim = union([{",".join(trim)}]) | mat("ivory")
eaves = extrude2d({line(.35)}, 5.85, 6.05) | mat("ivory")
gable = extrude2d([(-{w / 2:.2f}, 0), ({w / 2:.2f}, 0), ({w / 2:.2f}, 1.2), (1.9, 4.6), (-1.9, 4.6), (-{w / 2:.2f}, 1.2)], -.25, .25) | rot(90, 0, 0) | move(0, .2, 5.6) | mat("cream")
coping = [box({w / 2 - 1.4:.2f}, .7, .2, at=(s * {w / 4 + .8:.2f}, .2, 8.65), rot=(0, s * {np.degrees(np.arctan2(3.4, w / 2 - 1.9)):.1f}, 0)) for s in [-1, 1]] | mat("ivory")
sides = [box(1.5, .1, .2, at=(s * {w / 3:.2f}, -.05, 1.9)) for s in [-1, 1]] | mat("ivory")
panes = [cyl(.5, .06, segs=16, axis="y") | move(s * {w / 3:.2f}, -.03, 3.4) for s in [-1, 1]] | add([box(1.0, .06, 1.4, at=(s * {w / 3:.2f}, -.03, 2.7)) for s in [-1, 1]]) | mat("slate")
tower = box(3.8, 3.8, 16.2, at=(0, 1.0, 7.5)) | cut(box(2.2, 5, 2.4, at=(0, 1, 13.6))) | cut(box(5, 2.2, 2.4, at=(0, 1, 13.6))) | bevel(vertical, .15) | mat("cream")
slats = [box(.5, 3.4, 2.4, at=(x, 1, 13.6)) for x in [-.62, 0, .62]] | add([box(3.4, .5, 2.4, at=(0, 1 + x, 13.6)) for x in [-.62, 0, .62]]) | mat("dark")
portal = box(3.0, .8, 4.3, at=(0, -1.1, 2.1)) | cut(box(1.7, 1.2, 2.9, at=(0, -1.3, 1.4))) | cut(cyl(.85, 1.2, segs=20, axis="y"), at=(0, -1.3, 2.85)) | add(extrude2d([(-1.75, 0), (1.75, 0), (0, 1.3)], -.45, .45) | rot(90, 0, 0) | move(0, -1.1, 4.2)) | mat("ivory")
door = box(1.7, .1, 3.6, at=(0, -.96, 1.8)) | mat("timber")
slit = box(.8, .1, 1.5, at=(0, -.93, 9.6)) | mat("slate")
rings = box(4.2, 4.2, .3, at=(0, 1, 11.6)) | add(box(4.5, 4.5, .35, at=(0, 1, 15.5))) | add(box(4.1, 4.1, .2, at=(0, 1, 8.4))) | mat("ivory")
spire = loft([(15.6, [(-2.15, -1.15), (2.15, -1.15), (2.15, 3.15), (-2.15, 3.15)]), (17.0, [(-1.35, -.35), (1.35, -.35), (1.35, 2.35), (-1.35, 2.35)]), (23.6, [(-.05, .95), (.05, .95), (.05, 1.05), (-.05, 1.05)])]) | mat("moss")
cross = box(.08, .08, 1.3, at=(0, 1, 24.1)) | add(box(.6, .08, .08, at=(0, 1, 24.3))) | mat("dark")
steps = [box(4.2 - .5 * i, 1.6 - .4 * i, .16, at=(0, -1.7 + .1 * i, .08 + .16 * i)) for i in range(3)] | mat("stone")
""", c, e, o, y); hip_roof(k.m, P, y + 6.05, .62, .4)


WHAT = {217480652: pavilion("pavilhao_central", 3, "ivory", "stone", tall=4.1, porch=(.35, -.94)), 255240978: pavilion("cia_paulista", 1, "cream", "ochre", tall=4.6, porch=(0, 1)), 324981171: pavilion("refeitorio", 1, "cream", "ochre", tall=4.8), 324981172: chapel,
        324981173: pavilion("sao_jose", 1, "cream", "ochre", tall=5.0, porch=(.3, -.95)), 370811328: pavilion("marina_crespi", 1, "cream", "ochre", tall=4.6), 370811329: pavilion("sao_joao", 1, "cream", "ochre", tall=5.0, porch=(-.3, .95)), 370811330: pavilion("alfredo_galvao", 1, "cream", "ochre", tall=4.4),
        370811331: pavilion("portaria", 1, "ivory", "stone", tall=3.0, every=5), 370811363: pavilion("necroterio", 1, "stone", "grey", tall=4.2, every=5), 370811364: pavilion("caldeira", 1, "ivory", "stone", tall=4.0), 370811365: pavilion("lavanderia", 1, "ivory", "stone", tall=4.4), 370811366: pavilion("laboratorio", 1, "ivory", "stone", tall=3.8), 541801801: bandstand, 892697835: bandstand}
