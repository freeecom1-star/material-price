"""설정 파일(config/*.json) 검사. 틀린 곳을 한국어로 알려 준다.

사용: python scripts/validate_config.py
"""
import re
import sys

from common import load_config

FORMS = ("casting", "bar", "plate")


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def validate(cfg):
    errors = []
    elements = cfg.get("elements")
    materials = cfg.get("materials")
    defaults = cfg.get("defaults")

    ids = set()
    if not isinstance(elements, list) or not elements:
        errors.append("elements.json: 원소 목록이 비어 있거나 목록 형식이 아닙니다")
        elements = []
    for i, e in enumerate(elements):
        where = f"elements.json {i + 1}번째({e.get('id', '?') if isinstance(e, dict) else '?'})"
        if not isinstance(e, dict):
            errors.append(f"{where}: 형식이 틀렸습니다")
            continue
        for f in ("id", "name_ko", "hs_code", "product_ko"):
            if not isinstance(e.get(f), str) or not e.get(f):
                errors.append(f"{where}: {f} 값이 없습니다")
        if isinstance(e.get("hs_code"), str) and not re.fullmatch(r"\d{6}", e["hs_code"]):
            errors.append(f"{where}: hs_code는 점 없는 6자리 숫자여야 합니다")
        if not _num(e.get("content")) or not (0 < e["content"] <= 1):
            errors.append(f"{where}: content(함량)는 0보다 크고 1 이하인 숫자여야 합니다")
        if not _num(e.get("min_weight_kg")) or e["min_weight_kg"] < 0:
            errors.append(f"{where}: min_weight_kg는 0 이상 숫자여야 합니다")
        if e.get("id") in ids:
            errors.append(f"{where}: id가 겹칩니다")
        ids.add(e.get("id"))

    if not isinstance(materials, list) or not materials:
        errors.append("materials.json: 재질 목록이 비어 있거나 목록 형식이 아닙니다")
        materials = []
    mids = set()
    for i, m in enumerate(materials):
        where = f"materials.json {i + 1}번째({m.get('id', '?') if isinstance(m, dict) else '?'})"
        if not isinstance(m, dict):
            errors.append(f"{where}: 형식이 틀렸습니다")
            continue
        for f in ("id", "group_ko", "balance"):
            if not isinstance(m.get(f), str) or not m.get(f):
                errors.append(f"{where}: {f} 값이 없습니다")
        if m.get("id") in mids:
            errors.append(f"{where}: id가 겹칩니다")
        mids.add(m.get("id"))
        bal = m.get("balance")
        if bal and bal not in ids:
            errors.append(f"{where}: 잔부 원소 '{bal}'가 elements.json에 없습니다")
        forms = m.get("forms")
        if not isinstance(forms, dict) or not forms:
            errors.append(f"{where}: forms가 없습니다")
            continue
        for fk, fd in forms.items():
            fw = f"{where} {fk}"
            if fk not in FORMS:
                errors.append(f"{fw}: 형상은 casting/bar/plate 중 하나여야 합니다")
            if not isinstance(fd, dict):
                errors.append(f"{fw}: 형식이 틀렸습니다")
                continue
            if not isinstance(fd.get("astm"), str) or not fd.get("astm"):
                errors.append(f"{fw}: astm 값이 없습니다")
            comp = fd.get("composition")
            if not isinstance(comp, dict):
                errors.append(f"{fw}: composition이 없습니다")
                comp = {}
            for el, pct in comp.items():
                if el not in ids:
                    errors.append(f"{fw}: 원소 '{el}'가 elements.json에 없습니다")
                if el == bal:
                    errors.append(f"{fw}: 잔부 원소 '{el}'는 composition에 넣지 않습니다")
                if not _num(pct) or pct < 0:
                    errors.append(f"{fw}: {el} 함량은 0 이상 숫자여야 합니다")
            other = fd.get("other_pct")
            if not _num(other) or other < 0:
                errors.append(f"{fw}: other_pct는 0 이상 숫자여야 합니다")
                other = 0
            total = sum(p for p in comp.values() if _num(p)) + other
            if total >= 100:
                errors.append(f"{fw}: 지정 원소 합 + 기타({total:g}%)가 100 이상이라 잔부가 남지 않습니다")

    if not isinstance(defaults, dict):
        errors.append("defaults.json: 형식이 틀렸습니다")
    else:
        t = defaults.get("threshold_pct")
        if not _num(t) or not (1 <= t <= 50):
            errors.append("defaults.json: threshold_pct는 1~50 사이 숫자여야 합니다")
        p = defaults.get("premium_pct")
        if not isinstance(p, dict):
            errors.append("defaults.json: premium_pct가 없습니다")
        else:
            for fk in FORMS:
                v = p.get(fk)
                if not _num(v) or not (0 <= v <= 300):
                    errors.append(f"defaults.json: premium_pct.{fk}는 0~300 사이 숫자여야 합니다")
        hs = defaults.get("history_start", "auto")
        if hs != "auto" and not (isinstance(hs, str) and re.fullmatch(r"\d{4}-\d{2}", hs)):
            errors.append("defaults.json: history_start는 'auto' 또는 'YYYY-MM' 형식이어야 합니다")
    return errors


def main():
    errors = validate(load_config())
    if errors:
        print("설정 파일 오류:")
        for e in errors:
            print(" -", e)
        return 1
    print("설정 파일 검사 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
