/*
 * 추정 단가 계산식 (이 파일 한 곳에만 둔다).
 * 같은 계산을 scripts/calc.py로도 만들어, 테스트에서 결과가 같은지 확인한다.
 * 브라우저에서는 window.MPCalc, Node에서는 require()로 쓴다.
 */
(function (root) {
  "use strict";

  function ymAdd(ym, months) {
    var y = parseInt(ym.slice(0, 4), 10), m = parseInt(ym.slice(5, 7), 10);
    var idx = y * 12 + (m - 1) + months;
    var yy = Math.floor(idx / 12), mm = (idx % 12) + 1;
    return String(yy).padStart(4, "0") + "-" + String(mm).padStart(2, "0");
  }

  // prices: data/element_prices.json 행 목록, fx: data/fx_monthly.json 행 목록
  function buildIndex(prices, fx) {
    var p = {}, f = {}, w = {};
    (prices || []).forEach(function (r) {
      p[r.element + "|" + r.ym] = r.element_usd_per_kg;
      w[r.element + "|" + r.ym] = r;
    });
    (fx || []).forEach(function (r) { f[r.ym] = r.krw_per_usd; });
    return { price: p, fx: f, row: w };
  }

  // 원소 kg당 가격. unit: "krw" 또는 "usd"
  // 반환 {value, reason}: reason은 null, "no_data"(자료 없음), "no_fx"(환율 자료 없음)
  function elementPrice(idx, el, ym, unit) {
    var usd = idx.price[el + "|" + ym];
    if (usd === undefined || usd === null) return { value: null, reason: "no_data" };
    if (unit === "usd") return { value: usd, reason: null };
    var fx = idx.fx[ym];
    if (fx === undefined || fx === null) return { value: null, reason: "no_fx" };
    return { value: usd * fx, reason: null };
  }

  function balancePct(form) {
    var s = 0;
    Object.keys(form.composition).forEach(function (k) { s += form.composition[k]; });
    return 100 - s - form.other_pct;
  }

  // 재질 한 형상의 추정 단가
  function materialCost(material, formKey, ym, unit, premiumPct, idx) {
    var form = material.forms[formKey];
    var parts = Object.keys(form.composition).map(function (el) {
      return { element: el, pct: form.composition[el], balance: false };
    });
    parts.push({ element: material.balance, pct: balancePct(form), balance: true });

    var missing = [], noFx = false;
    parts.forEach(function (p) {
      var r = elementPrice(idx, p.element, ym, unit);
      p.price = r.value;
      if (r.reason === "no_data") missing.push(p.element);
      if (r.reason === "no_fx") noFx = true;
    });
    var base = {
      material: material.id, form: formKey, astm: form.astm, ym: ym, unit: unit,
      parts: parts, other_pct: form.other_pct, premium_pct: premiumPct
    };
    if (missing.length) { base.ok = false; base.reason = "no_data"; base.missing = missing; return base; }
    if (noFx) { base.ok = false; base.reason = "no_fx"; base.missing = []; return base; }

    var raw = 0;
    parts.forEach(function (p) { p.contrib = p.pct / 100 * p.price; raw += p.contrib; });
    parts.forEach(function (p) { p.share = raw > 0 ? p.contrib / raw * 100 : 0; });
    var premiumAmt = raw * premiumPct / 100;
    base.ok = true; base.reason = null; base.missing = [];
    base.raw = raw; base.premium_amt = premiumAmt; base.estimate = raw + premiumAmt;
    return base;
  }

  function pctChange(cur, prev) {
    if (cur === null || cur === undefined || prev === null || prev === undefined || prev === 0) return null;
    return (cur - prev) / prev * 100;
  }

  var api = {
    ymAdd: ymAdd, buildIndex: buildIndex, elementPrice: elementPrice,
    balancePct: balancePct, materialCost: materialCost, pctChange: pctChange
  };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.MPCalc = api;
})(typeof window !== "undefined" ? window : this);
