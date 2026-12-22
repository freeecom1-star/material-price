"""최초 1회: 5년치 과거 자료를 채운다. 여러 번(여러 날)에 나눠 돌려도 된다.

사용 예:
  python scripts/backfill.py                  # 5년 전부터 지난달까지, 7개 원소 모두
  python scripts/backfill.py --elements Mo Cr # 일부 원소만
  python scripts/backfill.py --start 2022-01 --end 2022-12
"""
import argparse
import sys

from common import history_start, last_closed_ym, load_config
from updater import run_update


def main(argv=None):
    cfg = load_config()
    p = argparse.ArgumentParser(description="과거 자료 채우기")
    p.add_argument("--start", default=history_start(cfg["defaults"]), help="시작 달 YYYY-MM (기본: 지난달의 60개월 전)")
    p.add_argument("--end", default=last_closed_ym(), help="끝 달 YYYY-MM (기본: 지난달)")
    p.add_argument("--elements", nargs="*", help="원소 기호(예: Ni Cr). 비우면 전부")
    a = p.parse_args(argv)
    code = run_update(a.start, a.end, element_ids=a.elements)
    return code


if __name__ == "__main__":
    sys.exit(main())
