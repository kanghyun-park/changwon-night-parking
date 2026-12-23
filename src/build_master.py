# -*- coding: utf-8 -*-
"""표제부 + 총괄표제부 결합 → 창원시 건물/단지 마스터 생성

결합 원칙(건축물대장 구조에 근거)
  - 총괄표제부: 한 대지에 2개 이상 동이 있는 '단지'의 총괄 정보.
    아파트 단지의 주차면수는 여기에만 기록되고 동별 표제부에는 없거나 총계가 반복 기재됨.
  - 따라서 총괄표제부가 존재하는 대지는 총괄 레코드를 사용하고,
    없는 대지(단일 동 건물 = 단독주택·근생 등)는 표제부 레코드를 사용한다.
"""
import collections, os, csv

BASE = os.environ.get("PARKING_BASE", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
P_TTL = os.path.join(BASE, "data_clean", "표제부_창원시.txt")          # 동별
P_TOT = os.path.join(BASE, "data_clean", "총괄표제부_창원시.txt")       # 단지별
OUT = os.path.join(BASE, "data_clean", "master_building.csv")
LOG = os.path.join(BASE, "output", "build_master.txt")

# 표제부 인덱스(77필드)
T = dict(gb=2, addr=5, road=6, bname=7, sgg=8, bjd=9, bun=11, ji=12,
         land=25, area=28, use_cd=34, use_nm=35, use_etc=36, hh=40, fam=41, ho=66,
         mi=50, mo=52, si=54, so=56, apv=60)
# 총괄표제부 인덱스(64필드)
G = dict(addr=7, road=8, bname=9, sgg=10, bjd=11, bun=13, ji=14,
         land=24, area=27, use_cd=30, use_nm=31, use_etc=32, hh=33, fam=34,
         nmain=35, totpark=38, mi=39, mo=41, si=43, so=45, apv=49, ho=55)

SGG = {"48121": "의창구", "48123": "성산구", "48125": "마산합포구",
       "48127": "마산회원구", "48129": "진해구"}


def num(s):
    s = (s or "").strip()
    try:
        return float(s) if s else 0.0
    except ValueError:
        return 0.0


def load(path, nfield):
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            p = line.rstrip("\n").split("|")
            if len(p) >= nfield:
                out.append(p)
    return out


ttl = load(P_TTL, 77)
tot = load(P_TOT, 64)

L = ["표제부 %d행 / 총괄표제부 %d행" % (len(ttl), len(tot))]


def key_t(r):
    return (r[T["sgg"]], r[T["bjd"]], r[T["bun"]], r[T["ji"]])


def key_g(r):
    return (r[G["sgg"]], r[G["bjd"]], r[G["bun"]], r[G["ji"]])


def park_t(r):
    return num(r[T["mi"]]) + num(r[T["mo"]]) + num(r[T["si"]]) + num(r[T["so"]])


def park_g(r):
    tp = num(r[G["totpark"]])
    parts = num(r[G["mi"]]) + num(r[G["mo"]]) + num(r[G["si"]]) + num(r[G["so"]])
    return max(tp, parts)


# 대지별 총괄 레코드
tot_by_parcel = collections.defaultdict(list)
for r in tot:
    tot_by_parcel[key_g(r)].append(r)
multi_tot = sum(1 for v in tot_by_parcel.values() if len(v) > 1)
L.append("총괄 대지수 %d (한 대지에 총괄 2건 이상: %d)" % (len(tot_by_parcel), multi_tot))

ttl_by_parcel = collections.defaultdict(list)
for r in ttl:
    ttl_by_parcel[key_t(r)].append(r)
L.append("표제부 대지수 %d" % len(ttl_by_parcel))

covered = set(tot_by_parcel) & set(ttl_by_parcel)
L.append("총괄이 커버하는 대지 %d개 (표제부 %d행 해당)"
         % (len(covered), sum(len(ttl_by_parcel[k]) for k in covered)))

# ---------- 마스터 구성 ----------
records = []   # dict
for k, v in tot_by_parcel.items():
    for r in v:
        records.append(dict(
            src="총괄", sgg=SGG.get(r[G["sgg"]], r[G["sgg"]]), sggcd=r[G["sgg"]],
            bjd=r[G["bjd"]], addr=r[G["addr"]], road=r[G["road"]], bname=r[G["bname"]].strip(),
            use=r[G["use_nm"]].strip(), use_etc=r[G["use_etc"]].strip(),
            area=num(r[G["area"]]), land=num(r[G["land"]]),
            hh=num(r[G["hh"]]), fam=num(r[G["fam"]]), ho=num(r[G["ho"]]),
            park=park_g(r), apv=r[G["apv"]].strip(), ndong=num(r[G["nmain"]])))

skipped = 0
for k, v in ttl_by_parcel.items():
    if k in tot_by_parcel:
        skipped += len(v)
        continue
    for r in v:
        records.append(dict(
            src="표제", sgg=SGG.get(r[T["sgg"]], r[T["sgg"]]), sggcd=r[T["sgg"]],
            bjd=r[T["bjd"]], addr=r[T["addr"]], road=r[T["road"]], bname=r[T["bname"]].strip(),
            use=r[T["use_nm"]].strip(), use_etc=r[T["use_etc"]].strip(),
            area=num(r[T["area"]]), land=num(r[T["land"]]),
            hh=num(r[T["hh"]]), fam=num(r[T["fam"]]), ho=num(r[T["ho"]]),
            park=park_t(r), apv=r[T["apv"]].strip(), ndong=1))

L.append("\n마스터 레코드 %d건 (총괄 %d + 표제 %d, 표제부에서 제외된 중복행 %d)"
         % (len(records), len(tot), len(records) - len(tot), skipped))

# ---------- 검증 ----------
tot_park = sum(x["park"] for x in records)
L.append("\n=== 검증 ===")
L.append("창원시 총 부설주차면수: %d면   (참고: 등록차량 약 52만대)" % int(tot_park))

apt = [x for x in records if x["use"] == "공동주택"]
apt_hh = sum(x["hh"] for x in apt)
apt_pk = sum(x["park"] for x in apt)
L.append("공동주택: 단지/건물 %d건, 세대 %d, 주차 %d면 → 세대당 %.2f면  (현실 0.8~1.5)"
         % (len(apt), int(apt_hh), int(apt_pk), apt_pk / max(1, apt_hh)))

# 이전(표제부 단독) 대비
L.append("\n[비교] 표제부 단독 SUM: 1,346,159면(세대당 2.11) / 대지MAX: 325,998면(0.24)")

# 주요 대단지 확인
L.append("\n=== 주요 대단지 주차면 확인 ===")
for nm in ["마린애시앙부영", "노블파크", "트리비앙", "메트로시티", "코오롱하늘채", "성원아파트"]:
    hit = [x for x in records if nm in (x["bname"] or "")]
    if hit:
        h = max(hit, key=lambda x: x["hh"])
        L.append("  %-14s src=%s 세대%5d 주차%5d 세대당%.2f  (%d건)"
                 % (nm, h["src"], int(h["hh"]), int(h["park"]),
                    h["park"] / max(1, h["hh"]), len(hit)))
    else:
        L.append("  %-14s 없음" % nm)

# 용도별
L.append("\n=== 용도별 주차면수 상위 15 ===")
c = collections.Counter()
cnt = collections.Counter()
for x in records:
    c[x["use"]] += x["park"]
    cnt[x["use"]] += 1
for nm, v in c.most_common(15):
    L.append("  %-20s %8d면 (%d건)" % (nm[:20], int(v), cnt[nm]))

# 구별
L.append("\n=== 구별 ===")
for code, nm in SGG.items():
    sub = [x for x in records if x["sggcd"] == code]
    L.append("  %-8s %6d건 주차%7d면 세대%6d"
             % (nm, len(sub), int(sum(x["park"] for x in sub)), int(sum(x["hh"] for x in sub))))

# 저장
with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(records[0].keys()))
    w.writeheader()
    w.writerows(records)
L.append("\n저장: %s (%.1f MB)" % (OUT, os.path.getsize(OUT) / 1024**2))

open(LOG, "w", encoding="utf-8").write("\n".join(L))
print("ok records=%d" % len(records))
