"""매일 실행: 최근 3개월(관세청 정정 반영)과 그 달 환율을 다시 받아 덮어쓴다.

사용: python scripts/collect.py
실패해도 종료 코드는 0이다(상태 파일을 저장소에 올려야 하므로). 실패 여부는 data/status.json의 last_result에 남는다.
"""
import sys

from common import last_closed_ym, ym_add
from updater import run_update

RECENT_MONTHS = 3


def main():
    end = last_closed_ym()
    start = ym_add(end, -(RECENT_MONTHS - 1))
    run_update(start, end)
    return 0


if __name__ == "__main__":
    sys.exit(main())
