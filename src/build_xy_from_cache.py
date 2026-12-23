# -*- coding: utf-8 -*-
"""현재 지오코딩 캐시로 buildings_xy.csv 생성 (중간 검증 / 최종 산출 공용)"""
import csv, json, math, os, sys

BASE = os.environ.get("PARKING_BASE", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MASTER = os.path.join(BASE, "data_clean", "master_building.csv")
CACHE = os.path.join(BASE, "data_clean", "geocode_cache.json")
TARGETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "target_dongs.txt")
OUT = os.path.join(BASE, "data_clean", "buildings_xy.csv")

MIN_PARK_NONRES = 5
RES = {"공동주택", "단독주택"}


def wgs84_to_utmk(lon, lat):
    a = 6378137.0; f = 1 / 298.257222101
    e2 = f * (2 - f); k0 = 0.9996
    lon0 = math.radians(127.5); lat0 = math.radians(38.0)
    FE, FN = 1000000.0, 2000000.0
    lat = math.radians(lat); lon = math.radians(lon)
    ep2 = e2 / (1 - e2)
    N = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
    T = math.tan(lat) ** 2; C = ep2 * math.cos(lat) ** 2
    A = (lon - lon0) * math.cos(lat)

    def M(p):
        return a * ((1 - e2/4 - 3*e2**2/64 - 5*e2**3/256) * p
                    - (3*e2/8 + 3*e2**2/32 + 45*e2**3/1024) * math.sin(2*p)
                    + (15*e2**2/256 + 45*e2**3/1024) * math.sin(4*p)
                    - (35*e2**3/3072) * math.sin(6*p))
    x = FE + k0 * N * (A + (1 - T + C) * A**3/6
                       + (5 - 18*T + T**2 + 72*C - 58*ep2) * A**5/120)
    y = FN + k0 * (M(lat) - M(lat0) + N * math.tan(lat) *
                   (A**2/2 + (5 - T + 9*C + 4*C**2) * A**4/24
                    + (61 - 58*T + T**2 + 600*C - 330*ep2) * A**6/720))
    return x, y


cache = json.load(open(CACHE, encoding="utf-8"))
tset = {x.strip() for x in open(TARGETS, encoding="utf-8") if x.strip()}
rows = list(csv.DictReader(open(MASTER, encoding="utf-8-sig")))

sel, hit, miss = [], 0, 0
for r in rows:
    p = r["addr"].split()
    if len(p) < 4 or p[1] != "창원시" or p[3] not in tset:
        continue
    park = float(r["park"] or 0); hh = float(r["hh"] or 0); fam = float(r["fam"] or 0)
    if not (r["use"] in RES or hh > 0 or fam > 0 or park >= MIN_PARK_NONRES):
        continue
    key = (r["road"] or "").strip() or r["addr"]
    v = cache.get(key)
    if not v:
        miss += 1
        continue
    hit += 1
    r["lon"], r["lat"] = v
    r["x"], r["y"] = wgs84_to_utmk(v[0], v[1])
    sel.append(r)

cols = ["src", "sgg", "bjd", "addr", "road", "bname", "use", "use_etc", "area", "land",
        "hh", "fam", "ho", "park", "apv", "lon", "lat", "x", "y"]
with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
    w.writeheader(); w.writerows(sel)
print("좌표확보 %d건 / 미확보 %d건 -> %s" % (hit, miss, OUT))
