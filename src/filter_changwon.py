# -*- coding: utf-8 -*-
"""전국 건축물대장 표제부(3.5GB)에서 창원시(시군구코드 4812x) 행만 스트리밍 추출.

zip을 디스크에 풀지 않고 직접 스트리밍하여 메모리/디스크 절약.
"""
import zipfile, io, os, collections, sys

BASE = os.environ.get("PARKING_BASE", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
Z = os.path.join(BASE, "data_raw", "건축물대장_표제부_202606.zip")
INNER = "mart_djy_03.txt"
OUT = os.path.join(BASE, "data_clean", "표제부_창원시.txt")
LOG = os.path.join(BASE, "output", "filter_changwon_log.txt")

SGG_IDX = 8          # 시군구코드 위치
PREFIX = "4812"      # 창원시 5개 구: 48121 의창 / 48123 성산 / 48125 마산합포 / 48127 마산회원 / 48129 진해

z = zipfile.ZipFile(Z)
total = 0
kept = 0
sgg_counter = collections.Counter()
nfield_counter = collections.Counter()
bad = 0

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with z.open(INNER) as raw, open(OUT, "w", encoding="utf-8", newline="") as out:
    stream = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
    for line in stream:
        total += 1
        if not line.strip():
            continue
        parts = line.rstrip("\n").split("|")
        if len(parts) <= SGG_IDX:
            bad += 1
            continue
        sgg = parts[SGG_IDX].strip()
        if sgg.startswith(PREFIX):
            out.write(line if line.endswith("\n") else line + "\n")
            kept += 1
            sgg_counter[sgg] += 1
            nfield_counter[len(parts)] += 1

lines = [
    "전체 읽은 행수 : %d" % total,
    "창원시 추출 행수: %d" % kept,
    "필드수 이상 행  : %d" % bad,
    "",
    "=== 시군구코드별 건수 ===",
]
for k, v in sorted(sgg_counter.items()):
    lines.append("  %s : %d" % (k, v))
lines.append("")
lines.append("=== 추출행 필드수 분포 ===")
for k, v in sorted(nfield_counter.items()):
    lines.append("  필드 %d개 : %d행" % (k, v))
lines.append("")
lines.append("출력파일: %s (%.1f MB)" % (OUT, os.path.getsize(OUT) / 1024**2))

open(LOG, "w", encoding="utf-8").write("\n".join(lines))
print("DONE kept=%d / total=%d" % (kept, total))
