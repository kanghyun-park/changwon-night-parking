# -*- coding: utf-8 -*-
"""모델 적중률 재계산 — 최종 부족 계산 결과로 창원시 공유주차장 172개소 대비 검증"""
import csv, io, os, json, statistics, collections

BASE = os.environ.get("PARKING_BASE", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GAP = os.path.join(BASE, "output", "gap_realistic.csv")
SH = os.path.join(BASE, "data_raw", "창원시_공유주차장_20250418.csv")


def rd(p):
    raw = open(p, "rb").read()
    for e in ("utf-8-sig", "cp949", "utf-8"):
        try:
            return raw.decode(e)
        except UnicodeDecodeError:
            pass
    return raw.decode("utf-8", "replace")


gap = list(csv.DictReader(io.StringIO(rd(GAP))))
ranked = sorted(gap, key=lambda r: -float(r["Gap"] or 0))
N = len(ranked)
rank = {(r["구"], r["법정동"]): i + 1 for i, r in enumerate(ranked)}
by_dong = {}
for r in gap:
    by_dong.setdefault(r["법정동"], (r["구"], r["법정동"]))

sh = list(csv.DictReader(io.StringIO(rd(SH))))
matched, unmatched = 0, 0
pcts = []
for s in sh:
    gu = (s.get("구 분") or s.get("구분") or "").strip()
    loc = (s.get("위치") or "").strip()
    hjd = (s.get("행정동") or "").strip()
    dong = next((t for t in loc.replace(",", " ").split()
                 if t.endswith(("동", "리", "가")) and len(t) >= 2), hjd)
    k = (gu, dong) if (gu, dong) in rank else by_dong.get(dong)
    if k and k in rank:
        matched += 1
        pcts.append(rank[k] / N * 100)
    else:
        unmatched += 1

pcts.sort()
res = dict(total=len(sh), matched=matched, unmatched=unmatched,
           median=round(statistics.median(pcts), 1) if pcts else None)
for th in (10, 25, 50):
    c = sum(1 for p in pcts if p <= th)
    res["top%d" % th] = round(c / len(pcts) * 100, 1)

print("공유주차장 %d개소 / 법정동 매칭 %d (미매칭 %d)" % (res["total"], matched, unmatched))
print("Gap 순위 백분위 중앙값: %.1f%%" % res["median"])
for th in (10, 25, 50):
    print("  상위 %2d%% 사각지대 적중률: %5.1f%%  (무작위 기대 %d%%)"
          % (th, res["top%d" % th], th))
