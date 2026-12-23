"""수집·계산 테스트. 실행: python -m pytest scripts/tests  (또는 python -m unittest discover -s scripts/tests)"""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent
ROOT = SCRIPTS.parent
sys.path.insert(0, str(SCRIPTS))

import calc  # noqa: E402
import customs_api  # noqa: E402
import ecos_api  # noqa: E402
from common import (history_start, latest_ym_of, load_config, make_price_row,  # noqa: E402
                    merge_element_rows, merge_fx, ym_add, ym_range)
from validate_config import validate  # noqa: E402
from updater import run_update  # noqa: E402

CFG = load_config()
EL = {e["id"]: e for e in CFG["elements"]}
MAT = {m["id"]: m for m in CFG["materials"]}

SAMPLE_XML = """<?xml version="1.0" encoding="UTF-8"?><response><header><resultCode>00</resultCode>
<resultMsg>정상서비스.</resultMsg></header><body><items>
<item><impDlr>999</impDlr><impWgt>999</impWgt><year>총계</year></item>
<item><hsCd>7502109000</hsCd><impDlr>4649585</impDlr><impWgt>290000</impWgt><statCd>AU</statCd><year>2026.01</year></item>
<item><hsCd>7502101000</hsCd><impDlr>99379</impDlr><impWgt>6000</impWgt><statCd>CA</statCd><year>2026.01</year></item>
<item><hsCd>7502109000</hsCd><impDlr>66</impDlr><impWgt>0</impWgt><statCd>CH</statCd><year>2026.01</year></item>
<item><hsCd>7502109000</hsCd><impDlr>500</impDlr><impWgt>20</impWgt><statCd>CA</statCd><year>2026.02</year></item>
</items></body></response>"""


def fake_prices(months, missing=()):
    """시험용 원소 가격(USD/kg). missing: 비워 둘 (원소, 달)"""
    base = {"Ni": 16.0, "Cr": 1.4, "Mo": 25.0, "Mn": 1.1, "Fe": 0.42, "Cu": 9.5, "Al": 2.6}
    rows = []
    for i, ym in enumerate(months):
        for el, b in base.items():
            v = None if (el, ym) in missing else b * (1 + 0.01 * i)
            rows.append({"element": el, "ym": ym, "imp_weight_kg": 1e6, "imp_usd": 0,
                         "product_usd_per_kg": v, "element_usd_per_kg": v})
    return rows


class TestConfig(unittest.TestCase):
    def test_real_config_is_valid(self):
        self.assertEqual(validate(CFG), [])

    def test_23_combinations(self):
        self.assertEqual(sum(len(m["forms"]) for m in CFG["materials"]), 23)

    def test_detects_bad_config(self):
        bad = copy.deepcopy(CFG)
        bad["materials"][0]["forms"]["casting"]["composition"]["Ni"] = 99
        bad["elements"][0]["hs_code"] = "7502.10"
        bad["defaults"]["threshold_pct"] = 0
        errs = validate(bad)
        self.assertTrue(any("잔부가 남지 않습니다" in e for e in errs))
        self.assertTrue(any("hs_code" in e for e in errs))
        self.assertTrue(any("threshold_pct" in e for e in errs))

    def test_balance_element_not_in_composition(self):
        bad = copy.deepcopy(CFG)
        bad["materials"][0]["forms"]["casting"]["composition"]["Fe"] = 1
        self.assertTrue(any("잔부 원소" in e for e in validate(bad)))


class TestMonths(unittest.TestCase):
    def test_ym(self):
        self.assertEqual(ym_add("2026-01", -1), "2025-12")
        self.assertEqual(ym_add("2021-11", 60), "2026-11")
        self.assertEqual(len(ym_range("2021-11", "2026-11")), 61)

    def test_history_start_covers_5_years(self):
        from datetime import datetime
        self.assertEqual(history_start({"history_start": "auto"}, datetime(2026, 12, 20)), "2021-11")
        self.assertEqual(history_start({"history_start": "2020-01"}), "2020-01")


class TestCustoms(unittest.TestCase):
    def test_parse_sums_rows_and_drops_total(self):
        t = customs_api.parse_items(SAMPLE_XML)
        self.assertEqual(t["2026-01"], (296000.0, 4649585 + 99379 + 66.0))
        self.assertEqual(t["2026-02"], (20.0, 500.0))
        self.assertEqual(len(t), 2)

    def test_error_code(self):
        xml = "<response><header><resultCode>30</resultCode><resultMsg>SERVICE KEY IS NOT REGISTERED</resultMsg></header></response>"
        with self.assertRaises(customs_api.CustomsError):
            customs_api.parse_items(xml)

    def test_retries_then_succeeds(self):
        calls = []

        def opener(url, timeout):
            calls.append(url)
            if len(calls) < 3:
                raise TimeoutError("timed out")
            return SAMPLE_XML
        t = customs_api.fetch_chunk("SECRET", "750210", "2026-01", "2026-02", opener=opener, sleep=lambda s: None)
        self.assertEqual(len(calls), 3)
        self.assertIn("2026-01", t)

    def test_gives_up_after_5_and_hides_key(self):
        calls = []

        def opener(url, timeout):
            calls.append(url)
            raise TimeoutError("timeout for " + url)
        with self.assertRaises(customs_api.CustomsError) as cm:
            customs_api.fetch_chunk("SECRET", "750210", "2026-01", "2026-02", opener=opener, sleep=lambda s: None)
        self.assertEqual(len(calls), 5)
        self.assertNotIn("SECRET", str(cm.exception))

    def test_gateway_error_code(self):
        xml = ("<OpenAPI_ServiceResponse><cmmMsgHeader><errMsg>SERVICE ERROR</errMsg>"
               "<returnAuthMsg>BLACKLIST_IP_ACCESS_ERROR</returnAuthMsg><returnReasonCode>29</returnReasonCode>"
               "</cmmMsgHeader></OpenAPI_ServiceResponse>")
        with self.assertRaises(customs_api.CustomsError) as cm:
            customs_api.parse_items(xml)
        self.assertIn("29", str(cm.exception))
        self.assertIn("BLACKLIST_IP_ACCESS_ERROR", str(cm.exception))

    def test_network_failure_is_connection_error(self):
        def opener(url, timeout):
            raise TimeoutError("timed out")
        with self.assertRaises(customs_api.CustomsConnectionError):
            customs_api.fetch_chunk("K", "750210", "2026-01", "2026-02", opener=opener, sleep=lambda s: None)

    def test_splits_into_12_month_calls(self):
        seen = []

        def opener(url, timeout):
            seen.append(url)
            return SAMPLE_XML
        customs_api.fetch_months("K", "750210", "2021-11", "2026-11", opener=opener, sleep=lambda s: None)
        self.assertEqual(len(seen), 6)  # 61개월 → 12+12+12+12+12+1


class TestEcos(unittest.TestCase):
    def test_parse(self):
        text = json.dumps({"StatisticSearch": {"row": [{"TIME": "202610", "DATA_VALUE": "1337.66"}]}})
        self.assertEqual(ecos_api.parse(text), {"2026-10": 1337.66})
        self.assertEqual(ecos_api.parse(json.dumps({"RESULT": {"CODE": "INFO-200", "MESSAGE": "없음"}})), {})

    def test_sample_key_10_per_call(self):
        urls = []

        def opener(url, timeout):
            urls.append(url)
            return json.dumps({"StatisticSearch": {"row": []}})
        ecos_api.fetch_fx("sample", "2021-11", "2026-11", opener=opener, sleep=lambda s: None)
        self.assertEqual(len(urls), 7)
        self.assertTrue(all("/1/10/" in u for u in urls))


class TestRowsAndMerge(unittest.TestCase):
    def test_min_weight_gives_none(self):
        r = make_price_row(EL["Cr"], "2026-01", 999, 5000)
        self.assertIsNone(r["product_usd_per_kg"])
        self.assertIsNone(r["element_usd_per_kg"])
        r = make_price_row(EL["Cr"], "2026-01", 100000, 150000)
        self.assertAlmostEqual(r["product_usd_per_kg"], 1.5)
        self.assertAlmostEqual(r["element_usd_per_kg"], 1.5 / 0.60)

    def test_overwrites_recent_months_and_keeps_others(self):
        old = [make_price_row(EL["Ni"], ym, 1000000, 10000000) for ym in ym_range("2026-06", "2026-10")]
        months = ym_range("2026-08", "2026-10")
        new, ok = merge_element_rows(old, EL["Ni"], {"2026-08": (2e6, 4e7), "2026-10": (1e6, 2e7)}, months, "2026-10")
        self.assertTrue(ok)
        d = {r["ym"]: r for r in new}
        self.assertEqual(d["2026-06"]["element_usd_per_kg"], 10.0)
        self.assertEqual(d["2026-08"]["element_usd_per_kg"], 20.0)
        self.assertEqual(d["2026-09"]["imp_weight_kg"], 0)  # 수입 없던 달
        self.assertIsNone(d["2026-09"]["element_usd_per_kg"])

    def test_unpublished_month_is_not_touched(self):
        old = [make_price_row(EL["Ni"], "2026-11", 1e6, 1e7)]
        new, _ = merge_element_rows(old, EL["Ni"], {"2026-10": (1e6, 2e7)}, ym_range("2026-09", "2026-11"), "2026-10")
        self.assertEqual({r["ym"]: r["element_usd_per_kg"] for r in new}["2026-11"], 10.0)

    def test_zero_weight_response_does_not_overwrite(self):
        old = [make_price_row(EL["Ni"], "2026-10", 1e6, 1e7)]
        new, ok = merge_element_rows(old, EL["Ni"], {"2026-10": (0, 0)}, ["2026-10"], "2026-10")
        self.assertFalse(ok)
        self.assertEqual(new, old)

    def test_merge_fx_and_latest(self):
        self.assertEqual(merge_fx([{"ym": "2026-01", "krw_per_usd": 1}], {"2026-01": 2, "2026-02": 3}),
                         [{"ym": "2026-01", "krw_per_usd": 2}, {"ym": "2026-02", "krw_per_usd": 3}])
        self.assertEqual(latest_ym_of([make_price_row(EL["Ni"], "2026-10", 1e6, 1), make_price_row(EL["Ni"], "2026-11", 0, 0)]), "2026-10")


class TestCalc(unittest.TestCase):
    def setUp(self):
        self.idx = calc.build_index(fake_prices(["2026-10", "2026-11"]),
                                    [{"ym": "2026-10", "krw_per_usd": 1300.0}])

    def test_ss316_casting_by_hand(self):
        r = calc.material_cost(MAT["ss316"], "casting", "2026-10", "usd", 0, self.idx)
        self.assertTrue(r["ok"])
        # Ni 10.5, Cr 19.5, Mo 2.5, Mn 0.8, 기타 1.5, Fe 잔부 65.2
        expect = 0.105 * 16 + 0.195 * 1.4 + 0.025 * 25 + 0.008 * 1.1 + 0.652 * 0.42
        self.assertAlmostEqual(r["raw"], expect)
        self.assertAlmostEqual(sum(p["contrib"] for p in r["parts"]), r["raw"])
        self.assertAlmostEqual(sum(p["share"] for p in r["parts"]), 100)
        self.assertAlmostEqual(r["parts"][-1]["pct"], 65.2)

    def test_nab_balance_is_cu(self):
        r = calc.material_cost(MAT["nab"], "casting", "2026-10", "usd", 0, self.idx)
        self.assertEqual(r["parts"][-1]["element"], "Cu")
        self.assertAlmostEqual(r["parts"][-1]["pct"], 81.3)

    def test_premium_and_krw(self):
        u = calc.material_cost(MAT["ss304"], "bar", "2026-10", "usd", 10, self.idx)
        k = calc.material_cost(MAT["ss304"], "bar", "2026-10", "krw", 10, self.idx)
        self.assertAlmostEqual(u["estimate"], u["raw"] * 1.1)
        self.assertAlmostEqual(k["estimate"], u["estimate"] * 1300)

    def test_missing_element_and_missing_fx(self):
        idx = calc.build_index(fake_prices(["2026-10"], missing={("Mo", "2026-10")}), [])
        r = calc.material_cost(MAT["ss316"], "plate", "2026-10", "usd", 0, idx)
        self.assertFalse(r["ok"])
        self.assertEqual(r["missing"], ["Mo"])
        r = calc.material_cost(MAT["ss304"], "plate", "2026-10", "krw", 0, idx)
        self.assertEqual(r["reason"], "no_fx")
        self.assertTrue(calc.material_cost(MAT["ss304"], "plate", "2026-10", "usd", 0, idx)["ok"])

    def test_pct_change(self):
        self.assertAlmostEqual(calc.pct_change(107.2, 100), 7.2)
        self.assertIsNone(calc.pct_change(1, None))


class TestJsSameAsPython(unittest.TestCase):
    """assets/calc.js와 scripts/calc.py가 같은 입력에 같은 값을 내는지 확인 (Node가 있을 때만)."""

    def test_all_23_combinations(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node가 없어 건너뜀")
        months = ["2026-09", "2026-10", "2026-11"]
        prices = fake_prices(months, missing={("Cr", "2026-11")})
        fx = [{"ym": "2026-09", "krw_per_usd": 1390.5}, {"ym": "2026-10", "krw_per_usd": 1337.66}]
        cases = [(m["id"], f, ym, unit, prem) for m in CFG["materials"] for f in m["forms"]
                 for ym in months for unit, prem in (("usd", 0), ("krw", 12.5))]
        payload = {"materials": CFG["materials"], "prices": prices, "fx": fx, "cases": cases}
        script = """
const C = require(process.argv[1]);
let s=''; process.stdin.on('data',d=>s+=d).on('end',()=>{
  const p = JSON.parse(s); const idx = C.buildIndex(p.prices, p.fx);
  const M = Object.fromEntries(p.materials.map(m=>[m.id,m]));
  const out = p.cases.map(([id,f,ym,u,pr]) => { const r = C.materialCost(M[id], f, ym, u, pr, idx);
    return [r.ok, r.reason, r.missing, r.ok ? r.estimate : null, r.ok ? r.raw : null]; });
  process.stdout.write(JSON.stringify(out)); });
"""
        res = subprocess.run([node, "-e", script, str(ROOT / "assets" / "calc.js")],
                             input=json.dumps(payload), capture_output=True, text=True, encoding="utf-8", check=True)
        js = json.loads(res.stdout)
        idx = calc.build_index(prices, fx)
        for case, j in zip(cases, js):
            mid, f, ym, unit, prem = case
            r = calc.material_cost(MAT[mid], f, ym, unit, prem, idx)
            self.assertEqual([r["ok"], r["reason"], r["missing"]], j[:3], case)
            if r["ok"]:
                self.assertAlmostEqual(r["estimate"], j[3], places=9, msg=str(case))
                self.assertAlmostEqual(r["raw"], j[4], places=9, msg=str(case))
        self.assertEqual(len({(c[0], c[1]) for c in cases}), 23)


class TestUpdaterFailureKeepsData(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.data = self.tmp / "data"
        self.data.mkdir()
        self.saved_env = {k: os.environ.get(k) for k in ("DATA_GO_KR_KEY", "ECOS_KEY")}
        os.environ["DATA_GO_KR_KEY"] = "TESTKEY"
        os.environ["ECOS_KEY"] = ""

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        for k, v in self.saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def _ok_fetch(self, key, hs, s, e):
        return {ym: (1e6, 1e7) for ym in ym_range(s, e)}

    def test_success_then_failure(self):
        fx = lambda key, s, e: {ym: 1300.0 for ym in ym_range(s, e)}  # noqa: E731
        code = run_update("2026-09", "2026-11", data_dir=self.data, customs_fetch=self._ok_fetch, fx_fetch=fx, log=lambda m: None)
        self.assertEqual(code, 0)
        st = json.loads((self.data / "status.json").read_text(encoding="utf-8"))
        self.assertEqual(st["last_result"], "ok")
        self.assertEqual(st["latest_ym"], "2026-11")
        self.assertEqual(st["source_versions"]["ecos_key"], "sample")
        before = (self.data / "element_prices.json").read_text(encoding="utf-8")
        self.assertTrue((self.data / "bundle.js").exists())

        def broken(key, hs, s, e):
            raise customs_api.CustomsError("SERVICE KEY IS NOT REGISTERED TESTKEY")
        code = run_update("2026-09", "2026-11", data_dir=self.data, customs_fetch=broken, fx_fetch=fx, log=lambda m: None)
        self.assertEqual(code, 2)
        st2 = json.loads((self.data / "status.json").read_text(encoding="utf-8"))
        self.assertEqual(st2["last_result"], "fail")
        self.assertEqual(st2["last_success_at"], st["last_success_at"])
        self.assertNotIn("TESTKEY", st2["message"])
        self.assertEqual((self.data / "element_prices.json").read_text(encoding="utf-8"), before)

    def test_connection_failure_stops_early(self):
        calls = []

        def unreachable(key, hs, s, e):
            calls.append(hs)
            raise customs_api.CustomsConnectionError("timed out")
        code = run_update("2026-11", "2026-11", data_dir=self.data, customs_fetch=unreachable,
                          fx_fetch=lambda k, s, e: {}, log=lambda m: None)
        self.assertEqual(code, 2)
        self.assertEqual(len(calls), 1)
        st = json.loads((self.data / "status.json").read_text(encoding="utf-8"))
        self.assertIn("연결되지 않음", st["message"])

    def test_missing_key(self):
        os.environ["DATA_GO_KR_KEY"] = ""
        import common
        orig = common.ROOT
        common.ROOT = self.tmp  # .env를 읽지 않게
        try:
            code = run_update("2026-11", "2026-11", data_dir=self.data, customs_fetch=self._ok_fetch, log=lambda m: None)
        finally:
            common.ROOT = orig
        self.assertEqual(code, 2)
        self.assertIn("DATA_GO_KR_KEY", json.loads((self.data / "status.json").read_text(encoding="utf-8"))["message"])


class TestNoSecretsInRepoFiles(unittest.TestCase):
    def test_key_not_in_files(self):
        import common
        key = common.read_env("DATA_GO_KR_KEY")
        if not key or key == "TESTKEY":
            self.skipTest("로컬 키가 없어 건너뜀")
        for p in ROOT.rglob("*"):
            if p.is_file() and p.name != ".env" and ".git" not in p.parts and p.suffix in (
                    ".json", ".js", ".html", ".py", ".md", ".yml", ".css", ".txt"):
                self.assertNotIn(key, p.read_text(encoding="utf-8", errors="ignore"), str(p))


if __name__ == "__main__":
    unittest.main()
