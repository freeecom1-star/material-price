"""수집 프로그램이 함께 쓰는 도구: 경로, 키 읽기, 달 계산, 파일 저장, 상태 기록."""
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
KST = timezone(timedelta(hours=9))


def now_kst():
    return datetime.now(KST)


def iso_kst(dt=None):
    return (dt or now_kst()).replace(microsecond=0).isoformat()


def read_env(name, default=None):
    """환경 변수를 먼저 보고, 없으면 프로젝트의 .env 파일에서 읽는다. 값은 출력하지 않는다."""
    value = os.environ.get(name)
    if value:
        return value.strip()
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith(name + "="):
                v = line.split("=", 1)[1].strip().strip('"').strip("'")
                if v:
                    return v
    return default


# ---- 달(YYYY-MM) 계산 ----

def ym_add(ym, months):
    y, m = int(ym[:4]), int(ym[5:7])
    idx = y * 12 + (m - 1) + months
    return f"{idx // 12:04d}-{idx % 12 + 1:02d}"


def ym_range(start, end):
    out, cur = [], start
    while cur <= end:
        out.append(cur)
        cur = ym_add(cur, 1)
    return out


def current_ym(dt=None):
    dt = dt or now_kst()
    return f"{dt.year:04d}-{dt.month:02d}"


def last_closed_ym(dt=None):
    """지난달. 관세청은 매달 15일경 지난달 자료를 올린다."""
    return ym_add(current_ym(dt), -1)


def history_start(defaults, dt=None):
    """그래프 '5년'이 5년 전 같은 달부터 이어지도록, 지난달에서 60개월 전부터 채운다."""
    hs = defaults.get("history_start", "auto")
    if hs and hs != "auto":
        return hs
    return ym_add(last_closed_ym(dt), -60)


# ---- 파일 ----

def load_json(path, default=None):
    path = Path(path)
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def load_config(config_dir=None):
    d = Path(config_dir or CONFIG_DIR)
    return {
        "elements": load_json(d / "elements.json"),
        "materials": load_json(d / "materials.json"),
        "defaults": load_json(d / "defaults.json"),
    }


# ---- 원소 월별 값 ----

def make_price_row(element, ym, weight_kg, usd):
    """월 합계(중량, 금액)로 원소 값 한 줄을 만든다. 최소중량 미달이면 단가는 null."""
    weight_kg = float(weight_kg)
    usd = float(usd)
    if weight_kg <= 0 or weight_kg < element["min_weight_kg"]:
        product = None
    else:
        product = usd / weight_kg
    return {
        "element": element["id"],
        "ym": ym,
        "imp_weight_kg": weight_kg,
        "imp_usd": usd,
        "product_usd_per_kg": product,
        "element_usd_per_kg": (product / element["content"]) if product is not None else None,
    }


def merge_element_rows(existing_rows, element, month_totals, months, published_through=None):
    """한 원소의 받은 값(months 범위)을 기존 자료에 덮어쓴다.

    month_totals: {ym: (weight_kg, usd)}. published_through(관세청이 공개한 마지막 달) 이하인데
    응답에 없는 달은 수입이 없던 달로 보고 중량 0으로 기록한다. 그보다 뒤의 달은 건드리지 않는다.
    범위 전체 수입중량이 0이면 비정상 응답으로 보고 덮어쓰지 않는다.
    반환: (새 rows, 덮어썼는지 여부)
    """
    total_weight = sum(w for w, _ in month_totals.values())
    if total_weight <= 0:
        return list(existing_rows), False
    if published_through is None:
        published_through = max(month_totals)
    keep = [r for r in existing_rows if not (r["element"] == element["id"] and r["ym"] in months)]
    for ym in months:
        if ym in month_totals:
            w, usd = month_totals[ym]
        elif ym <= published_through:
            w, usd = 0, 0  # 그 달에 수입 실적이 없음
        else:
            # 아직 공개되지 않은 달. 기존 값이 있으면 그대로 둔다.
            old = [r for r in existing_rows if r["element"] == element["id"] and r["ym"] == ym]
            keep.extend(old)
            continue
        keep.append(make_price_row(element, ym, w, usd))
    keep.sort(key=lambda r: (r["element"], r["ym"]))
    return keep, True


def merge_fx(existing, new_values):
    """new_values: {ym: krw_per_usd}. 같은 달은 새 값으로 덮어쓴다."""
    d = {r["ym"]: r["krw_per_usd"] for r in existing}
    d.update(new_values)
    return [{"ym": k, "krw_per_usd": d[k]} for k in sorted(d)]


def latest_ym_of(rows):
    """원소 값(단가가 있는 달) 가운데 가장 최근 달."""
    yms = [r["ym"] for r in rows if r.get("imp_weight_kg", 0) > 0]
    return max(yms) if yms else None


def write_bundle(data_dir=None, config_dir=None):
    """로컬에서 index.html을 파일로 열 때(file://) 쓰는 묶음 파일. 내용은 JSON 파일과 같다."""
    data_dir = Path(data_dir or DATA_DIR)
    cfg = load_config(config_dir)
    bundle = {
        "elements": cfg["elements"],
        "materials": cfg["materials"],
        "defaults": cfg["defaults"],
        "prices": load_json(data_dir / "element_prices.json", []),
        "fx": load_json(data_dir / "fx_monthly.json", []),
        "status": load_json(data_dir / "status.json", {}),
    }
    text = ("// 자동 생성 파일입니다. 고치지 마세요. (scripts/collect.py가 만듭니다)\n"
            "window.MP_BUNDLE = " + json.dumps(bundle, ensure_ascii=False) + ";\n")
    (data_dir / "bundle.js").write_text(text, encoding="utf-8", newline="\n")


def redact(text, *secrets):
    text = str(text)
    for s in secrets:
        if s:
            text = text.replace(s, "<KEY>")
    return text
