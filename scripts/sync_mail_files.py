"""메일로 보낸 오프라인 파일을 이 PC의 mail-files 폴더에 모은다.

GitHub 저장소의 mail_archive/에 있는 zip(메일 첨부와 같은 파일)을 받아 압축을 풀고
보낸 날짜·시간이 붙은 이름의 html로 저장한다. 이미 있는 파일은 건드리지 않는다.
작업 중인 다른 파일이 바뀌지 않도록 git pull 대신 git fetch만 쓴다.

사용: python scripts/sync_mail_files.py [--open]   (--open: 끝난 뒤 폴더를 연다)
"""
import argparse
import io
import os
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "mail-files"
REF = "origin/main"


def git(*args):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    r = subprocess.run(["git", *args], cwd=ROOT, env=env, capture_output=True, timeout=120)
    if r.returncode:
        raise RuntimeError(r.stderr.decode("utf-8", "replace").strip()[:300])
    return r.stdout


def list_remote():
    names = git("ls-tree", "-r", "--name-only", REF, "--", "mail_archive/").decode("utf-8").splitlines()
    return [n for n in names if n.endswith(".zip")]


def read_remote(name):
    return git("show", f"{REF}:{name}")


def sync(out_dir=OUT_DIR, names=list_remote, read=read_remote):
    """새로 저장한 파일 경로 목록을 돌려준다."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    new = []
    for name in names():
        dest = out_dir / (Path(name).stem + ".html")
        if dest.exists():
            continue
        with zipfile.ZipFile(io.BytesIO(read(name))) as z:
            inner = [n for n in z.namelist() if n.endswith(".html")]
            html = z.read(inner[0])
        tmp = dest.with_suffix(".tmp")
        tmp.write_bytes(html)
        os.replace(tmp, dest)
        new.append(dest)
    return new


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--open", action="store_true", help="끝난 뒤 폴더 열기")
    a = ap.parse_args()
    code = 0
    try:
        git("fetch", "--quiet", "origin", "main")
        new = sync()
        print(f"새로 저장한 파일 {len(new)}개")
        for p in new:
            print(" -", p.name)
    except Exception as e:
        print(f"GitHub에서 파일을 가져오지 못했습니다: {e}")
        code = 1
    print(f"폴더: {OUT_DIR}")
    if a.open:
        OUT_DIR.mkdir(exist_ok=True)
        os.startfile(OUT_DIR)
    return code


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
