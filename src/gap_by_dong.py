# -*- coding: utf-8 -*-
"""Gap 분석 v4 (현실화) — 실제 개방 가능한 건물만 공급으로 인정

■ 근거: 서울특별시 '건축물 부설주차장 개방 지원사업'
   - 법적근거: 주차장법 제19조제13항, 서울시 주차장 설치·관리 조례 제24조
   - 대상: "일반 건축물, 학교, 기업체, 종교시설 등"
   - 요건: 5면 이상 개방 + 2년 이상 약정 (소규모 3~4면 별도)
   - 지원: 일반 최대 2,500만원(주간/야간)·3,000만원(전일), 학교 최대 3,000만원,
           운영수익 보전 최대 3,000만원, 배상책임보험료 최대 200만원
   - 시간대: 주간(08~19) / 야간(19~익일08) / 전일

■ 본 분석의 보수적 처리
   - 야간 시간대는 22:00~08:00 (창원 상업시설 실제 영업종료 반영, 서울 19시보다 보수적)
   - 아래 '개방 불가' 유형은 공급에서 완전히 제외
   - 건물당 5면 미만은 제외 (서울 최소 개방면수 기준)
"""
import csv, collections, os, io

BASE = os.environ.get("PARKING_BASE", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MASTER = os.path.join(BASE, "data_clean", "master_building.csv")
PARK = os.path.join(BASE, "data_raw", "경상남도_창원시_주차장정보_20260421.csv")
SHARED = os.path.join(BASE, "data_raw", "창원시_공유주차장_20250418.csv")
OUT_CSV = os.path.join(BASE, "output", "gap_realistic.csv")
OUT_TXT = os.path.join(BASE, "output", "gap_realistic.txt")

CARS_ACTUAL = 541561
RES = {"공동주택", "단독주택"}


def hh_est(r):
    v = max(r["hh"], r["fam"])
    if v == 0 and r["use"] == "단독주택":
        v = 1.0
    return v


def parse_dong(a):
    p = a.split()
    return (p[2], p[3]) if len(p) >= 4 and p[1] == "창원시" else ("?", "?")


def rd(p):
    raw = open(p, "rb").read()
    for e in ("utf-8-sig", "cp949", "utf-8"):
        try:
            return raw.decode(e)
        except UnicodeDecodeError:
            pass
    return raw.decode("utf-8", "replace")


rows = list(csv.DictReader(open(MASTER, encoding="utf-8-sig")))
for r in rows:
    for k in ("area", "hh", "fam", "ho", "park", "ndong"):
        r[k] = float(r[k] or 0)
    r["gu"], r["dong"] = parse_dong(r["addr"])

TOTAL_HH = sum(hh_est(r) for r in rows)
CAR_PER_HH = CARS_ACTUAL / TOTAL_HH

D = collections.defaultdict(lambda: dict(hh=0.0, rp=0.0, idle=0.0, raw=0.0,
                                         pub=0.0, src=collections.Counter(), nbld=0))
excl_stat = collections.Counter(); excl_face = collections.Counter()
small_face = 0.0

import usecls                       # 46종 전수 화이트리스트 분류(공용)
_before = len(rows)
rows = usecls.dedup_supply(rows)    # 복수동 부지의 주차면수 반복 기재 제거
print("중복 부설주차 기재 제거: %d건" % (_before - len(rows)))
for r in rows:
    d = D[(r["gu"], r["dong"])]
    h = hh_est(r)
    if usecls.is_residential(r["use"], r["hh"], r["fam"]):
        d["hh"] += h
        d["rp"] += r["park"]
        continue
    d["raw"] += r["park"]
    prov = usecls.openable_row(r)
    if prov <= 0:
        why = usecls.reason(r["use"], r["park"], r["hh"], r["fam"],
                            r["ho"], r.get("use_etc", ""), r.get("bname", "")) or "제외"
        if "5면 미만" in why:
            small_face += r["park"]
        else:
            excl_stat[r["use"] or "(빈값)"] += 1
            excl_face[r["use"] or "(빈값)"] += r["park"]
        continue
    d["idle"] += prov
    d["nbld"] += 1
    d["src"][r["use"]] += prov

for p in csv.DictReader(io.StringIO(rd(PARK))):
    gu, dong = parse_dong((p.get("소재지지번주소") or "").strip())
    try:
        n = float(p.get("주차구획수") or 0)
    except ValueError:
        n = 0.0
    if (gu, dong) in D:
        D[(gu, dong)]["pub"] += n

sh_cnt = collections.Counter()
for s in csv.DictReader(io.StringIO(rd(SHARED))):
    loc = (s.get("위치") or "").strip(); hjd = (s.get("행정동") or "").strip()
    gu = (s.get("구 분") or s.get("구분") or "").strip()
    dong = next((t for t in loc.replace(",", " ").split()
                 if t.endswith(("동", "리", "가")) and len(t) >= 2), hjd)
    sh_cnt[(gu, dong)] += 1

res = []
for (gu, dong), d in D.items():
    if gu == "?":
        continue
    dem = d["hh"] * CAR_PER_HH
    dfc = max(0.0, dem - d["rp"])
    sup = d["idle"] + d["pub"]
    res.append(dict(구=gu, 법정동=dong, 가구수=round(d["hh"]),
                    야간주차수요=round(dem), 주거부설=round(d["rp"]),
                    가구당주차면=round(d["rp"] / d["hh"], 2) if d["hh"] else 0,
                    주거부족=round(dfc),
                    비주거부설_전체=round(d["raw"]),
                    개방가능건물수=d["nbld"], 야간유휴_현실=round(d["idle"]),
                    공영=round(d["pub"]), 가용공급=round(sup), Gap=round(dfc - sup),
                    충족률=round(sup / dfc * 100, 1) if dfc > 0 else None,
                    기존공유주차장=sh_cnt.get((gu, dong), 0),
                    주요유휴원=", ".join("%s(%d)" % (k, round(v)) for k, v in d["src"].most_common(3))))
res.sort(key=lambda x: x["Gap"], reverse=True)

with open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(res[0].keys()))
    w.writeheader(); w.writerows(res)

T = lambda k: sum(x[k] for x in res)
L = []
L.append("창원시 야간 주차 격차 분석 — 개방 현실성 반영 (최종)")
L.append("야간 22:00~08:00 / 수요계수 %.3f (실측 승용차 %d대 기준)" % (CAR_PER_HH, CARS_ACTUAL))
L.append("=" * 82)
L.append("[개방 대상 판정 기준 — 서울시 부설주차장 개방 지원사업 준용]")
L.append("  대상: 일반 건축물·학교·기업체·종교시설 / 최소 5면 이상 + 2년 약정")
L.append("")
L.append("  ▶ 개방 가능 유형과 야간 유휴율 (화이트리스트 %d종)" % len(usecls.OPENABLE))
for k, v in sorted(usecls.OPENABLE.items(), key=lambda kv: -kv[1]):
    L.append("      %-18s %.2f" % (k, v))
L.append("")
L.append("  ▶ 공급에서 제외한 유형")
L.append("      %-18s %8s %8s  %s" % ("용도", "건물수", "주차면", "제외 사유"))
for k, v in excl_face.most_common():
    why = usecls.EXCLUDED.get(k if k != "(빈값)" else "", "세대/가구 보유 또는 미분류 — 보수적 제외")
    L.append("      %-18s %8d %8d  %s" % (k, excl_stat[k], round(v), why))
L.append("      %-16s %8s %8d  5면 미만 소규모(서울 최소기준 미달)" % ("(소규모)", "-", round(small_face)))

L.append("")
L.append("[전체 결과]")
L.append("  가구 %d / 야간 주차수요 %d대" % (T("가구수"), T("야간주차수요")))
L.append("  주거 부설주차 %d면 (가구당 %.2f면)" % (T("주거부설"), T("주거부설") / T("가구수")))
L.append("  ▶ 주거 주차부족 %d대" % T("주거부족"))
L.append("  비주거 부설주차 전체 %d면" % T("비주거부설_전체"))
L.append("  ▶ 이 중 실제 개방가능 건물 %d동에서 야간 유휴 %d면"
         % (T("개방가능건물수"), T("야간유휴_현실")))
L.append("  공영주차장 %d면" % T("공영"))
L.append("  ▶ 야간 가용공급 %d면 = 부족량의 %.0f%%"
         % (T("야간유휴_현실") + T("공영"),
            (T("야간유휴_현실") + T("공영")) / T("주거부족") * 100))
pos = [x for x in res if x["Gap"] > 0]
L.append("  ▶ 사각지대(Gap>0) %d / %d개 법정동" % (len(pos), len(res)))

L.append("\n" + "=" * 82)
L.append("[A] 야간 주차 사각지대 TOP 20")
L.append("=" * 82)
L.append("%-6s %-8s %7s %7s %8s %8s %7s %4s"
         % ("구", "법정동", "가구", "면/가구", "부족", "야간유휴", "Gap", "기존"))
for x in res[:20]:
    L.append("%-6s %-8s %7d %7.2f %8d %8d %7d %4d"
             % (x["구"][:6], x["법정동"][:8], x["가구수"], x["가구당주차면"],
                x["주거부족"], x["야간유휴_현실"], x["Gap"], x["기존공유주차장"]))

L.append("\n" + "=" * 82)
L.append("[B] 즉시 매칭 우선순위 — 개방 가능한 유휴가 실제로 있는 곳")
L.append("=" * 82)
cand = [x for x in res if x["주거부족"] > 200 and x["야간유휴_현실"] > 200]
cand.sort(key=lambda x: min(x["주거부족"], x["야간유휴_현실"]), reverse=True)
L.append("%-6s %-8s %8s %8s %6s %5s  %s"
         % ("구", "법정동", "부족", "개방가능", "충족%", "건물", "주요 대상(면)"))
for x in cand[:15]:
    L.append("%-6s %-8s %8d %8d %6s %5d  %s"
             % (x["구"][:6], x["법정동"][:8], x["주거부족"], x["야간유휴_현실"],
                x["충족률"], x["개방가능건물수"], x["주요유휴원"][:40]))

open(OUT_TXT, "w", encoding="utf-8").write("\n".join(L))
print("ok CAR=%.3f dongs=%d" % (CAR_PER_HH, len(res)))
