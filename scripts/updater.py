"""collect.py(매일)와 backfill.py(과거 채우기)가 함께 쓰는 갱신 절차.

실패해도 기존 자료는 지우지 않는다. 실패 사실과 시각은 data/status.json에 남긴다.
"""
from pathlib import Path

import customs_api
import ecos_api
from common import (CONFIG_DIR, DATA_DIR, iso_kst, latest_ym_of, load_config, load_json,
                    merge_element_rows, merge_fx, read_env, redact, save_json, write_bundle, ym_range)
from validate_config import validate

SOURCE_VERSIONS = {
    "customs": "관세청 품목별 국가별 수출입실적(GW) getNitemtradeList, 전 국가 합산",
    "fx": "한국은행 ECOS 731Y004/M/0000001/0000100 (원/미국달러 매매기준율 월평균)",
}


def run_update(start_ym, end_ym, element_ids=None, data_dir=None, config_dir=None,
               customs_fetch=None, fx_fetch=None, log=print):
    data_dir = Path(data_dir or DATA_DIR)
    config_dir = Path(config_dir or CONFIG_DIR)
    customs_fetch = customs_fetch or customs_api.fetch_months
    fx_fetch = fx_fetch or ecos_api.fetch_fx
    status_path = data_dir / "status.json"
    status = load_json(status_path, {}) or {}
    started = iso_kst()
    failures = []

    customs_key = read_env("DATA_GO_KR_KEY")
    ecos_key = read_env("ECOS_KEY") or "sample"

    def finish(ok, message, latest=None):
        status.update({
            "last_run_at": started,
            "last_result": "ok" if ok else "fail",
            "message": redact(message, customs_key, ecos_key if ecos_key != "sample" else None),
            "latest_ym": latest if latest else status.get("latest_ym"),
            "source_versions": dict(SOURCE_VERSIONS, ecos_key="sample" if ecos_key == "sample" else "own"),
        })
        if ok:
            status["last_success_at"] = started
        status.setdefault("last_success_at", None)
        save_json(status_path, status)
        try:
            write_bundle(data_dir, config_dir)
        except Exception as e:  # 묶음 파일은 로컬 확인용이라 실패해도 계속
            log(f"bundle.js 쓰기 실패: {e}")
        log(("완료: " if ok else "실패: ") + status["message"])
        return 0 if ok else 2

    try:
        cfg = load_config(config_dir)
        errors = validate(cfg)
    except Exception as e:
        return finish(False, f"설정 파일을 읽지 못했습니다: {e}")
    if errors:
        return finish(False, "설정 파일 오류: " + " / ".join(errors))
    if not customs_key:
        return finish(False, "DATA_GO_KR_KEY(공공데이터포털 인증키)가 없습니다")

    elements = [e for e in cfg["elements"] if not element_ids or e["id"] in element_ids]
    months = ym_range(start_ym, end_ym)
    prices = load_json(data_dir / "element_prices.json", []) or []
    fx_rows = load_json(data_dir / "fx_monthly.json", []) or []

    results = {}
    for i, el in enumerate(elements):
        try:
            log(f"관세청 {el['id']}({el['hs_code']}) {start_ym}~{end_ym} 받는 중")
            results[el["id"]] = customs_fetch(customs_key, el["hs_code"], start_ym, end_ym)
        except customs_api.CustomsConnectionError as e:
            # 서버에 닿지 않으면 나머지 원소도 같으므로 오래 기다리지 않고 멈춘다
            rest = [x["id"] for x in elements[i + 1:]]
            failures.append(f"관세청 서버에 연결되지 않음({redact(e, customs_key)})" +
                            (f"; {', '.join(rest)}는 시도하지 않음" if rest else ""))
            log(failures[-1])
            break
        except Exception as e:
            failures.append(f"{el['id']} 수집 실패({redact(e, customs_key)})")
            log(failures[-1])

    published = max((ym for t in results.values() for ym in t), default=None)
    for el in elements:
        if el["id"] not in results:
            continue
        prices, written = merge_element_rows(prices, el, results[el["id"]], months, published)
        if not written:
            failures.append(f"{el['id']} 응답의 수입중량이 모두 0이라 기존 값을 유지함")

    # 환율: 이번 범위 + 원소 값은 있는데 환율이 빠진 달
    have_fx = {r["ym"] for r in fx_rows}
    need = {r["ym"] for r in prices if r["imp_weight_kg"] > 0 and (r["ym"] in months or r["ym"] not in have_fx)}
    if need:
        try:
            log(f"ECOS 환율 {min(need)}~{max(need)} 받는 중 ({'샘플 키' if ecos_key == 'sample' else '발급 키'})")
            fx_rows = merge_fx(fx_rows, fx_fetch(ecos_key, min(need), max(need)))
        except Exception as e:
            failures.append(f"환율 수집 실패({redact(e, ecos_key if ecos_key != 'sample' else None)})")

    save_json(data_dir / "element_prices.json", prices)
    save_json(data_dir / "fx_monthly.json", fx_rows)
    latest = latest_ym_of(prices)
    if failures:
        return finish(False, "; ".join(failures), latest)
    return finish(True, f"정상 ({start_ym}~{end_ym}, 원소 {len(elements)}개)", latest)
