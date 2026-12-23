# -*- coding: utf-8 -*-
"""총괄표제부 전국파일에서 창원시(4812x) 추출 + 구조 검증"""
import zipfile, io, collections, os

BASE = os.environ.get("PARKING_BASE", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
Z = os.path.join(BASE, "data_raw", "건축물대장_총괄표제부_202606.zip")
OUT = os.path.join(BASE, "data_clean", "총괄표제부_창원시.txt")
LOG = os.path.join(BASE, "output", "filter_total_log.txt")

SGG_IDX = 10          # 총괄표제부는 신구대장구분 2필드가 추가되어 표제부(8)와 다름
PREFIX = "4812"
NFIELD = 64

z = zipfile.ZipFile(Z)
names = z.namelist()
inner = names[0]

L = ["zip 내부: %s" % names]

total = kept = bad = 0
sgg_c = collections.Counter()
nf_c = collections.Counter()
sample = []

with z.open(inner) as raw, open(OUT, "w", encoding="utf-8", newline="") as out:
    st = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
    for line in st:
        total += 1
        if not line.strip():
            continue
        p = line.rstrip("\n").split("|")
        nf_c[len(p)] += 1
        if len(p) <= SGG_IDX:
            bad += 1
            continue
        if p[SGG_IDX].strip().startswith(PREFIX):
            out.write(line if line.endswith("\n") else line + "\n")
            kept += 1
            sgg_c[p[SGG_IDX].strip()] += 1
            if len(sample) < 3:
                sample.append(p)

L.append("전체 %d행 / 창원 %d행 / 이상 %d" % (total, kept, bad))
L.append("필드수 분포: %s" % dict(nf_c.most_common(5)))
L.append("\n시군구별: %s" % dict(sorted(sgg_c.items())))
L.append("\n=== 샘플 3행 핵심필드 ===")
NAME = {7: "대지위치", 9: "건물명", 10: "시군구", 11: "법정동", 13: "번", 14: "지",
        31: "주용도", 33: "세대수", 35: "주건축물수", 38: "총주차수",
        43: "옥내자주", 45: "옥외자주", 39: "옥내기계", 41: "옥외기계"}
for p in sample:
    L.append("  " + " | ".join("%s=%s" % (v, p[k] if k < len(p) else "?") for k, v in sorted(NAME.items())))
L.append("\n출력: %.1f MB" % (os.path.getsize(OUT) / 1024**2))
open(LOG, "w", encoding="utf-8").write("\n".join(L))
print("DONE kept=%d total=%d" % (kept, total))
