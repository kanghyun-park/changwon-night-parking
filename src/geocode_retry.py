# -*- coding: utf-8 -*-
"""지오코딩 실패분 재시도 — 주소 표기 정규화 후 재조회

실패 유형: '...가술리 351번지' 처럼 읍면 지번에서 '번지' 접미사/산번지 등으로 실패
"""
import json, os, re, sys, time, urllib.parse, urllib.request

BASE = os.environ.get("PARKING_BASE", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE = os.path.join(BASE, "data_clean", "geocode_cache.json")
KEY = os.environ.get("KAKAO_KEY", "").strip()
if not KEY:
    sys.exit("KAKAO_KEY 필요")


def q(addr):
    p = urllib.parse.urlencode({"query": addr, "size": 1})
    r = urllib.request.Request("https://dapi.kakao.com/v2/local/search/address.json?" + p,
                               headers={"Authorization": "KakaoAK " + KEY})
    try:
        with urllib.request.urlopen(r, timeout=10) as f:
            j = json.loads(f.read().decode())
        d = j.get("documents") or []
        if d:
            return float(d[0]["x"]), float(d[0]["y"])
    except Exception:
        pass
    return None


def variants(a):
    """주소 표기 변형 생성"""
    v = []
    b = a.strip()
    v.append(re.sub(r"번지$", "", b).strip())                 # '번지' 제거
    v.append(re.sub(r"\s*산(\d)", r" 산 \1", b))              # 산번지 띄우기
    v.append(re.sub(r"번지$", "", b).replace("경상남도 ", ""))  # 시도 생략
    v.append(re.sub(r"-\d+번지$", "", b).strip())             # 부번 제거(본번만)
    v.append(re.sub(r"번지$", "", re.sub(r"\s+", " ", b)))
    out, seen = [], set()
    for x in v:
        x = x.strip()
        if x and x != b and x not in seen:
            seen.add(x); out.append(x)
    return out


def main():
    cache = json.load(open(CACHE, encoding="utf-8"))
    fails = [k for k, v in cache.items() if not v]
    print("실패 %d건 재시도" % len(fails))
    fixed = 0
    for i, a in enumerate(fails, 1):
        for cand in variants(a):
            r = q(cand)
            time.sleep(0.035)
            if r:
                cache[a] = r
                fixed += 1
                break
        if i % 200 == 0:
            json.dump(cache, open(CACHE, "w", encoding="utf-8"))
            print("  %d/%d 복구 %d" % (i, len(fails), fixed))
    json.dump(cache, open(CACHE, "w", encoding="utf-8"))
    ok = sum(1 for v in cache.values() if v)
    print("완료: 복구 %d / 전체 성공률 %.1f%%" % (fixed, ok / len(cache) * 100))


if __name__ == "__main__":
    main()
