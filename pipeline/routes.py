"""Check that the roads the map is about can be driven end to end, following real directions.

Usage: python pipeline/routes.py BUILD_DIR
"""
import heapq, pickle, sys
import numpy as np
from lanes import length

L = pickle.load(open(f"{sys.argv[1]}/lanes.pkl", "rb"))["lanes"]
cost = [length(l["p"])[-1] for l in L]
real = [i for i, l in enumerate(L) if not l["connector"]]


def named(name):
    return [i for i in real if name in L[i]["road"]["name"]]


def extreme(name, axis, sign):  # lanes within 400 m of one end of a road
    ids = named(name); v = np.array([sign * L[i]["p"][:, axis].max() if sign > 0 else -L[i]["p"][:, axis].min() for i in ids])
    return [i for i, q in zip(ids, v) if q > v.max() - 400]


def drive(starts, goals):
    goals, best, heap = set(goals), {}, [(0.0, i) for i in starts]
    while heap:
        d, i = heapq.heappop(heap)
        if i in best: continue
        best[i] = d
        if i in goals: return d
        for k in L[i]["next"]: heapq.heappush(heap, (d + cost[i], k))
        for k in (L[i]["left"], L[i]["right"]):
            if k is not None: heapq.heappush(heap, (d + 50, k))
    return None


W, E, N, S = (0, -1), (0, 1), (1, -1), (1, 1)
ends = {"Dutra west": extreme("Presidente Dutra", *W), "Dutra east": extreme("Presidente Dutra", *E), "Tamoios south": extreme("Tamoios", *S), "Carvalho Pinto west": extreme("Carvalho Pinto", *W), "Carvalho Pinto east": extreme("Carvalho Pinto", *E),
        "Estrada Velha south": extreme("João Batista de Souza Soares", *S), "Estrada Velha west": extreme("Geraldo Scavone", *W), "station": named("Sebastião Gualberto"), "JK": named("Juscelino Kubitschek"), "General Motors": named("General Motors"), "Estrada Velha east": extreme("Edmir Vianna", *E),
        "Jorge Zarur": named("Jorge Zarur"), "São João": named("Avenida São João"), "Arco": named("Arco da Inovação"), "Urbanova": extreme("Shishima Hifumi", *W)}
trips = [("Dutra west", "Dutra east"), ("Carvalho Pinto west", "Carvalho Pinto east"), ("Dutra west", "Tamoios south"), ("Tamoios south", "Carvalho Pinto east"), ("Estrada Velha west", "Estrada Velha south"), ("Estrada Velha west", "Estrada Velha east"), ("Estrada Velha south", "station"), ("station", "JK"), ("JK", "General Motors"), ("General Motors", "Estrada Velha east"), ("Estrada Velha south", "Estrada Velha east"), ("Dutra west", "Jorge Zarur"), ("Jorge Zarur", "Urbanova"), ("São João", "Arco"), ("Arco", "Jorge Zarur")]
bad = 0
for a, b in trips:
    for s, t in ((a, b), (b, a)):
        d = drive(ends[s], ends[t]); bad += d is None
        print(f"{s} -> {t}: " + (f"{d / 1000:.1f} km" if d is not None else "NO WAY THROUGH" + ("" if ends[s] and ends[t] else " (road not in the map)")))
sys.exit(bool(bad))
