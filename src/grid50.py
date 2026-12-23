# -*- coding: utf-8 -*-
"""50m 격자 정밀 분석 v2 — 수요밀도 + 건물단위 개방후보 + 도보권 매칭

격자 정렬: X≡33.99, Y≡29.15 (mod 50)  ← KT 50cell 실측 오프셋과 동일
야간: 22:00~08:00 / 수요계수 1.325(실측 승용차 캘리브레이션)
개방 대상: 서울시 부설주차장 개방 지원사업 기준(학교·기업체·종교시설 등, 5면 이상)

산출
  grid50_gap.csv          격자별 수요·공급·Gap
  candidate_buildings.csv 개방 후보 건물(좌표·제공면수·도보권 커버수요)
  grid50_summary.txt      요약
"""
import csv, math, os, collections

BASE = os.environ.get("PARKING_BASE", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(BASE, "data_clean", "buildings_xy.csv")
OUT_GRID = os.path.join(BASE, "output", "grid50_gap.csv")
OUT_CAND = os.path.join(BASE, "output", "candidate_buildings.csv")
OUT_TXT = os.path.join(BASE, "output", "grid50_summary.txt")

CELL = 50.0
OFF_X, OFF_Y = 33.99, 29.15
CARS_ACTUAL = 541561
TOTAL_HH_CITY = 408621
CAR_PER_HH = CARS_ACTUAL / TOTAL_HH_CITY      # 1.325
WALK = 300.0
MIN_OPEN = 5

import usecls                      # 46종 전수 화이트리스트 분류
RES = usecls.RESIDENTIAL


def cell_of(x, y):
    return (math.floor((x - OFF_X) / CELL + 0.5), math.floor((y - OFF_Y) / CELL + 0.5))


def center(gx, gy):
    return OFF_X + gx * CELL, OFF_Y + gy * CELL


def hh_est(r):
    v = max(r["hh"], r["fam"])
    if v == 0 and r["use"] == "단독주택":
        v = 1.0
    return v


rows = []
for r in csv.DictReader(open(SRC, encoding="utf-8-sig")):
    if not (r.get("x") or "").strip():
        continue
    for k in ("hh", "fam", "ho", "park", "area", "land", "x", "y", "lon", "lat"):
        r[k] = float(r.get(k) or 0)
    rows.append(r)

# 동일 대지·건물명·주차면수 반복 기재 제거(학교·주민센터 등 복수동 부지)
_before = len(rows)
rows = usecls.dedup_supply(rows)
print("중복 부설주차 기재 제거: %d건" % (_before - len(rows)))

# ── 격자 집계 ──
G = collections.defaultdict(lambda: dict(hh=0.0, rp=0.0, idle=0.0, nres=0, nopen=0))
cand_b = []
def eff_land(r):
    """유효 대지면적. 대장에 대지면적이 결측(0)인 대단지가 18% 있어 보완한다.
       · 연면적/2.0  (용적률 200% 가정)
       · 세대수x60m2 (계획도시 아파트 통상 대지원단위)
    """
    return max(r["land"], r["area"] / 2.0, max(r["hh"], r["fam"]) * 60.0)


def spread_cells(x, y, land):
    """단지형 건물은 지번 1점에 뭉치므로, 대지면적 상당의 원 안에 균등 분포시킨다.
    반지름 r = sqrt(대지면적/pi). 단일 격자보다 작으면 그대로 1칸."""
    if land <= CELL * CELL:
        return [cell_of(x, y)]
    r = math.sqrt(land / math.pi)
    n = int(r // CELL)
    out = []
    c0 = cell_of(x, y)
    for dx in range(-n, n + 1):
        for dy in range(-n, n + 1):
            if (dx * CELL) ** 2 + (dy * CELL) ** 2 <= r * r:
                out.append((c0[0] + dx, c0[1] + dy))
    return out or [c0]


for r in rows:
    res = usecls.is_residential(r["use"], r["hh"], r["fam"])
    h = hh_est(r)
    if res:
        # 대지면적만큼 펼쳐 실제 밀도를 반영 (아파트 단지 점집중 보정)
        tgt = spread_cells(r["x"], r["y"], eff_land(r))
        w = 1.0 / len(tgt)
        for k in tgt:
            g = G[k]
            g["hh"] += h * w
            g["rp"] += r["park"] * w
        G[tgt[0]]["nres"] += 1
        continue
    prov = usecls.openable_row(r)
    if prov <= 0:
        continue
    gx, gy = cell_of(r["x"], r["y"])    # 공급은 실제 건물 위치에 유지
    g = G[(gx, gy)]
    g["idle"] += prov
    g["nopen"] += 1
    cand_b.append(dict(bname=(r.get("bname") or "").strip(), use=r["use"],
                       addr=r["addr"], road=r.get("road", ""),
                       park=int(r["park"]), 제공가능=round(prov),
                       lon=r["lon"], lat=r["lat"], x=r["x"], y=r["y"],
                       gx=gx, gy=gy))

cells = {}
for (gx, gy), g in G.items():
    cx, cy = center(gx, gy)
    dem = g["hh"] * CAR_PER_HH
    dfc = max(0.0, dem - g["rp"])
    cells[(gx, gy)] = dict(gx=gx, gy=gy, X=round(cx, 2), Y=round(cy, 2),
                           가구수=round(g["hh"], 1), 야간수요=round(dem, 1),
                           주거부설=round(g["rp"]), 부족=round(dfc, 1),
                           개방가능면수=round(g["idle"], 1), 개방건물수=g["nopen"],
                           건물수=g["nres"] + g["nopen"])

# ── 도보 300m 이웃 합산 ──
R = int(WALK // CELL)
offs = [(dx, dy) for dx in range(-R, R + 1) for dy in range(-R, R + 1)
        if (dx * CELL) ** 2 + (dy * CELL) ** 2 <= WALK ** 2]
for k, c in cells.items():
    d = s = 0.0
    for dx, dy in offs:
        n = cells.get((c["gx"] + dx, c["gy"] + dy))
        if n:
            d += n["부족"]; s += n["개방가능면수"]
    c["도보권부족"] = round(d, 1)
    c["도보권공급"] = round(s, 1)
    c["도보권Gap"] = round(d - s, 1)
    c["충족률"] = round(s / d * 100, 1) if d > 0 else None

with open(OUT_GRID, "w", encoding="utf-8-sig", newline="") as f:
    vals = sorted(cells.values(), key=lambda c: -c["도보권Gap"])
    w = csv.DictWriter(f, fieldnames=list(vals[0].keys()))
    w.writeheader(); w.writerows(vals)

# ── 후보 건물별 도보권 커버 수요 ──
for b in cand_b:
    d = 0.0
    for dx, dy in offs:
        n = cells.get((b["gx"] + dx, b["gy"] + dy))
        if n:
            d += n["부족"]
    b["도보권부족"] = round(d, 1)
    b["기여율"] = round(min(b["제공가능"], d) / d * 100, 1) if d > 0 else 0.0
    b["우선순위점수"] = round(min(b["제공가능"], d), 1)
cand_b.sort(key=lambda b: -b["우선순위점수"])

with open(OUT_CAND, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(cand_b[0].keys()))
    w.writeheader(); w.writerows(cand_b)

# ── 요약 ──
L = []
vals = list(cells.values())
L.append("50m 격자 정밀 분석 (야간 22:00~08:00)")
L.append("격자정렬 X≡%.2f Y≡%.2f (mod 50) — KT 50cell 동일체계" % (OFF_X, OFF_Y))
L.append("=" * 78)
L.append("건물 %d동 → 격자 %d개 / 개방후보 건물 %d동" % (len(rows), len(vals), len(cand_b)))
L.append("총 가구 %d / 야간수요 %d대 / 주거부설 %d면"
         % (sum(c["가구수"] for c in vals), sum(c["야간수요"] for c in vals),
            sum(c["주거부설"] for c in vals)))
L.append("주차부족 %d대 / 개방가능 %d면 → 흡수율 %.0f%%"
         % (sum(c["부족"] for c in vals), sum(c["개방가능면수"] for c in vals),
            sum(c["개방가능면수"] for c in vals) / max(1, sum(c["부족"] for c in vals)) * 100))
pos = [c for c in vals if c["도보권Gap"] > 0]
L.append("도보권 Gap>0 격자 %d개 (%.1f%%)" % (len(pos), len(pos) / len(vals) * 100))

L.append("\n[A] 수요 집중 격자 TOP 15 (도보권 부족 기준)")
L.append("%-9s %-9s %7s %9s %9s %8s" % ("X", "Y", "가구", "도보권부족", "도보권공급", "충족%"))
for c in sorted(vals, key=lambda c: -c["도보권부족"])[:15]:
    L.append("%-9.0f %-9.0f %7.0f %9.0f %9.0f %8s"
             % (c["X"], c["Y"], c["가구수"], c["도보권부족"], c["도보권공급"], c["충족률"]))

L.append("\n[B] 개방 우선순위 건물 TOP 20")
L.append("%-20s %-14s %6s %6s %8s %6s" % ("건물명", "용도", "총면수", "제공", "도보권부족", "기여%"))
for b in cand_b[:20]:
    nm = b["bname"] or " ".join(b["addr"].split()[2:])   # 건물명 없으면 '구 동 번지'
    L.append("%-20s %-14s %6d %6d %8.0f %6.1f"
             % (nm[:20], b["use"][:14],
                b["park"], b["제공가능"], b["도보권부족"], b["기여율"]))

open(OUT_TXT, "w", encoding="utf-8").write("\n".join(L))
print("ok cells=%d cand=%d" % (len(vals), len(cand_b)))
