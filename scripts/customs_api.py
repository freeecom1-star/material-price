"""관세청 품목별 국가별 수출입실적(GW) API 호출.

- cntyCd(국가코드) 없이 hsSgn(6자리)로 부르면 모든 나라 × 10자리 품목 × 월 행이 온다.
- 맨 앞 '총계' 행은 버리고, 나머지 행을 월별로 더한다.
- 한 번에 최대 12개월까지 부른다. 응답이 없으면 5초 간격으로 최대 5번 다시 시도한다.
"""
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from common import redact, ym_add

URL = "https://apis.data.go.kr/1220000/nitemtrade/getNitemtradeList"
MAX_TRIES = 5
WAIT_SEC = 5


class CustomsError(Exception):
    pass


def parse_items(xml_text):
    """응답 XML → {ym: (수입중량 kg, 수입금액 USD)}"""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        raise CustomsError(f"응답을 읽을 수 없습니다(XML 아님): {xml_text[:200]}") from e
    code = (root.findtext("header/resultCode") or "").strip()
    if code != "00":
        msg = (root.findtext("header/resultMsg") or root.findtext(".//returnAuthMsg") or "").strip()
        raise CustomsError(f"관세청 API 오류 {code or '?'}: {msg or xml_text[:200]}")
    totals = {}
    for item in root.iter("item"):
        year = (item.findtext("year") or "").strip()
        if not year or year == "총계" or "." not in year:
            continue
        ym = year.replace(".", "-")
        w = float(item.findtext("impWgt") or 0)
        usd = float(item.findtext("impDlr") or 0)
        pw, pu = totals.get(ym, (0.0, 0.0))
        totals[ym] = (pw + w, pu + usd)
    return totals


def _get(url, timeout):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read().decode("utf-8")


def fetch_chunk(key, hs_code, start_ym, end_ym, opener=_get, sleep=time.sleep, timeout=60):
    params = {"serviceKey": key, "strtYymm": start_ym.replace("-", ""),
              "endYymm": end_ym.replace("-", ""), "hsSgn": hs_code}
    url = URL + "?" + urllib.parse.urlencode(params)
    last_err = None
    for attempt in range(1, MAX_TRIES + 1):
        try:
            return parse_items(opener(url, timeout))
        except CustomsError as e:
            # 인증키 오류 같은 응답은 다시 불러도 같으므로, 서버가 내용 없이 답한 경우만 다시 시도
            last_err = e
            if "XML 아님" not in str(e):
                raise CustomsError(redact(e, key)) from None
        except Exception as e:  # 시간 초과, 연결 끊김 등
            last_err = e
        if attempt < MAX_TRIES:
            sleep(WAIT_SEC)
    raise CustomsError(f"{hs_code} {start_ym}~{end_ym}: {MAX_TRIES}번 시도했지만 실패 "
                       f"({type(last_err).__name__}: {redact(last_err, key)})")


def fetch_months(key, hs_code, start_ym, end_ym, **kw):
    """기간을 12개월 단위로 나눠 불러 합친다."""
    out, cur = {}, start_ym
    while cur <= end_ym:
        chunk_end = min(ym_add(cur, 11), end_ym)
        out.update(fetch_chunk(key, hs_code, cur, chunk_end, **kw))
        cur = ym_add(chunk_end, 1)
    return out
