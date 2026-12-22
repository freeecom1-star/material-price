"""assets/calc.js와 같은 계산을 Python으로 옮긴 것. 테스트에서 두 결과가 같은지 확인한다."""


def build_index(prices, fx):
    return {
        "price": {(r["element"], r["ym"]): r["element_usd_per_kg"] for r in prices},
        "fx": {r["ym"]: r["krw_per_usd"] for r in fx},
    }


def element_price(idx, el, ym, unit):
    usd = idx["price"].get((el, ym))
    if usd is None:
        return None, "no_data"
    if unit == "usd":
        return usd, None
    fx = idx["fx"].get(ym)
    if fx is None:
        return None, "no_fx"
    return usd * fx, None


def balance_pct(form):
    return 100 - sum(form["composition"].values()) - form["other_pct"]


def material_cost(material, form_key, ym, unit, premium_pct, idx):
    form = material["forms"][form_key]
    parts = [{"element": el, "pct": pct, "balance": False} for el, pct in form["composition"].items()]
    parts.append({"element": material["balance"], "pct": balance_pct(form), "balance": True})
    missing, no_fx = [], False
    for p in parts:
        value, reason = element_price(idx, p["element"], ym, unit)
        p["price"] = value
        if reason == "no_data":
            missing.append(p["element"])
        elif reason == "no_fx":
            no_fx = True
    res = {"material": material["id"], "form": form_key, "astm": form["astm"], "ym": ym,
           "unit": unit, "parts": parts, "other_pct": form["other_pct"], "premium_pct": premium_pct}
    if missing:
        res.update(ok=False, reason="no_data", missing=missing)
        return res
    if no_fx:
        res.update(ok=False, reason="no_fx", missing=[])
        return res
    raw = 0.0
    for p in parts:
        p["contrib"] = p["pct"] / 100 * p["price"]
        raw += p["contrib"]
    for p in parts:
        p["share"] = p["contrib"] / raw * 100 if raw > 0 else 0
    premium_amt = raw * premium_pct / 100
    res.update(ok=True, reason=None, missing=[], raw=raw, premium_amt=premium_amt, estimate=raw + premium_amt)
    return res


def pct_change(cur, prev):
    if cur is None or prev is None or prev == 0:
        return None
    return (cur - prev) / prev * 100
