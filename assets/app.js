/* 원자재 단가 동향 웹 페이지. 계산식은 calc.js에 있고, 여기서는 화면만 그린다. */
(function () {
  "use strict";
  var C = window.MPCalc;

  var LS_UNIT = "mp.unit", LS_PERIOD = "mp.period", LS_SETTINGS = "mp.settings";
  var FORMS = ["casting", "bar", "plate"];
  var FORM_KO = { casting: "주조", bar: "봉재", plate: "판재" };
  var PERIODS = [["6m", 6, "6개월"], ["1y", 12, "1년"], ["3y", 36, "3년"], ["5y", 60, "5년"], ["all", null, "전체"]];
  var CONVERSION_NOTE = "크롬·몰리브덴·망간의 원소 kg당 가격은 페로알로이·정광의 수입 단가를 원소 함량으로 나눠 환산한 추정치이며, 그 안의 철 등 다른 성분 가치는 빼지 않는다(단순화).";
  var SOURCE_NOTE = "자료 출처: 관세청 수출입무역통계(공공데이터포털, 이용허락범위 제한 없음), 한국은행 ECOS";
  var NATURE_NOTE = "모든 원소재 값은 관세청 수출입무역통계의 월별 수입 단가(수입금액 ÷ 수입중량, CIF 기준, USD/kg)입니다. 거래소 시세가 아니며, 계약 시점 차이, 등급 혼합, 운임·보험료 포함 때문에 시장 시세와 다를 수 있습니다.";
  var NOT_MARKET = "참고용 추정치, 시장 시세 아님. 추정 단가는 원가나 견적이 아닙니다.";
  var STD_NOTE = "재질 성분은 API 610 11판(2010년, ISO 13709:2009와 같은 내용) 부속서 H 기준 재질의 계산용 대표값(규격 범위의 대략 중간값)이며, 규격값 자체가 아닙니다.";

  var S = {
    D: null, idx: null, months: [], latest: null,
    unit: "krw", period: "1y", stored: null,
    selMat: null, selForm: null, selYm: null, charts: {}
  };

  // ---------- 도움 함수 ----------
  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* 저장 불가 브라우저 */ } }
  function lsDel(k) { try { localStorage.removeItem(k); } catch (e) { /* */ } }
  function unitLabel(u) { return (u || S.unit) === "krw" ? "원/kg" : "USD/kg"; }
  function fmtNum(v, digits) {
    return v.toLocaleString("ko-KR", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  }
  function fmtVal(v, unit) {
    if (v === null || v === undefined || isNaN(v)) return "–";
    return (unit || S.unit) === "krw" ? fmtNum(v, 0) : fmtNum(v, 2);
  }
  function fmtValU(v, unit) { return v === null || v === undefined ? "–" : fmtVal(v, unit) + " " + unitLabel(unit); }
  function fmtPct(p) {
    if (p === null || p === undefined || isNaN(p)) return "–";
    var s = Math.abs(p).toFixed(1);
    return (p > 0 ? "+" : p < 0 ? "−" : "") + s + "%";
  }
  function chgSpan(p) {
    var cls = p > 0 ? "up" : p < 0 ? "down" : "";
    return '<span class="chg ' + cls + '">' + fmtPct(p) + "</span>";
  }
  function flagged(p) { return p !== null && p !== undefined && Math.abs(p) > threshold(); }
  function badge(p) {
    if (!flagged(p)) return "";
    return p > 0 ? '<span class="badge up">▲ ' + fmtPct(p) + "</span>" : '<span class="badge down">▼ ' + fmtPct(p) + "</span>";
  }
  function fmtDateTime(iso, short) {
    if (!iso) return "–";
    var d = new Date(iso);
    if (isNaN(d)) return iso;
    // 한국 시간으로 표시
    var k = new Date(d.getTime() + (9 * 60 + d.getTimezoneOffset()) * 60000);
    var p2 = function (n) { return String(n).padStart(2, "0"); };
    var md = p2(k.getMonth() + 1) + "-" + p2(k.getDate()) + " " + p2(k.getHours()) + ":" + p2(k.getMinutes());
    return short ? md : k.getFullYear() + "-" + md;
  }
  function todayStamp() {
    var d = new Date(), p2 = function (n) { return String(n).padStart(2, "0"); };
    return d.getFullYear() + p2(d.getMonth() + 1) + p2(d.getDate());
  }
  function ymRange(a, b) { var out = []; for (var c = a; c <= b; c = C.ymAdd(c, 1)) out.push(c); return out; }

  // ---------- 설정 ----------
  function defaults() { return S.D.defaults; }
  function threshold() { return S.stored && S.stored.threshold_pct !== undefined ? S.stored.threshold_pct : defaults().threshold_pct; }
  function premium(form) {
    if (S.stored && S.stored.premium_pct && S.stored.premium_pct[form] !== undefined) return S.stored.premium_pct[form];
    return defaults().premium_pct[form];
  }
  function thresholdChanged() { return threshold() !== defaults().threshold_pct; }
  function premiumChanged() { return FORMS.some(function (f) { return premium(f) !== defaults().premium_pct[f]; }); }
  function premiumText() {
    if (FORMS.every(function (f) { return premium(f) === 0; })) return "할증 미설정(0%)";
    return "할증 " + FORMS.map(function (f) { return FORM_KO[f] + " " + premium(f) + "%"; }).join(" · ");
  }

  // ---------- 자료 ----------
  function elementById(id) { return S.D.elements.filter(function (e) { return e.id === id; })[0]; }
  function materialById(id) { return S.D.materials.filter(function (m) { return m.id === id; })[0]; }
  function priceRow(el, ym) { return S.idx.row[el + "|" + ym]; }

  function windowMonths() {
    var p = PERIODS.filter(function (x) { return x[0] === S.period; })[0];
    if (!p || p[1] === null) return S.months.slice();
    var start = C.ymAdd(S.latest, -p[1]);
    if (start < S.months[0]) start = S.months[0];
    return ymRange(start, S.latest);
  }

  function gapReason(el, ym, reason, short) {
    if (reason === "no_fx") return "환율 자료 없음으로 원화 계산 불가";
    var r = priceRow(el, ym);
    var w = r ? r.imp_weight_kg : 0;
    return "이 달은 수입량이 적어 표시하지 않음" + (short ? "" : " (수입중량 " + fmtNum(w / 1000, 1) + "톤)");
  }

  function elementChange(el, ym) {
    var cur = C.elementPrice(S.idx, el, ym, S.unit).value;
    var prev = C.elementPrice(S.idx, el, C.ymAdd(ym, -1), S.unit).value;
    var yago = C.elementPrice(S.idx, el, C.ymAdd(ym, -12), S.unit).value;
    return { cur: cur, mom: C.pctChange(cur, prev), yoy: C.pctChange(cur, yago) };
  }

  function matCost(mat, form, ym, unit) { return C.materialCost(mat, form, ym, unit || S.unit, premium(form), S.idx); }
  function matChange(mat, form, ym) {
    var a = matCost(mat, form, ym), b = matCost(mat, form, C.ymAdd(ym, -1));
    return { res: a, mom: a.ok && b.ok ? C.pctChange(a.estimate, b.estimate) : null };
  }
  function allCombos() {
    var out = [];
    S.D.materials.forEach(function (m) { FORMS.forEach(function (f) { if (m.forms[f]) out.push([m, f]); }); });
    return out;
  }
  function cannotText(res) {
    if (res.reason === "no_data") return res.missing.join("·") + " " + res.ym + " 자료 없음으로 계산할 수 없습니다";
    if (res.reason === "no_fx") return res.ym + " 환율 자료 없음으로 원화 계산 불가 (USD/kg로 바꾸면 계산됩니다)";
    return "계산할 수 없습니다";
  }
  function cannotShort(res) {
    if (res.reason === "no_data") return res.missing.join("·") + " 자료 없음";
    if (res.reason === "no_fx") return "환율 자료 없음";
    return "";
  }

  // ---------- 그래프 ----------
  function destroyChart(id) { if (S.charts[id]) { S.charts[id].destroy(); delete S.charts[id]; } }

  // points: [{value, gap(문구 또는 null), extra:[줄...]}]
  function drawLine(canvasId, labels, points, opt) {
    destroyChart(canvasId);
    if (!window.Chart) return;
    var mini = opt && opt.mini;
    var vals = points.map(function (p) { return p.value; });
    var gapY = points.map(function (p, i) {
      if (p.value !== null) return null;
      for (var d = 1; d < points.length; d++) {
        if (i - d >= 0 && vals[i - d] !== null) return vals[i - d];
        if (i + d < points.length && vals[i + d] !== null) return vals[i + d];
      }
      return 0;
    });
    var accent = "#0e7c86";
    S.charts[canvasId] = new Chart($(canvasId), {
      type: "line",
      data: {
        labels: labels,
        datasets: [
          { data: vals, borderColor: accent, backgroundColor: "rgba(14,124,134,.08)", fill: !mini, borderWidth: mini ? 1.6 : 2,
            pointRadius: mini ? 0 : (labels.length > 40 ? 0 : 2), pointHoverRadius: 4, spanGaps: false, tension: 0.15 },
          { data: gapY, showLine: false, pointStyle: "crossRot", pointRadius: mini ? 3 : 6, pointHoverRadius: mini ? 4 : 7,
            borderColor: "#9aa3ad", borderWidth: 2, backgroundColor: "#9aa3ad" }
        ]
      },
      options: {
        responsive: true, maintainAspectRatio: false, animation: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: { display: false },
          tooltip: {
            filter: function (item) { return item.raw !== null && item.raw !== undefined; },
            callbacks: {
              label: function (ctx) {
                var p = points[ctx.dataIndex];
                if (ctx.datasetIndex === 1) return p.gap || "자료 없음";
                return fmtValU(p.value);
              },
              afterBody: function (items) {
                if (!items.length) return [];
                var p = points[items[0].dataIndex];
                return p.value !== null && p.extra ? p.extra : [];
              }
            }
          }
        },
        scales: {
          x: { display: !mini, ticks: { maxTicksLimit: 8, autoSkip: true }, grid: { display: false } },
          y: { display: !mini, ticks: { maxTicksLimit: 6, callback: function (v) { return fmtVal(v); } }, grace: "5%" }
        }
      }
    });
  }

  function elementPoints(el, months, short) {
    return months.map(function (ym) {
      var r = C.elementPrice(S.idx, el, ym, S.unit);
      var row = priceRow(el, ym), fx = S.idx.fx[ym];
      return {
        value: r.value,
        gap: r.value === null ? gapReason(el, ym, r.reason, short) : null,
        extra: row ? ["수입중량 " + fmtNum(row.imp_weight_kg / 1000, 1) + "톤",
          "환율 " + (fx ? fmtNum(fx, 2) + " 원/USD" : "자료 없음")] : []
      };
    });
  }

  // ---------- 머리글 (S0) ----------
  function renderHeader() {
    var st = S.D.status || {};
    $("meta").textContent = "기준월 " + (S.latest || "–") + " · 마지막 확인 " + fmtDateTime(st.last_success_at);
    var bands = [];
    if (st.last_result === "fail") {
      bands.push('<p class="band warn">' + esc(fmtDateTime(st.last_run_at, true)) + " 수집 실패, " +
        (st.last_success_at ? esc(fmtDateTime(st.last_success_at, true)) + " 자료를 보여 주는 중" : "아직 성공한 수집이 없습니다") + "</p>");
    }
    if (!st.last_success_at || (Date.now() - new Date(st.last_success_at).getTime()) > 3 * 24 * 3600 * 1000) {
      bands.push('<p class="band danger">자료 갱신이 멈췄습니다. 관리자에게 알려 주세요</p>');
    }
    $("bands").innerHTML = bands.join("");

    var elFlag = S.D.elements.filter(function (e) { return flagged(elementChange(e.id, S.latest).mom); });
    var matFlag = allCombos().filter(function (c) { return flagged(matChange(c[0], c[1], S.latest).mom); });
    var html = "이번 기준월 큰 변동(±" + threshold() + "% 초과, " + unitLabel() + " 기준): ";
    if (!elFlag.length && !matFlag.length) html += "없음";
    else {
      html += elFlag.length ? '<button type="button" class="link" id="jumpEl">원소 ' + elFlag.length + "개</button>" : "원소 0개";
      html += ", ";
      html += matFlag.length ? '<button type="button" class="link" id="jumpMat">재질 ' + matFlag.length + "개</button>" : "재질 0개";
    }
    $("summary").innerHTML = html;
    if ($("jumpEl")) $("jumpEl").onclick = function () {
      showTab("elements");
      var card = document.querySelector('.card[data-el="' + elFlag[0].id + '"]');
      flash(card);
    };
    if ($("jumpMat")) $("jumpMat").onclick = function () {
      S.selYm = S.latest; S.selMat = matFlag[0][0].id; S.selForm = matFlag[0][1];
      showTab("materials");
      renderMaterials();
      $("allTable").open = true;
      flash(document.querySelector("#allTableBody tr.flagged"));
    };

    $("settingsLine").textContent = "변동 기준 " + threshold() + "% (" + (thresholdChanged() ? "사용자 변경" : "기본값") + ") · " +
      premiumText() + (premiumChanged() ? " (사용자 변경)" : "");
    document.querySelectorAll(".unit-toggle button").forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.dataset.unit === S.unit));
    });
  }

  function flash(el) {
    if (!el) return;
    el.scrollIntoView({ behavior: "smooth", block: "center" });
    el.classList.remove("flash"); void el.offsetWidth; el.classList.add("flash");
  }

  function renderPeriodButtons() {
    document.querySelectorAll(".period").forEach(function (box) {
      box.innerHTML = PERIODS.map(function (p) {
        return '<button type="button" data-period="' + p[0] + '" aria-pressed="' + (p[0] === S.period) + '">' + p[2] + "</button>";
      }).join("");
    });
  }

  // ---------- S1 원소재 ----------
  function renderElements() {
    var months = windowMonths();
    var html = S.D.elements.map(function (e) {
      var ch = elementChange(e.id, S.latest);
      var hasAny = S.months.some(function (ym) { return C.elementPrice(S.idx, e.id, ym, "usd").value !== null; });
      var valueHtml;
      if (!hasAny) valueHtml = '<div class="card-value">자료 없음</div>';
      else if (ch.cur === null) valueHtml = '<div class="card-value">–</div><div class="card-chg">' + esc(S.latest + " " + gapReason(e.id, S.latest, C.elementPrice(S.idx, e.id, S.latest, S.unit).reason)) + "</div>";
      else valueHtml = '<div class="card-value num">' + fmtVal(ch.cur) + " <small>" + unitLabel() + "</small></div>";
      return '<button type="button" class="card" data-el="' + e.id + '">' +
        '<div class="card-head"><span class="card-name">' + esc(e.name_ko) + " " + e.id + "</span>" + badge(ch.mom) + "</div>" +
        '<div class="card-sub">' + esc(e.product_ko) + " · HS " + esc(e.hs_code) + "</div>" + valueHtml +
        '<div class="card-chg">직전 달 대비 ' + chgSpan(ch.mom) + " · 1년 전 대비 " + chgSpan(ch.yoy) + "</div>" +
        '<div class="chart-wrap"><canvas id="mini-' + e.id + '"></canvas></div></button>';
    }).join("");
    $("cards").innerHTML = html;
    S.D.elements.forEach(function (e) { drawLine("mini-" + e.id, months, elementPoints(e.id, months, true), { mini: true }); });
    document.querySelectorAll(".card").forEach(function (c) { c.onclick = function () { openElement(c.dataset.el); }; });

    $("howtoElements").innerHTML = '<div class="table-scroll"><table><thead><tr><th>원소</th><th>대표 품목</th><th>HS 코드</th><th class="r">원소 함량 가정</th><th>원소 kg당 가격</th><th class="r">최소 수입중량</th></tr></thead><tbody>' +
      S.D.elements.map(function (e) {
        return "<tr><td>" + esc(e.name_ko) + " " + e.id + "</td><td>" + esc(e.product_ko) + "</td><td>" + esc(e.hs_code.slice(0, 4) + "." + e.hs_code.slice(4)) +
          '</td><td class="r">' + fmtNum(e.content * 100, 0) + "%</td><td>" + (e.content === 1 ? "수입 단가 그대로" : "수입 단가 ÷ " + e.content.toFixed(2)) +
          '</td><td class="r">' + fmtNum(e.min_weight_kg, 0) + " kg</td></tr>";
      }).join("") + "</tbody></table></div>" +
      '<p class="note">' + esc(CONVERSION_NOTE) + "</p>" +
      '<p class="note">수입 단가 = 모든 나라에서 들여온 수입금액 합 ÷ 수입중량 합 (CIF, USD/kg). 원화 값 = USD/kg × 그 달 월평균 원/달러 환율. 수입중량이 최소 수입중량보다 작은 달은 단가가 튀지 않도록 표시하지 않습니다(그래프의 × 표시).</p>';
  }

  function openElement(id) {
    var e = elementById(id), months = windowMonths();
    $("dlgTitle").textContent = e.name_ko + " " + e.id + " (" + unitLabel() + ")";
    $("dlgSub").textContent = e.product_ko + " · HS " + e.hs_code.slice(0, 4) + "." + e.hs_code.slice(4) +
      (e.content === 1 ? "" : " · 함량 " + fmtNum(e.content * 100, 0) + "%로 환산");
    var dlg = $("elDialog");
    if (dlg.showModal) dlg.showModal(); else dlg.setAttribute("open", "");
    drawLine("dlgChart", months, elementPoints(id, months), {});
    $("dlgTable").innerHTML = "<table><thead><tr><th>기준월</th><th class=\"r\">단가 (" + unitLabel() + ")</th><th class=\"r\">수입중량 (톤)</th><th class=\"r\">환율 (원/USD)</th></tr></thead><tbody>" +
      months.slice().reverse().map(function (ym) {
        var r = C.elementPrice(S.idx, id, ym, S.unit), row = priceRow(id, ym), fx = S.idx.fx[ym];
        return "<tr><td>" + ym + '</td><td class="r num">' + (r.value === null ? '<span class="muted">' + esc(gapReason(id, ym, r.reason)) + "</span>" : fmtVal(r.value)) +
          '</td><td class="r num">' + (row ? fmtNum(row.imp_weight_kg / 1000, 1) : "–") + '</td><td class="r num">' + (fx ? fmtNum(fx, 2) : "–") + "</td></tr>";
      }).join("") + "</tbody></table>";
  }

  // ---------- S2 재질 ----------
  function renderMaterials() {
    var mats = S.D.materials;
    if (!S.selMat || !materialById(S.selMat)) S.selMat = mats[0].id;
    var mat = materialById(S.selMat);
    if (!S.selForm || !mat.forms[S.selForm]) S.selForm = FORMS.filter(function (f) { return mat.forms[f]; })[0];
    if (!S.selYm || S.months.indexOf(S.selYm) < 0) S.selYm = S.latest;
    var ym = S.selYm;

    $("groupList").innerHTML = mats.map(function (m) {
      var fs = FORMS.filter(function (f) { return m.forms[f]; });
      var moms = fs.map(function (f) { return matChange(m, f, ym).mom; });
      var labels = moms.map(function (p) { return flagged(p) ? fmtPct(p) : ""; });
      var same = labels.every(function (l) { return l === labels[0]; });
      var bs = same ? badge(moms[0]) : fs.map(function (f, i) {
        return flagged(moms[i]) ? badge(moms[i]).replace("</span>", " " + FORM_KO[f] + "</span>") : "";
      }).join("");
      return '<button type="button" data-mat="' + m.id + '" aria-pressed="' + (m.id === S.selMat) + '"><span>' + esc(m.group_ko) + '</span><span class="badges">' + bs + "</span></button>";
    }).join("");
    document.querySelectorAll("#groupList button").forEach(function (b) {
      b.onclick = function () { S.selMat = b.dataset.mat; S.selForm = null; renderMaterials(); };
    });

    $("formButtons").innerHTML = FORMS.map(function (f) {
      var has = !!mat.forms[f], b = has ? badge(matChange(mat, f, ym).mom) : "";
      return '<button type="button" data-form="' + f + '" ' + (has ? "" : "disabled title=\"이 재질에는 " + FORM_KO[f] + " 규격이 없습니다\"") +
        ' aria-pressed="' + (f === S.selForm) + '">' + FORM_KO[f] + b + "</button>";
    }).join("");
    document.querySelectorAll("#formButtons button").forEach(function (b) {
      b.onclick = function () { if (!b.disabled) { S.selForm = b.dataset.form; renderMaterials(); } };
    });

    $("ymSelect").innerHTML = S.months.slice().reverse().map(function (m) {
      return '<option value="' + m + '"' + (m === ym ? " selected" : "") + ">" + m + (m === S.latest ? " (최신)" : "") + "</option>";
    }).join("");

    // 결과
    var ch = matChange(mat, S.selForm, ym), res = ch.res, form = mat.forms[S.selForm];
    var pp = premium(S.selForm);
    var head = '<div class="result-card"><div class="result-head"><p class="result-astm">' + esc(form.astm) + '</p><span class="muted">' +
      esc(mat.group_ko) + " · " + FORM_KO[S.selForm] + " · 기준월 " + ym + "</span></div>";
    var body;
    var partRows = function (withMoney) {
      return res.parts.map(function (p) {
        var e = elementById(p.element);
        return "<tr><td>" + esc(e ? e.name_ko : p.element) + " " + p.element + (p.balance ? ' <span class="muted">(잔부)</span>' : "") +
          '</td><td class="r num">' + fmtNum(p.pct, 2) + '</td><td class="r num">' + (p.price === null ? '<span class="muted">자료 없음</span>' : fmtVal(p.price)) +
          '</td><td class="r num">' + (withMoney ? fmtVal(p.contrib) : "–") + '</td><td class="r num">' + (withMoney ? fmtNum(p.share, 1) + "%" : "–") + "</td></tr>";
      }).join("") + (res.other_pct > 0 ? '<tr><td>기타 원소 <span class="muted">(가격 미반영)</span></td><td class="r num">' + fmtNum(res.other_pct, 2) +
        '</td><td class="r">–</td><td class="r">–</td><td class="r">–</td></tr>' : "");
    };
    var thead = '<div class="table-scroll"><table><thead><tr><th>원소</th><th class="r">함량 (%)</th><th class="r">원소 kg당 가격 (' + unitLabel() +
      ')</th><th class="r">기여 금액 (' + unitLabel() + ')</th><th class="r">기여 비율</th></tr></thead><tbody>';
    var premLabel = pp === 0 ? '0% <span class="premium-unset">(할증 미설정)</span>' : fmtNum(pp, 1) + "%";
    if (res.ok) {
      body = '<p class="result-price num">' + fmtVal(res.estimate) + " <small>" + unitLabel() + "</small></p>" +
        "<div>직전 달 대비 " + chgSpan(ch.mom) + " " + badge(ch.mom) + "</div>" +
        '<h3 style="margin:16px 0 6px;font-size:1rem">계산 근거</h3>' + thead + partRows(true) +
        '<tr class="sum"><td colspan="3">원소재비</td><td class="r num">' + fmtVal(res.raw) + '</td><td class="r">100.0%</td></tr>' +
        '<tr><td colspan="3">할증률</td><td class="r">' + premLabel + "</td><td></td></tr>" +
        '<tr><td colspan="3">할증액</td><td class="r num">' + fmtVal(res.premium_amt) + "</td><td></td></tr>" +
        '<tr class="total"><td colspan="3">추정 단가 = 원소재비 × (1 + 할증률)</td><td class="r num">' + fmtVal(res.estimate) + "</td><td></td></tr>" +
        "</tbody></table></div>";
    } else {
      body = '<p class="cannot">' + esc(cannotText(res)) + "</p>" + thead + partRows(false) + "</tbody></table></div>" +
        '<p class="note">할증률 ' + premLabel + "</p>";
    }
    body += '<p class="note">' + esc(CONVERSION_NOTE) + "</p>" +
      '<p class="note">' + esc(STD_NOTE) + (mat.note ? " (" + esc(mat.note) + ")" : "") + " 기타 원소(C·Si·N·W 등)는 가격에 넣지 않습니다. 표의 숫자는 반올림해 보여 주므로 끝자리가 1 정도 다를 수 있습니다.</p>" +
      '<p class="note">' + esc(NOT_MARKET) + "</p></div>";
    $("matResult").innerHTML = head + body;

    // 추이
    var months = windowMonths();
    $("matChartTitle").textContent = "추정 단가 추이 · " + form.astm + " (" + unitLabel() + ")";
    drawLine("matChart", months, months.map(function (m) {
      var r = matCost(mat, S.selForm, m);
      return { value: r.ok ? r.estimate : null, gap: r.ok ? null : cannotShort(r) + "으로 계산 불가",
        extra: r.ok ? ["원소재비 " + fmtValU(r.raw), "할증률 " + pp + "%"] : [] };
    }), {});

    // 전 재질 표
    $("allTableBody").innerHTML = '<p class="note">기준월 ' + ym + " · " + unitLabel() + " · " + esc(premiumText()) + " · 줄을 누르면 위에서 자세히 봅니다</p>" +
      '<div class="table-scroll"><table><thead><tr><th>재질군</th><th>형상</th><th>ASTM</th><th class="r">원소재비</th><th class="r">할증률</th><th class="r">추정 단가 (' + unitLabel() + ')</th><th class="r">직전 달 대비</th></tr></thead><tbody>' +
      allCombos().map(function (c) {
        var x = matChange(c[0], c[1], ym), r = x.res;
        var cls = ["clickable"]; if (flagged(x.mom)) cls.push("flagged"); if (c[0].id === S.selMat && c[1] === S.selForm) cls.push("selected");
        return '<tr class="' + cls.join(" ") + '" data-mat="' + c[0].id + '" data-form="' + c[1] + '"><td>' + esc(c[0].group_ko) + '</td><td class="nw">' + FORM_KO[c[1]] + "</td><td>" + esc(c[0].forms[c[1]].astm) +
          '</td><td class="r num">' + (r.ok ? fmtVal(r.raw) : "–") + '</td><td class="r">' + premium(c[1]) + '%</td><td class="r num">' + (r.ok ? fmtVal(r.estimate) : '<span class="muted">' + esc(cannotShort(r)) + "</span>") +
          '</td><td class="r">' + chgSpan(x.mom) + " " + badge(x.mom) + "</td></tr>";
      }).join("") + "</tbody></table></div>";
    document.querySelectorAll("#allTableBody tr.clickable").forEach(function (tr) {
      tr.onclick = function () {
        S.selMat = tr.dataset.mat; S.selForm = tr.dataset.form; renderMaterials();
        $("matResult").scrollIntoView({ behavior: "smooth", block: "start" });
      };
    });
  }

  // ---------- S3 설정 ----------
  var FIELDS = [
    { id: "inThreshold", err: "errThreshold", min: 1, max: 50, msg: "1~50 사이 숫자를 넣어 주세요 (소수 한 자리까지)" },
    { id: "inCasting", err: "errCasting", form: "casting", min: 0, max: 300, msg: "0~300 사이 숫자를 넣어 주세요 (소수 한 자리까지)" },
    { id: "inBar", err: "errBar", form: "bar", min: 0, max: 300, msg: "0~300 사이 숫자를 넣어 주세요 (소수 한 자리까지)" },
    { id: "inPlate", err: "errPlate", form: "plate", min: 0, max: 300, msg: "0~300 사이 숫자를 넣어 주세요 (소수 한 자리까지)" }
  ];
  function parseField(f) {
    var s = $(f.id).value.trim();
    if (!/^\d+(\.\d)?$/.test(s)) return null;
    var v = parseFloat(s);
    return v >= f.min && v <= f.max ? v : null;
  }
  function validateForm() {
    var ok = true;
    FIELDS.forEach(function (f) {
      var v = parseField(f);
      $(f.err).textContent = v === null ? f.msg : "";
      $(f.id).classList.toggle("invalid", v === null);
      $(f.id).setAttribute("aria-invalid", String(v === null));
      if (v === null) ok = false;
    });
    $("saveBtn").disabled = !ok;
    return ok;
  }
  function fillSettings() {
    $("inThreshold").value = threshold();
    FIELDS.forEach(function (f) { if (f.form) $(f.id).value = premium(f.form); });
    validateForm();
  }
  function renderGuide() {
    var st = S.D.status || {};
    $("guide").innerHTML =
      "<h3>값의 성격</h3><p>" + esc(NATURE_NOTE) + "</p><p><strong>" + esc(NOT_MARKET) + "</strong></p>" +
      "<h3>계산식</h3><p>원소 kg당 가격(USD) = 수입금액 합 ÷ 수입중량 합 ÷ 원소 함량. 원화 = USD × 그 달 월평균 원/달러 환율.<br>" +
      "원소재비 = Σ(원소 함량% ÷ 100 × 원소 kg당 가격). 잔부 원소(철계는 Fe, 니켈 알루미늄 청동은 Cu) = 100 − 지정 원소 합 − 기타 원소.<br>" +
      "추정 단가 = 원소재비 × (1 + 형상별 할증률). 변동 배지는 지금 고른 단위로 직전 달과 비교합니다.</p>" +
      "<p>" + esc(CONVERSION_NOTE) + "</p><p>" + esc(STD_NOTE) + "</p>" +
      "<h3>자료 출처</h3><p>" + esc(SOURCE_NOTE) + "</p><ul>" +
      '<li><a href="https://www.data.go.kr/data/15100475/openapi.do" target="_blank" rel="noopener">관세청_품목별 국가별 수출입실적(GW) — 공공데이터포털</a></li>' +
      '<li><a href="https://ecos.bok.or.kr/" target="_blank" rel="noopener">한국은행 경제통계시스템(ECOS)</a> — 주요국 통화의 대원화환율, 원/미국달러 매매기준율 월평균</li></ul>' +
      "<h3>갱신 시점</h3><p>매일 오전 9시(한국 시간)에 자동으로 확인합니다. 관세청은 매달 15일경 지난달 자료를 올리므로 새 기준월은 한 달에 한 번 생기고, 최근 3개월 값은 정정분이 있으면 다시 받아 고칩니다.</p>" +
      "<p>지금 기준월: " + esc(S.latest || "–") + " · 마지막 확인: " + esc(fmtDateTime(st.last_success_at)) + " · 마지막 실행 결과: " + (st.last_result === "ok" ? "정상" : st.last_result === "fail" ? "실패" : "–") + "</p>";
    $("footer").innerHTML = "<p>" + esc(SOURCE_NOTE) + "</p><p>" + esc(NATURE_NOTE) + "</p><p><strong>" + esc(NOT_MARKET) + "</strong></p>";
  }

  // ---------- 엑셀 (F7) ----------
  function round(v, d) { if (v === null || v === undefined) return null; var k = Math.pow(10, d); return Math.round(v * k) / k; }
  function headRows(extra) {
    var months = windowMonths();
    return [[SOURCE_NOTE], [NOT_MARKET], [CONVERSION_NOTE]].concat(extra || [])
      .concat([["기간: " + months[0] + " ~ " + months[months.length - 1] + " · 내려받은 날: " + todayStamp()], []]);
  }
  function saveXlsx(aoa, sheetName, fileName, widths) {
    if (!window.XLSX) { alert("엑셀 도구를 불러오지 못했습니다. 인터넷 연결을 확인하고 새로고침해 주세요."); return; }
    var ws = XLSX.utils.aoa_to_sheet(aoa);
    ws["!cols"] = widths.map(function (w) { return { wch: w }; });
    var wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, sheetName);
    XLSX.writeFile(wb, fileName);
  }
  function exportElements() {
    var rows = headRows([]);
    rows.push(["기준월", "원소", "USD/kg", "원/kg", "환율(원/USD)", "수입중량(kg)", "수입금액(USD)", "HS 코드", "비고"]);
    windowMonths().forEach(function (ym) {
      S.D.elements.forEach(function (e) {
        var u = C.elementPrice(S.idx, e.id, ym, "usd"), k = C.elementPrice(S.idx, e.id, ym, "krw");
        var row = priceRow(e.id, ym), fx = S.idx.fx[ym], note = [];
        if (u.value === null) note.push(row && row.imp_weight_kg > 0 ? "수입량 적음(최소 수입중량 미만)" : "자료 없음");
        else if (k.value === null) note.push("환율 자료 없음");
        rows.push([ym, e.name_ko + " " + e.id, round(u.value, 2), round(k.value, 0), fx ? round(fx, 2) : null,
          row ? row.imp_weight_kg : null, row ? row.imp_usd : null, e.hs_code.slice(0, 4) + "." + e.hs_code.slice(4), note.join(", ")]);
      });
    });
    saveXlsx(rows, "원소재", "원자재단가_원소재_" + todayStamp() + ".xlsx", [10, 12, 10, 10, 12, 14, 14, 10, 28]);
  }
  function exportMaterials() {
    var rows = headRows([[STD_NOTE], [premiumText() + (premiumChanged() ? " (사용자 변경)" : "") + " · 직전 달 대비 %는 " + unitLabel() + " 기준"]]);
    rows.push(["기준월", "재질군", "형상", "ASTM 코드", "원소재비(원/kg)", "원소재비(USD/kg)", "할증률(%)", "추정 단가(원/kg)", "추정 단가(USD/kg)", "직전 달 대비 %", "비고"]);
    windowMonths().forEach(function (ym) {
      allCombos().forEach(function (c) {
        var k = matCost(c[0], c[1], ym, "krw"), u = matCost(c[0], c[1], ym, "usd"), ch = matChange(c[0], c[1], ym);
        var note = [];
        if (!u.ok) note.push(cannotShort(u)); else if (!k.ok) note.push(cannotShort(k));
        rows.push([ym, c[0].group_ko, FORM_KO[c[1]], c[0].forms[c[1]].astm, k.ok ? round(k.raw, 0) : null, u.ok ? round(u.raw, 2) : null,
          premium(c[1]), k.ok ? round(k.estimate, 0) : null, u.ok ? round(u.estimate, 2) : null, ch.mom === null ? null : round(ch.mom, 1), note.join(", ")]);
      });
    });
    saveXlsx(rows, "재질", "원자재단가_재질_" + todayStamp() + ".xlsx", [10, 18, 6, 20, 14, 15, 9, 15, 16, 13, 20]);
  }

  // ---------- 탭·이벤트 ----------
  function showTab(name) {
    document.querySelectorAll(".tabs button").forEach(function (b) { b.setAttribute("aria-selected", String(b.dataset.tab === name)); });
    document.querySelectorAll(".tab-panel").forEach(function (p) { p.hidden = p.id !== "tab-" + name; });
    // 숨겨져 있던 그래프 크기 맞추기
    Object.keys(S.charts).forEach(function (k) { S.charts[k].resize(); });
  }

  // ---------- 첫 화면 재질별 요약표 ----------
  // 열(왼쪽 → 오른쪽): 36·24·12·2·1개월 전, 기준월, 전월 대비. 열 이름은 실제 달(YYYY-MM)
  var SUMMARY_COLS = [[-36, "3년 전"], [-24, "재작년"], [-12, "작년"], [-2, "저저번달"], [-1, "저번달"], [0, "이번 기준월"]];
  function renderMatSummary() {
    var base = S.latest;
    $("matSummaryTitle").textContent = "재질별 kg당 추정 단가 요약 (단위: " + unitLabel() + ", 기준월 " + base + ")";
    var head = '<tr><th rowspan="2">재질군</th><th rowspan="2">형상</th><th rowspan="2">ASTM</th>' +
      '<th colspan="' + SUMMARY_COLS.length + '" class="unit-head">kg당 추정 단가 (단위: ' + unitLabel() + ")</th>" +
      '<th rowspan="2" class="r col-chg">전월 대비<br><span class="col-tag">(%)</span></th></tr><tr>' + SUMMARY_COLS.map(function (c) {
      return c[0] === 0 ? '<th class="r col-base">' + C.ymAdd(base, 0) + '<br><span class="col-tag">기준월</span></th>'
        : '<th class="r">' + C.ymAdd(base, c[0]) + "</th>";
    }).join("") + "</tr>";
    var body = S.D.materials.map(function (m) {
      var fs = FORMS.filter(function (f) { return m.forms[f]; });
      return fs.map(function (f, i) {
        var cells = SUMMARY_COLS.map(function (c) {
          var r = matCost(m, f, C.ymAdd(base, c[0]));
          return '<td class="r num' + (c[0] === 0 ? " col-base" : "") + '">' +
            (r.ok ? fmtVal(r.estimate) : '<span class="muted" title="' + esc(cannotShort(r)) + '">–</span>') + "</td>";
        }).join("");
        var ch = matChange(m, f, base);
        return '<tr class="clickable' + (flagged(ch.mom) ? " flagged" : "") + (i === 0 ? " group-start" : "") + '" data-mat="' + m.id + '" data-form="' + f + '">' +
          (i === 0 ? '<td rowspan="' + fs.length + '" class="group-cell">' + esc(m.group_ko) + "</td>" : "") +
          '<td class="nw">' + FORM_KO[f] + "</td><td class=\"nw\">" + esc(m.forms[f].astm.replace(/^ASTM /, "")) + "</td>" + cells +
          '<td class="r nw col-chg">' + chgSpan(ch.mom) + (flagged(ch.mom) ? "<br>" + badge(ch.mom) : "") + "</td></tr>";
      }).join("");
    }).join("");
    $("matSummary").innerHTML = '<div class="table-scroll"><table class="summary-table"><thead>' + head + "</thead><tbody>" + body + "</tbody></table></div>" +
      '<p class="note">추정 단가 = 원소재비 × (1 + 할증률), ' + esc(premiumText()) + ". 왼쪽 세 열은 기준월과 같은 달의 3·2·1년 전 값입니다. '–'는 그 달 자료가 없어 계산하지 못한 칸입니다(마우스를 올리면 이유). 줄을 누르면 재질 단가 탭에서 계산 근거를 봅니다. " + esc(NOT_MARKET) + "</p>";
    document.querySelectorAll("#matSummary tr.clickable").forEach(function (tr) {
      tr.onclick = function () {
        S.selMat = tr.dataset.mat; S.selForm = tr.dataset.form; S.selYm = S.latest;
        showTab("materials"); renderMaterials(); window.scrollTo(0, 0);
      };
    });
  }

  function renderAll() {
    renderHeader(); renderPeriodButtons(); renderMatSummary(); renderElements(); renderMaterials(); renderGuide();
  }

  function bind() {
    document.querySelectorAll(".unit-toggle button").forEach(function (b) {
      b.onclick = function () { S.unit = b.dataset.unit; lsSet(LS_UNIT, S.unit); renderAll(); };
    });
    document.querySelectorAll(".tabs button").forEach(function (b) { b.onclick = function () { showTab(b.dataset.tab); }; });
    document.addEventListener("click", function (ev) {
      var b = ev.target.closest && ev.target.closest(".period button");
      if (b) { S.period = b.dataset.period; lsSet(LS_PERIOD, S.period); renderPeriodButtons(); renderElements(); renderMaterials(); }
    });
    $("ymSelect").onchange = function () { S.selYm = this.value; renderMaterials(); };
    $("dlgClose").onclick = function () { $("elDialog").close ? $("elDialog").close() : $("elDialog").removeAttribute("open"); };
    $("elDialog").addEventListener("close", function () { destroyChart("dlgChart"); });
    $("xlsxElements").onclick = exportElements;
    $("xlsxMaterials").onclick = exportMaterials;
    FIELDS.forEach(function (f) { $(f.id).addEventListener("input", validateForm); });
    $("settingsForm").onsubmit = function (ev) {
      ev.preventDefault();
      if (!validateForm()) return;
      var v = { threshold_pct: parseField(FIELDS[0]), premium_pct: {} };
      FIELDS.slice(1).forEach(function (f) { v.premium_pct[f.form] = parseField(f); });
      S.stored = v; lsSet(LS_SETTINGS, JSON.stringify(v));
      renderAll();
      var m = $("savedMsg"); m.hidden = false; clearTimeout(m._t); m._t = setTimeout(function () { m.hidden = true; }, 2000);
    };
    $("resetBtn").onclick = function () {
      if (!confirm("기본값으로 되돌릴까요?")) return;
      lsDel(LS_SETTINGS); S.stored = null; fillSettings(); renderAll();
    };
    $("retryBtn").onclick = function () { location.reload(); };
  }

  // ---------- 불러오기 ----------
  function fetchJson(path) {
    return fetch(path + "?t=" + Date.now(), { cache: "no-store" }).then(function (r) {
      if (!r.ok) throw new Error(path + " " + r.status);
      return r.json();
    });
  }
  function loadData() {
    var bundle = window.MP_BUNDLE;
    if (location.protocol === "file:") {
      return bundle ? Promise.resolve(bundle) : Promise.reject(new Error("data/bundle.js 없음"));
    }
    return Promise.all(["config/elements.json", "config/materials.json", "config/defaults.json",
      "data/element_prices.json", "data/fx_monthly.json", "data/status.json"].map(fetchJson))
      .then(function (a) { return { elements: a[0], materials: a[1], defaults: a[2], prices: a[3], fx: a[4], status: a[5] }; })
      .catch(function (e) { if (bundle) return bundle; throw e; });
  }

  function start() {
    loadData().then(function (D) {
      S.D = D;
      S.idx = C.buildIndex(D.prices, D.fx);
      var set = {};
      D.prices.forEach(function (r) { set[r.ym] = 1; });
      S.months = Object.keys(set).sort();
      if (!S.months.length) throw new Error("자료가 비어 있음");
      S.latest = (D.status && D.status.latest_ym) || S.months[S.months.length - 1];
      if (S.months.indexOf(S.latest) < 0) S.latest = S.months[S.months.length - 1];
      var u = lsGet(LS_UNIT); S.unit = u === "usd" ? "usd" : "krw";
      var p = lsGet(LS_PERIOD); S.period = PERIODS.some(function (x) { return x[0] === p; }) ? p : "1y";
      try { S.stored = JSON.parse(lsGet(LS_SETTINGS) || "null"); } catch (e) { S.stored = null; }
      $("loading").hidden = true;
      bind();
      fillSettings();
      renderAll();
      showTab("elements");
    }).catch(function (e) {
      if (window.console) console.error(e);
      $("loading").hidden = true;
      $("loadError").hidden = false;
      $("meta").textContent = "자료를 불러오지 못했습니다";
    });
  }

  start();
})();
