# -*- coding: utf-8 -*-
"""건축물대장 주소 → 좌표 지오코딩 (Kakao Local API)

사용법:
    set KAKAO_KEY=<REST API 키>
    py geocode_kakao.py [대상법정동...]

  · 도로명주소 우선, 실패 시 지번주소로 재시도
  · 결과를 캐시(json)에 저장하여 중단/재실행 시 이어서 진행
  · WGS84(lon/lat) + UTM-K(EPSG:5179) 동시 저장 → 50m 격자용
"""
import csv, json, os, sys, time, urllib.parse, urllib.request, collections

BASE = os.environ.get("PARKING_BASE", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MASTER = os.path.join(BASE, "data_clean", "master_building.csv")
GAPV2 = os.path.join(BASE, "output", "gap_by_dong_v2.csv")
CACHE = os.path.join(BASE, "data_clean", "geocode_cache.json")
OUT = os.path.join(BASE, "data_clean", "buildings_xy.csv")

KEY = os.environ.get("KAKAO_KEY", "").strip()
if not KEY:
    sys.exit("환경변수 KAKAO_KEY 가 필요합니다.")

TOP_N_DONG = 8          # Gap 상위 몇 개 법정동을 대상으로 할지
MIN_PARK_NONRES = 5     # 비주거는 주차면 이 값 이상만 (공급 후보)


# ── UTM-K(EPSG:5179) 변환: 순수 파이썬 구현 (pyproj 불필요) ──
import math

def wgs84_to_utmk(lon, lat):
    """EPSG:4326 -> EPSG:5179 (Korea 2000 / Unified CS, GRS80, TM)"""
    a = 6378137.0
    f = 1 / 298.257222101
    e2 = f * (2 - f)
    k0 = 0.9996
    lon0 = math.radians(127.5)
    lat0 = math.radians(38.0)
    FE, FN = 1000000.0, 2000000.0

    lat = math.radians(lat); lon = math.radians(lon)
    ep2 = e2 / (1 - e2)
    N = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
    T = math.tan(lat) ** 2
    C = ep2 * math.cos(lat) ** 2
    A = (lon - lon0) * math.cos(lat)

    def M(phi):
        return a * ((1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256) * phi
                    - (3 * e2 / 8 + 3 * e2**2 / 32 + 45 * e2**3 / 1024) * math.sin(2 * phi)
                    + (15 * e2**2 / 256 + 45 * e2**3 / 1024) * math.sin(4 * phi)
                    - (35 * e2**3 / 3072) * math.sin(6 * phi))

    x = FE + k0 * N * (A + (1 - T + C) * A**3 / 6
                       + (5 - 18 * T + T**2 + 72 * C - 58 * ep2) * A**5 / 120)
    y = FN + k0 * (M(lat) - M(lat0) + N * math.tan(lat) *
                   (A**2 / 2 + (5 - T + 9 * C + 4 * C**2) * A**4 / 24
                    + (61 - 58 * T + T**2 + 600 * C - 330 * ep2) * A**6 / 720))
    return x, y


def kakao(url, params):
    q = urllib.parse.urlencode(params)
    req = urllib.request.Request(url + "?" + q,
                                 headers={"Authorization": "KakaoAK " + KEY})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def geocode(addr):
    try:
        j = kakao("https://dapi.kakao.com/v2/local/search/address.json",
                  {"query": addr, "size": 1})
        docs = j.get("documents") or []
        if docs:
            d = docs[0]
            return float(d["x"]), float(d["y"])
    except Exception:
        pass
    return None


def main():
    cache = {}
    if os.path.exists(CACHE):
        cache = json.load(open(CACHE, encoding="utf-8"))

    tfile = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "target_dongs.txt")
    if len(sys.argv) > 1:
        targets = sys.argv[1:]
    elif os.path.exists(tfile):
        targets = [x.strip() for x in open(tfile, encoding="utf-8") if x.strip()]
    else:
        gap = list(csv.DictReader(open(GAPV2, encoding="utf-8-sig")))
        for g in gap:
            g["Gap"] = float(g["Gap"] or 0)
        gap.sort(key=lambda g: g["Gap"], reverse=True)
        targets = [g["법정동"] for g in gap[:TOP_N_DONG]]
    tset = set(targets)
    print("대상 법정동:", ", ".join(targets))

    rows = list(csv.DictReader(open(MASTER, encoding="utf-8-sig")))
    RES = {"공동주택", "단독주택"}
    sel = []
    for r in rows:
        p = r["addr"].split()
        if len(p) < 4 or p[1] != "창원시" or p[3] not in tset:
            continue
        r["park"] = float(r["park"] or 0)
        r["hh"] = float(r["hh"] or 0); r["fam"] = float(r["fam"] or 0)
        if r["use"] in RES or r["hh"] > 0 or r["fam"] > 0:
            sel.append(r)
        elif r["park"] >= MIN_PARK_NONRES:
            sel.append(r)
    print("지오코딩 대상 건물: %d건" % len(sel))

    ok = fail = hit = 0
    t0 = time.time()
    for i, r in enumerate(sel, 1):
        addr = (r["road"] or "").strip() or r["addr"]
        key = addr
        if key in cache:
            hit += 1
        else:
            xy = geocode(addr)
            if xy is None and r["addr"] != addr:
                xy = geocode(r["addr"])
            cache[key] = xy
            time.sleep(0.035)          # 초당 ~28건
            if i % 300 == 0:
                json.dump(cache, open(CACHE, "w", encoding="utf-8"))
                el = time.time() - t0
                print("  %d/%d  성공%d 실패%d  %.0f건/초  경과%.0f초"
                      % (i, len(sel), ok, fail, i / max(el, 1), el))
        v = cache.get(key)
        if v:
            r["lon"], r["lat"] = v
            r["x"], r["y"] = wgs84_to_utmk(v[0], v[1])
            ok += 1
        else:
            r["lon"] = r["lat"] = r["x"] = r["y"] = ""
            fail += 1

    json.dump(cache, open(CACHE, "w", encoding="utf-8"))
    cols = ["src", "sgg", "bjd", "addr", "road", "bname", "use", "area",
            "hh", "fam", "ho", "park", "apv", "lon", "lat", "x", "y"]
    with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader(); w.writerows(sel)
    print("완료: 성공 %d / 실패 %d (캐시적중 %d) -> %s" % (ok, fail, hit, OUT))


if __name__ == "__main__":
    main()
