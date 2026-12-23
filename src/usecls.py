# -*- coding: utf-8 -*-
"""건축물 주용도 분류 — 야간 부설주차장 개방 가능성 판정 (창원시 실데이터 46종 전수)

설계 원칙
  · 화이트리스트: 아래 OPENABLE 에 명시된 용도만 '공급'으로 인정.
    (구 건축법 용도명·미분류값이 기본값으로 새어드는 것을 차단)
  · 세대/가구가 있는 건물은 거주자가 야간에 사용하므로 공급에서 제외.
  · 판정 근거: 서울특별시 '건축물 부설주차장 개방 지원사업'
      대상 = 일반 건축물·학교·기업체·종교시설 / 최소 5면 이상 + 2년 약정
"""

# 주거 용도
RESIDENTIAL = {"단독주택", "공동주택"}

# 야간(22:00~08:00) 개방 가능 용도와 유휴율
OPENABLE = {
    "교육연구시설": 0.95,        # 학교 — 서울 사업 최우선(최대 3천만원)
    "교육연구및복지시설": 0.95,   # 구 용도명
    "학원": 0.90,
    "업무시설": 0.90,            # 사무실·공공청사 — 서울 '기업체'
    "일반업무시설": 0.90,        # 구 용도명
    "공공용시설": 0.90,
    "종교시설": 0.85,            # 서울 명시 대상
    "수련시설": 0.80,
    "생활권수련시설": 0.80,
    "노유자시설": 0.75,
    "제1종근린생활시설": 0.70,
    "근린생활시설": 0.65,
    "창고시설": 0.65,
    "기타창고시설": 0.65,
    "방송통신시설": 0.60,
    "문화및집회시설": 0.60,
    "운동시설": 0.45,
    "체육도장": 0.45,
    "제2종근린생활시설": 0.35,   # 음식점·주점 심야영업 반영
}

# 공급에서 제외하는 용도와 사유
EXCLUDED = {
    "판매시설": "백화점·대형마트 — 야간 자체이용·보안, 개방사업 대상 아님",
    "판매및영업시설": "판매시설(구 용도명) — 동일 사유",
    "공장": "산업보안·안전관리, 교대근무",
    "유해공장": "산업보안·안전",
    "의료시설": "응급·입원 24시간 운영",
    "숙박시설": "야간이 이용 피크",
    "위락시설": "야간이 이용 피크",
    "야영장시설": "야간이 이용 피크",
    "관광휴게시설": "야간 운영 시설",
    "운수시설": "터미널·역사 야간 운영",
    "자동차관련시설": "정비·매매시설 야간 폐쇄, 보안",
    "교정및군사시설": "보안시설 개방 불가",
    "교정시설": "보안시설 개방 불가",
    "국방,군사시설": "보안시설 개방 불가",
    "위험물저장및처리시설": "안전상 개방 불가",
    "발전시설": "보안·안전상 개방 불가",
    "분뇨.쓰레기처리시설": "용도 부적합",
    "분뇨처리시설": "용도 부적합",
    "자원순환관련시설": "용도 부적합",
    "동물및식물관련시설": "용도 부적합",
    "묘지관련시설": "용도 부적합",
    "장례시설": "야간 조문 — 부적합",
    "마을공동시설": "부속·소규모 시설",
    "관리동": "부속·소규모 시설",
    "": "주용도 미기재 — 판정 불가로 보수적 제외",
}

MIN_OPEN = 5          # 서울 기준 최소 개방 면수

# 주거성 혼재 판정 키워드 — 기타용도/건물명에 등장하면 야간 거주자 이용으로 간주
RESI_KEYWORDS = ("오피스텔", "생활형숙박", "생활숙박", "도시형생활주택",
                 "아파트", "연립주택", "다세대", "다가구", "기숙사", "주택", "주거")


def is_residential(use, hh, fam):
    """주거로 볼 것인가 (수요 측)"""
    return (use in RESIDENTIAL) or (max(hh, fam) > 0)


def is_resi_mixed(ho=0, use_etc="", bname=""):
    """주거성 혼재 건물인가 (공급 부적격).

    오피스텔·생활형숙박시설은 주용도가 '업무시설'로 등록되지만 실제로는
    야간에 거주자가 주차장을 사용하므로 개방 대상이 될 수 없다.
    이들은 세대수·가구수가 아니라 '호수(ho)'로 집계된다.
    """
    if (ho or 0) > 0:
        return True
    blob = (use_etc or "") + " " + (bname or "")
    return any(k in blob for k in RESI_KEYWORDS)


def openable_spaces(use, park, hh, fam, ho=0, use_etc="", bname=""):
    """야간 제공 가능 면수. 개방 불가면 0.

    · 세대/가구가 있는 건물 → 제외 (거주자 야간 이용)
    · 호수(ho)가 있거나 오피스텔·생활형숙박 등 주거성 혼재 → 제외
    · 화이트리스트에 없으면 제외
    · 5면 미만 제외(서울 최소 개방기준)
    """
    if max(hh, fam) > 0:
        return 0.0
    if is_resi_mixed(ho, use_etc, bname):
        return 0.0
    rate = OPENABLE.get((use or "").strip())
    if rate is None:
        return 0.0
    if park < MIN_OPEN:
        return 0.0
    return park * rate


def openable_row(r):
    """행(dict) 기반 편의 래퍼"""
    g = lambda k: float(r.get(k) or 0)
    return openable_spaces(r.get("use", ""), g("park"), g("hh"), g("fam"),
                           g("ho"), r.get("use_etc", ""), r.get("bname", ""))


def dedup_supply(rows, addr_key="addr", name_key="bname", park_key="park"):
    """부설주차 중복 기재 제거.

    한 대지에 여러 동이 있는 건물(학교·주민센터 등)은 동별 표제부마다
    '부지 전체 주차면수'가 반복 기재된다. (대지위치+건물명+주차면수)가
    동일한 레코드는 같은 주차장을 가리키므로 1건만 남긴다.

    주의: 주거 레코드(세대·가구 보유)는 수요 산정의 근거이므로 절대 제거하지 않는다.
          중복 제거는 '공급'으로 쓰이는 비주거 레코드에만 적용한다.
    """
    seen, out = set(), []
    for r in rows:
        hh = float(r.get("hh") or 0)
        fam = float(r.get("fam") or 0)
        use = str(r.get("use", "")).strip()
        if use in RESIDENTIAL or max(hh, fam) > 0:      # 주거 → 항상 유지
            out.append(r)
            continue
        k = (str(r.get(addr_key, "")), str(r.get(name_key, "")), float(r.get(park_key) or 0))
        if k[2] > 0 and k in seen:
            continue
        seen.add(k)
        out.append(r)
    return out


def reason(use, park, hh, fam, ho=0, use_etc="", bname=""):
    """제외 사유(진단용)"""
    u = (use or "").strip()
    if max(hh, fam) > 0:
        return "세대/가구 보유 — 거주자 야간 이용"
    if u in RESIDENTIAL:
        return "주거용도"
    if is_resi_mixed(ho, use_etc, bname):
        return "오피스텔·생활형숙박 등 주거성 혼재 — 거주자 야간 이용"
    if u in OPENABLE:
        return None if park >= MIN_OPEN else "5면 미만(서울 최소기준 미달)"
    return EXCLUDED.get(u, "미분류 용도 — 보수적 제외")
