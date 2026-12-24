"""회사 PC용 오프라인 파일 만들기.

index.html, 화면 파일, 자료, 그래프(Chart.js)·엑셀(SheetJS) 프로그램을 HTML 파일 하나에 모두 넣는다.
인터넷 없이 더블클릭으로 열린다(file://로 열면 app.js가 window.MP_BUNDLE 자료를 쓴다).
결과: dist/material-price_YYYY-MM.html 과 같은 이름의 .zip (회사 메일이 .html 첨부를 막을 수 있어 zip으로 보낸다)

사용: python scripts/build_offline.py
"""
import json
import re
import sys
import zipfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA_DIR, KST, ROOT, load_config, load_json  # noqa: E402

VENDOR_DIR = ROOT / "vendor"
DIST_DIR = ROOT / "dist"
# index.html의 CDN 주소 → 저장소에 고정해 둔 같은 버전 파일
VENDOR_FILES = {
    "https://cdn.jsdelivr.net/npm/chart.js@4.6.3/dist/chart.umd.min.js": "chart.umd.min.js",
    "https://cdn.sheetjs.com/xlsx-0.20.3/package/dist/xlsx.full.min.js": "xlsx.full.min.js",
}


class BuildError(Exception):
    pass


def _script(js):
    # 넣은 글 안의 "</script"가 태그를 끝내지 않게 바꾼다 (자바스크립트에서는 같은 뜻)
    return "<script>\n" + js.replace("</script", "<\\/script") + "\n</script>"


def bundle_js(data_dir=None, config_dir=None):
    data_dir = Path(data_dir or DATA_DIR)
    cfg = load_config(config_dir)
    bundle = {
        "elements": cfg["elements"], "materials": cfg["materials"], "defaults": cfg["defaults"],
        "prices": load_json(data_dir / "element_prices.json", []),
        "fx": load_json(data_dir / "fx_monthly.json", []),
        "status": load_json(data_dir / "status.json", {}),
    }
    return "window.MP_BUNDLE = " + json.dumps(bundle, ensure_ascii=False) + ";", bundle


def build_html(root=None, vendor_dir=None, data_dir=None, config_dir=None, built_at=None):
    """오프라인 HTML 글과 자료 묶음을 돌려준다."""
    root = Path(root or ROOT)
    vendor_dir = Path(vendor_dir or VENDOR_DIR)
    html = (root / "index.html").read_text(encoding="utf-8")
    data_js, bundle = bundle_js(data_dir, config_dir)

    def read(p):
        if not p.exists():
            raise BuildError(f"{p} 파일이 없습니다")
        return p.read_text(encoding="utf-8")

    def sub_once(pattern, repl):
        nonlocal html
        html, n = re.subn(pattern, lambda m: repl, html)
        if n != 1:
            raise BuildError(f"index.html에서 '{pattern}'을 한 번 찾아야 하는데 {n}번 찾았습니다")

    sub_once(r'<link rel="stylesheet" href="assets/style.css">',
             "<style>\n" + read(root / "assets" / "style.css") + "\n</style>")
    for url, name in VENDOR_FILES.items():
        sub_once(r'<script src="' + re.escape(url) + r'"></script>', _script(read(vendor_dir / name)))
    sub_once(r'<script src="data/bundle.js"></script>', _script(data_js))
    for name in ("calc.js", "app.js"):
        sub_once(r'<script src="assets/' + re.escape(name) + r'"></script>', _script(read(root / "assets" / name)))

    left = re.findall(r'<(?:script|link)\b[^>]*\b(?:src|href)="[^"]*"', html)
    if left:
        raise BuildError(f"파일 안에 넣지 못한 외부 파일이 남았습니다: {left}")
    built_at = built_at or datetime.now(KST).strftime("%Y-%m-%d %H:%M")
    html = html.replace("<head>", f"<head>\n<!-- 오프라인 파일 · 만든 때 {built_at} KST · scripts/build_offline.py -->", 1)
    return html, bundle


def build(out_dir=None, **kw):
    """dist/에 HTML과 zip을 만들고 (zip 경로, 기준월)을 돌려준다."""
    out_dir = Path(out_dir or DIST_DIR)
    html, bundle = build_html(**kw)
    ym = (bundle.get("status") or {}).get("latest_ym") or "unknown"
    out_dir.mkdir(parents=True, exist_ok=True)
    name = f"material-price_{ym}"
    html_path = out_dir / f"{name}.html"
    html_path.write_text(html, encoding="utf-8", newline="\n")
    zip_path = out_dir / f"{name}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(html_path, html_path.name)
    return zip_path, ym


def main():
    try:
        zip_path, ym = build()
    except BuildError as e:
        print(f"오프라인 파일을 만들지 못했습니다: {e}")
        return 1
    print(f"만들었습니다: {zip_path} (기준월 {ym}, {zip_path.stat().st_size:,} 바이트)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
