"""원본 데이터 없이 돌아가는 검사. 야간 개방 가능 여부와 중복 제거 규칙을 확인한다."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import usecls  # noqa: E402


def row(use="업무시설", park=10, **kw):
    base = dict(addr="가상 주소 1", bname="가상 건물", use=use, use_etc="", hh=0, fam=0, ho=0, park=park)
    return {**base, **kw}


def test_office_parking_is_shared_at_its_rate():
    assert usecls.openable_row(row(park=100)) == pytest.approx(90)


@pytest.mark.parametrize(
    "r",
    [
        row(use="의료시설", park=100),               # 밤에도 운영
        row(park=4),                                 # 5면 미만
        row(park=100, ho=50),                        # 호수가 있는 오피스텔
        row(park=100, use_etc="업무시설(오피스텔)"),
        row(use="제1종근린생활시설", park=100, hh=3),  # 사는 사람이 있는 건물
        row(use="처음 보는 용도", park=100),
    ],
)
def test_excluded_buildings_supply_nothing(r):
    assert usecls.openable_row(r) == 0


def test_repeated_parking_is_counted_once_but_homes_are_kept():
    shared = [row(use="교육연구시설", park=30) for _ in range(3)]
    homes = [row(use="공동주택", park=30, hh=100) for _ in range(3)]
    kept = usecls.dedup_supply(shared + homes)
    assert [r["use"] for r in kept] == ["교육연구시설"] + ["공동주택"] * 3
