# -*- coding: utf-8 -*-
"""구별 자동차 등록현황(2025.07) → 가구당 승용차 보유대수 산정

건축물대장 기반 추정 가구수 대신, 실측 등록대수로 수요계수를 확정한다.
"""
import os, re, zipfile, csv
import xml.etree.ElementTree as ET

BASE = os.environ.get("PARKING_BASE", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(BASE, "data_raw", "창원시 읍면동 자동차 등록현황_20250804.xlsx")
OUT = os.path.join(BASE, "output", "car_ownership.txt")


def strip_ns(e):
    for x in e.iter():
        if isinstance(x.tag, str) and "}" in x.tag:
            x.tag = x.tag.split("}", 1)[1]
    return e


def col_idx(ref):
    m = re.match(r"([A-Z]+)(\d+)", ref or "")
    if not m:
        return 0, 0
    n = 0
    for ch in m.group(1):
        n = n * 26 + (ord(ch) - 64)
    return n - 1, int(m.group(2))


z = zipfile.ZipFile(SRC)
shared = []
if "xl/sharedStrings.xml" in z.namelist():
    sr = strip_ns(ET.fromstring(z.read("xl/sharedStrings.xml")))
    shared = ["".join(t.text or "" for t in si.iter("t")) for si in sr.iter("si")]

recs = []
for s in sorted((n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n)),
                key=lambda n: int(re.search(r"(\d+)", n.split("/")[-1]).group(1))):
    root = strip_ns(ET.fromstring(z.read(s)))
    cells = {}
    for c in root.iter("c"):
        ci, ri = col_idx(c.get("r"))
        t = c.get("t"); v = c.find("v")
        val = None
        if t == "s" and v is not None:
            try:
                val = shared[int(v.text)]
            except Exception:
                pass
        elif v is not None:
            try:
                val = float(v.text)
                if val == int(val):
                    val = int(val)
            except Exception:
                val = v.text
        cells.setdefault(ri, {})[ci] = val
    if not cells:
        continue
    mx = max(max(d) for d in cells.values())
    grid = [[cells[r].get(i) for i in range(mx + 1)] for r in sorted(cells)]

    gu = None
    cur = {}
    for r in grid:
        txt = [("" if v is None else str(v).strip()) for v in r]
        m = next((t for t in txt if t.startswith("창원시 ")), None)
        if m:
            gu = m.replace("창원시 ", "")
        use = next((t for t in txt if t in ("비사업용", "사업용", "계")), None)
        if gu and use:
            nums = [v for v in r if isinstance(v, (int, float))]
            if len(nums) >= 1:
                cur[use] = nums          # [승용, 승합, 화물, 특수]
    if gu and "비사업용" in cur:
        recs.append(dict(구=gu,
                         비사업용승용=cur["비사업용"][0],
                         사업용승용=cur.get("사업용", [0])[0],
                         계승용=cur.get("계", [0])[0]))

L = []
L.append("창원시 자동차 등록현황 (기준 2025.07, 자동차관리시스템)")
L.append("=" * 62)
L.append("%-12s %12s %10s %10s" % ("구", "비사업용 승용", "사업용", "계"))
for r in recs:
    L.append("%-12s %12d %10d %10d" % (r["구"], r["비사업용승용"], r["사업용승용"], r["계승용"]))
tn = sum(r["비사업용승용"] for r in recs)
ta = sum(r["계승용"] for r in recs)
L.append("-" * 62)
L.append("%-12s %12d %10s %10d" % ("창원시 합계", tn, "", ta))

# 가구수 기준
HH_REG = 456000          # 창원시 주민등록 세대수(약)
HH_BLD = 408621          # 본 분석 건축물대장 기반 추정 가구수
L.append("")
L.append("[가구당 승용차 보유대수]")
L.append("  · 주민등록 세대수 %d 기준 : %.3f 대/세대" % (HH_REG, tn / HH_REG))
L.append("  · 본 분석 추정가구 %d 기준: %.3f 대/가구" % (HH_BLD, tn / HH_BLD))
L.append("")
L.append("→ 야간 주차수요는 '거주자 차량'이므로 사업용(렌터카·법인 등)을 제외한")
L.append("  비사업용 승용차 기준이 타당. 본 분석 가구수 체계와 정합성을 맞추어")
L.append("  CAR_PER_HH = %.2f 로 확정한다. (기존 가정값 0.94 대비 검증)" % (tn / HH_BLD))

os.makedirs(os.path.dirname(OUT), exist_ok=True)
open(OUT, "w", encoding="utf-8").write("\n".join(L))
print("\n".join(L))
