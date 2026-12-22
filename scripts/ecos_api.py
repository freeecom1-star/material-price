"""한국은행 ECOS 원/달러 월평균 환율.

통계표 731Y004(주요국 통화의 대원화환율), 주기 M, 항목 0000001(원/미국달러 매매기준율), 0000100(평균자료).
ECOS_KEY가 없으면 샘플 키('sample')를 쓴다. 샘플 키는 한 번에 10건까지만 주므로 10개월씩 나눠 부른다.
"""
import json
import time
import urllib.request

from common import redact, ym_add

BASE = "https://ecos.bok.or.kr/api/StatisticSearch"
STAT = "731Y004/M/{start}/{end}/0000001/0000100"
MAX_TRIES = 5
WAIT_SEC = 5


class EcosError(Exception):
    pass


def parse(text):
    """응답 JSON → {ym: 환율}"""
    try:
        data = json.loads(text)
    except ValueError as e:
        raise EcosError(f"ECOS 응답을 읽을 수 없습니다: {text[:200]}") from e
    if "StatisticSearch" not in data:
        res = data.get("RESULT", {})
        if res.get("CODE") == "INFO-200":  # 해당하는 데이터가 없음
            return {}
        raise EcosError(f"ECOS 오류 {res.get('CODE', '?')}: {res.get('MESSAGE', text[:200])}")
    out = {}
    for row in data["StatisticSearch"].get("row", []):
        t = row["TIME"]
        out[f"{t[:4]}-{t[4:6]}"] = float(row["DATA_VALUE"])
    return out


def _get(url, timeout):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read().decode("utf-8")


def fetch_chunk(key, start_ym, end_ym, rows, opener=_get, sleep=time.sleep, timeout=30):
    url = f"{BASE}/{key}/json/kr/1/{rows}/" + STAT.format(
        start=start_ym.replace("-", ""), end=end_ym.replace("-", ""))
    last = None
    for attempt in range(1, MAX_TRIES + 1):
        try:
            return parse(opener(url, timeout))
        except EcosError as e:
            raise EcosError(redact(e, key)) from None
        except Exception as e:
            last = e
        if attempt < MAX_TRIES:
            sleep(WAIT_SEC)
    raise EcosError(f"ECOS {start_ym}~{end_ym}: {MAX_TRIES}번 시도했지만 실패 ({type(last).__name__}: {redact(last, key)})")


def fetch_fx(key, start_ym, end_ym, **kw):
    step = 10 if key == "sample" else 120
    out, cur = {}, start_ym
    while cur <= end_ym:
        chunk_end = min(ym_add(cur, step - 1), end_ym)
        out.update(fetch_chunk(key, cur, chunk_end, step, **kw))
        cur = ym_add(chunk_end, 1)
    return out
