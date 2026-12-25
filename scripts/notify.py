"""메일 알림: 새 기준월이 생기면 오프라인 파일(zip)을, 수집이 실패하면 실패 알림을 보낸다.

GitHub Secrets(환경 변수)에서만 읽는다:
  MAIL_USER          보내는 Gmail 주소
  MAIL_APP_PASSWORD  그 계정의 앱 비밀번호 (일반 비밀번호 아님)
  MAIL_TO            받는 주소 (한 명)
  MAIL_SERVER, MAIL_PORT  (선택) 기본값 smtp.gmail.com, 465
셋 중 하나라도 없으면 아무것도 보내지 않고 정상 종료한다.

보낸 기록은 data/mail_state.json에 남겨, 같은 기준월·같은 실패를 두 번 보내지 않는다.

사용: python scripts/notify.py            (자동: 보낼 일이 있을 때만)
      python scripts/notify.py --test     (시험: 지금 파일을 바로 보냄)
"""
import argparse
import os
import smtplib
import sys
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA_DIR, KST, ROOT, load_json, redact, save_json  # noqa: E402
import build_offline  # noqa: E402

SITE = "https://freeecom1-star.github.io/material-price/"
SUBJECT = "[원자재 단가]"
# 관세청 서버가 잠깐씩 응답하지 않는 일이 잦아 하루 네 번 시도한다.
# 마지막 성공 후 이 시간이 지나도록 계속 실패할 때만 알린다 (한 번 실패할 때마다 메일이 오지 않게).
FAIL_AFTER = timedelta(hours=30)


def stale(status, now):
    """마지막 성공이 없거나 FAIL_AFTER보다 오래됐는지"""
    try:
        return now - datetime.fromisoformat(status["last_success_at"]) >= FAIL_AFTER
    except (KeyError, TypeError, ValueError):
        return True


def decide(status, state, now=None):
    """보낼 메일 종류를 정한다: "new_month", "fail" 또는 None. 두 번째 값은 바뀐 기록."""
    state = dict(state or {})
    result = status.get("last_result")
    ym = status.get("latest_ym")
    if result == "fail":
        if ym and not state.get("last_sent_ym"):
            state["last_sent_ym"] = ym  # 실패가 이어지다 새 기준월이 와도 놓치지 않게 기준을 남긴다
        if not stale(status, now or datetime.now(KST)):
            return None, state
        if state.get("fail_notified"):
            return None, state  # 같은 실패가 이어지는 동안은 한 번만 알린다
        state["fail_notified"] = True
        return "fail", state
    state["fail_notified"] = False
    if result != "ok" or not ym:
        return None, state
    if not state.get("last_sent_ym"):
        # 처음 켤 때는 지금 기준월을 보낸 것으로 친다 (첫 파일은 --test로 받는다)
        state["last_sent_ym"] = ym
        return None, state
    if ym > state["last_sent_ym"]:
        state["last_sent_ym"] = ym
        return "new_month", state
    return None, state


def build_message(kind, status, sender, to, attachment=None):
    ym = status.get("latest_ym") or "?"
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to
    if kind == "fail":
        msg["Subject"] = f"{SUBJECT} 자료 수집 실패 ({status.get('last_run_at', '')[:16].replace('T', ' ')})"
        body = [
            "원자재 단가 자료를 받지 못했습니다.",
            "",
            f"원인: {status.get('message', '알 수 없음')}",
            f"마지막 성공: {(status.get('last_success_at') or '없음')[:16].replace('T', ' ')}",
            f"지금 가진 자료의 기준월: {ym}",
            "",
            "하루 네 번(9시·12시·16시·20시) 자동으로 다시 시도합니다. 며칠 계속되면 docs/ADMIN.md의 '실패했을 때'를 보세요.",
            "같은 실패가 이어지는 동안에는 이 메일을 다시 보내지 않습니다.",
        ]
    else:
        title = "새 기준월 자료" if kind == "new_month" else "시험 발송"
        msg["Subject"] = f"{SUBJECT} 기준월 {ym} {title}"
        body = [
            f"기준월 {ym} 원자재 단가 파일입니다.",
            "",
            "여는 방법",
            "1. 첨부한 zip 파일을 저장하고 압축을 풉니다.",
            "2. 안의 .html 파일을 더블클릭하면 브라우저(Edge·Chrome)로 열립니다. 인터넷 연결은 필요 없습니다.",
            "3. 팀원에게는 이 메일을 전달하거나 zip을 공유 폴더에 두면 됩니다.",
            "",
            "참고용 추정치입니다. 실제 시장가·견적 단가가 아닙니다.",
            f"마지막 확인: {(status.get('last_run_at') or '')[:16].replace('T', ' ')}",
        ]
    msg.set_content("\n".join(body))
    if attachment is not None:
        p = Path(attachment)
        msg.add_attachment(p.read_bytes(), maintype="application", subtype="zip", filename=p.name)
    return msg


def archive(attachment, sent_at, kind, archive_dir):
    """보낸 첨부 파일을 보낸 날짜·시간 이름으로 남긴다 (PC에서는 sync_mail_files.py가 가져간다)."""
    p = Path(attachment)
    archive_dir = Path(archive_dir)
    archive_dir.mkdir(parents=True, exist_ok=True)
    tag = "_test" if kind == "test" else ""
    dest = archive_dir / f"{sent_at:%Y-%m-%d_%H%M%S}_{p.stem}{tag}.zip"
    dest.write_bytes(p.read_bytes())
    return dest


def mail_settings():
    s = {k: os.environ.get(k, "").strip() for k in ("MAIL_USER", "MAIL_APP_PASSWORD", "MAIL_TO")}
    if not all(s.values()):
        return None
    s["MAIL_SERVER"] = os.environ.get("MAIL_SERVER", "").strip() or "smtp.gmail.com"
    s["MAIL_PORT"] = int(os.environ.get("MAIL_PORT", "").strip() or 465)
    return s


def send(msg, s, smtp_cls=smtplib.SMTP_SSL):
    with smtp_cls(s["MAIL_SERVER"], s["MAIL_PORT"], timeout=60) as smtp:
        smtp.login(s["MAIL_USER"], s["MAIL_APP_PASSWORD"])
        smtp.send_message(msg)


def run(test=False, collect_outcome="success", now=None, data_dir=None, archive_dir=None, smtp_cls=smtplib.SMTP_SSL, build=build_offline.build, log=print):
    data_dir = Path(data_dir or DATA_DIR)
    s = mail_settings()
    if not s:
        log("메일 설정(MAIL_USER, MAIL_APP_PASSWORD, MAIL_TO)이 없어 메일을 보내지 않습니다.")
        return 0
    status = load_json(data_dir / "status.json", {})
    if not test and collect_outcome not in ("", "success", "skipped") and status.get("last_result") != "fail":
        # 시간 초과 등으로 수집 프로그램이 기록을 남기지 못하고 멈춘 경우
        status = dict(status, last_result="fail",
                      message=f"수집 프로그램이 끝까지 실행되지 못했습니다({collect_outcome}). GitHub Actions 실행 기록을 보세요.")
    state_path = data_dir / "mail_state.json"
    state = load_json(state_path, {})
    if test:
        kind, new_state = "test", state
    else:
        kind, new_state = decide(status, state, now)
    if kind is None:
        if new_state != state:
            save_json(state_path, new_state)
        log("보낼 메일이 없습니다.")
        return 0
    attachment = None
    if kind != "fail":
        attachment, _ = build()
    msg = build_message(kind, status, s["MAIL_USER"], s["MAIL_TO"], attachment)
    try:
        send(msg, s, smtp_cls)
    except Exception as e:
        log(f"메일을 보내지 못했습니다: {type(e).__name__}: {redact(redact(e, s['MAIL_APP_PASSWORD']), s['MAIL_USER'])}")
        return 1  # 기록을 바꾸지 않으므로 다음 실행에서 다시 보낸다
    sent_at = datetime.now(KST)
    new_state = dict(new_state)
    new_state["last_mail_at"] = sent_at.isoformat(timespec="seconds")
    new_state["last_mail_kind"] = kind
    save_json(state_path, new_state)
    log(f"메일을 보냈습니다: {msg['Subject']}")
    if attachment is not None:
        log(f"보관했습니다: {archive(attachment, sent_at, kind, archive_dir or ROOT / 'mail_archive').name}")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true", help="지금 파일을 바로 시험 발송")
    ap.add_argument("--collect-outcome", default="success", help="GitHub Actions의 '자료 받기' 단계 결과")
    a = ap.parse_args()
    return run(test=a.test, collect_outcome=a.collect_outcome)


if __name__ == "__main__":
    sys.exit(main())
