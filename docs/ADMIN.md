# 관리 안내서

원자재 단가 동향 툴을 관리하는 사람을 위한 안내서입니다. 개발을 몰라도 따라 할 수 있게 적었습니다.

## 이 툴은 이렇게 돌아갑니다

1. 매일 오전 9시(한국 시간)에 GitHub가 수집 프로그램(`scripts/collect.py`)을 자동으로 돌립니다.
2. 수집 프로그램은 관세청에서 최근 3개월의 수입 실적을, 한국은행 ECOS에서 환율을 받아 `data/` 폴더의 파일을 고칩니다.
3. 웹 페이지(`index.html`)는 그 파일만 읽어서 보여 줍니다. 서버와 DB는 없습니다.

인증키(비밀번호 같은 값)는 GitHub의 **Secrets**에만 넣습니다. 파일이나 웹 페이지에는 절대 적지 않습니다.

---

## 1. 처음 한 번 할 일 (GitHub에 올리기)

### 1-1. 저장소 만들기

1. https://github.com 에 로그인합니다.
2. 오른쪽 위 **+** → **New repository**를 누릅니다.
3. 이름(예: `material-price`)을 적고, **Public**(공개)을 고릅니다. 나머지는 비워 두고 **Create repository**를 누릅니다.
   - GitHub Pages를 무료로 쓰려면 공개 저장소여야 합니다. 화면에 나오는 자료는 공개되어도 되는 값만 있습니다.

### 1-2. 파일 올리기

컴퓨터의 `Material Price` 폴더는 이미 git 저장소로 만들어 두었습니다(로컬 커밋 완료). 저장소를 만든 뒤 GitHub 화면에 나오는 주소를 넣어 아래 명령을 PowerShell에서 실행합니다. `<내 아이디>`와 `<저장소 이름>`은 바꿔 넣습니다.

```powershell
cd "C:\Users\spo\Desktop\ai-team\Material Price"
git remote add origin https://github.com/<내 아이디>/<저장소 이름>.git
git push -u origin main
```

처음 push할 때 GitHub 로그인 창이 뜨면 직접 로그인합니다.
`.env` 파일(인증키가 든 파일)은 올라가지 않게 막아 두었습니다.

### 1-3. 인증키 넣기 (Secrets)

1. 저장소 화면에서 **Settings** → 왼쪽 **Secrets and variables** → **Actions**를 누릅니다.
2. **New repository secret**을 누르고 두 개를 만듭니다.

| Name (이름) | Secret (값) |
|---|---|
| `DATA_GO_KR_KEY` | 공공데이터포털 인증키 (컴퓨터의 `.env` 파일에 있는 값과 같음) |
| `ECOS_KEY` | 한국은행 ECOS 인증키 (아래 2장에서 발급) |

- `ECOS_KEY`를 아직 못 넣었으면 수집 프로그램은 ECOS **샘플 키**로 환율을 받습니다. 지금은 샘플 키로도 받아지지만, 한국은행이 샘플 키를 언제까지 허용할지는 확인하지 못했습니다. 발급받아 넣는 것을 권합니다.

### 1-4. 자동 실행 허락하기 (Actions)

1. **Settings** → **Actions** → **General**로 갑니다.
2. 맨 아래 **Workflow permissions**에서 **Read and write permissions**를 고르고 **Save**를 누릅니다. (수집 프로그램이 고친 자료 파일을 저장소에 올리려면 필요합니다.)
3. 위쪽 **Actions** 탭을 눌렀을 때 "워크플로를 켤까요?" 같은 안내가 나오면 켜 줍니다.

### 1-5. 웹 주소 만들기 (Pages)

1. **Settings** → 왼쪽 **Pages**로 갑니다.
2. **Source**: `Deploy from a branch`, **Branch**: `main`, 폴더: `/ (root)`를 고르고 **Save**를 누릅니다.
3. 1~2분 뒤 같은 화면 위쪽에 웹 주소(예: `https://<내 아이디>.github.io/<저장소 이름>/`)가 나옵니다. 이 주소를 동료에게 알려 주면 됩니다.

### 1-6. 첫 실행 확인

1. **Actions** 탭 → 왼쪽 **자료 갱신** → 오른쪽 **Run workflow** → `collect` 그대로 → **Run workflow**를 누릅니다.
2. 1~2분 뒤 초록색 체크(✓)가 나오면 성공입니다. 웹 페이지 맨 위 '마지막 확인' 시각이 방금 시각으로 바뀝니다.
3. 다음 날 9시가 지나면 아무것도 하지 않아도 '마지막 확인'이 그날 날짜로 바뀌어 있어야 합니다.

---

## 2. ECOS 인증키 발급

1. https://ecos.bok.or.kr/api/ 오른쪽 위 **인증키 신청**을 누릅니다. 회원이 아니면 '일반 이용자(만 14세 이상)'를 고르고 본인인증 후 회원가입합니다.
2. 로그인한 뒤 다시 **인증키 신청**에서 이용약관에 동의하고 신청합니다. 이용 형태(영리/비영리)를 고르는 칸이 있으면 회사 업무용이므로 **영리**를 고릅니다. (2026-12-22 확인: 이용약관 제5조는 통계의 상업적 이용을 허용한다. 신청 화면의 칸은 로그인해야 보여서 확인 안 됨)
3. 인증키는 **발급일부터 2년** 동안 쓸 수 있고, 만료 전에 연장을 요청하면 2년씩 늘어납니다(이용약관 제4조). 만료되면 환율 수집이 실패하므로, 달력에 만료일을 적어 두세요.
4. 받은 키를
   - GitHub **Secrets**의 `ECOS_KEY`에 넣고,
   - 컴퓨터에서도 쓰려면 `Material Price\.env` 파일에 `ECOS_KEY=받은키` 한 줄을 추가합니다.

공공데이터포털 인증키를 새로 받아야 할 때는 https://www.data.go.kr/data/15100475/openapi.do 에서 **활용신청**을 누릅니다.

---

## 3. 재질·할증·기준 기본값 바꾸기

설정 파일 3개는 GitHub 웹 화면에서 바로 고칠 수 있습니다.

1. 저장소에서 `config` 폴더 → 고칠 파일을 누릅니다.
2. 오른쪽 위 연필 아이콘(✏️ Edit)을 누릅니다.
3. 숫자를 고치고 **Commit changes**를 누릅니다.
4. 저장하면 **Actions**가 자동으로 설정 파일을 검사합니다. 빨간 X가 나오면 눌러서 '설정 파일 오류' 줄을 읽고 고칩니다.

| 바꾸고 싶은 것 | 파일 | 고칠 곳 |
|---|---|---|
| 변동 기준 기본값(지금 5%) | `config/defaults.json` | `"threshold_pct": 5.0` |
| 형상별 할증 기본값(지금 모두 0%) | `config/defaults.json` | `"premium_pct": {"casting": 0, "bar": 0, "plate": 0}` (casting=주조, bar=봉재, plate=판재) |
| 재질 성분, ASTM 코드 | `config/materials.json` | 재질의 `forms` 안 `composition`(원소별 %), `other_pct`(기타 원소 %), `astm` |
| 원소 함량 가정, HS 코드 | `config/elements.json` | `content`(예: 0.60 = 60%), `hs_code`(점 없이 6자리) |
| 작은 거래 무시 기준(지금 1,000kg) | `config/elements.json` | `min_weight_kg` |

규칙:
- 숫자에는 따옴표를 붙이지 않습니다. 쉼표(`,`)와 괄호를 지우지 않게 조심합니다.
- 철계 재질은 Fe(철)를 `composition`에 넣지 않습니다. 남는 비율(잔부)이 자동으로 Fe가 됩니다. 니켈 알루미늄 청동은 잔부가 Cu(구리)입니다.
- `composition` 합 + `other_pct`는 100보다 작아야 합니다.
- 화면에서 사용자가 바꾼 기준·할증은 그 사람 브라우저에만 저장됩니다. 여기서 바꾸는 것은 처음 열 때 보이는 **기본값**입니다.

HS 코드나 함량을 바꾸면 과거 값도 다시 받아야 그래프가 맞습니다. 바꾼 뒤 4장의 '5년치 다시 채우기'를 한 번 돌립니다.

---

## 4. 수집이 실패했을 때

웹 페이지에 노란 띠("… 수집 실패, … 자료를 보여 주는 중")나 빨간 띠("자료 갱신이 멈췄습니다")가 보이면 아래를 확인합니다. 실패해도 그래프는 마지막으로 성공한 자료 그대로 나옵니다.

1. 저장소 **Actions** 탭을 누릅니다. 빨간 X가 붙은 실행을 누르고, 빨간 단계(예: '자료 받기', '수집 결과 확인')를 펼쳐 메시지를 읽습니다.
2. 흔한 원인:

| 메시지에 보이는 말 | 원인과 할 일 |
|---|---|
| `SERVICE KEY IS NOT REGISTERED`, `DATA_GO_KR_KEY…가 없습니다` | 공공데이터포털 인증키가 틀렸거나 비었습니다. Secrets의 `DATA_GO_KR_KEY`를 확인합니다 |
| `5번 시도했지만 실패` | 관세청 서버가 잠시 응답하지 않았습니다. 다음 날 자동으로 다시 시도합니다. 급하면 **Run workflow**로 다시 돌립니다 |
| `ECOS 오류` | ECOS 인증키를 확인합니다. 키가 없으면 샘플 키로 시도합니다 |
| `설정 파일 오류` | 3장에서 고친 설정 파일에 실수가 있습니다. 메시지에 적힌 줄을 고칩니다 |
| 테스트 단계 실패 | 프로그램 파일이 바뀌어 계산 검사가 실패했습니다. 최근에 고친 파일을 되돌립니다 |

3. **자동 실행이 아예 안 돌 때:** 공개 저장소는 60일 동안 활동이 없으면 GitHub가 예약 실행을 끕니다. **Actions** 탭 → **자료 갱신**에서 노란 안내와 **Enable workflow** 버튼이 보이면 눌러 다시 켭니다. 매일 자동 커밋이 '활동'으로 인정되는지는 확인하지 못했습니다(확인 안 됨). 빨간 띠는 마지막 성공 후 3일이 지나면 나오므로, 그때 확인하면 됩니다.

인증키 오류를 일부러 시험하려면: Secrets의 `DATA_GO_KR_KEY`를 틀린 값으로 바꾸고 **Run workflow** → 웹 페이지에 노란 띠가 나오는지 확인 → 원래 값으로 되돌리고 다시 **Run workflow**.

---

## 5. 5년치 다시 채우기 (백필)

처음 올릴 때는 이미 5년치(2021-11~2026-11)가 `data/`에 들어 있으므로 할 필요가 없습니다. HS 코드·함량을 바꿨거나 자료가 망가졌을 때 씁니다.

- **GitHub에서:** **Actions** → **자료 갱신** → **Run workflow** → `mode`를 `backfill`로 바꾸고 실행. 관세청 호출은 약 42번이라 몇 분이면 끝납니다(하루 한도 10,000번).
- **내 컴퓨터에서:** PowerShell에서 아래를 실행한 뒤, 바뀐 `data/` 파일을 GitHub에 올립니다.

```powershell
cd "C:\Users\spo\Desktop\ai-team\Material Price"
python scripts\backfill.py
```

일부만 다시 받을 수도 있습니다: `python scripts\backfill.py --elements Mo Cr` (원소 지정), `python scripts\backfill.py --start 2022-01 --end 2022-12` (기간 지정). 여러 번에 나눠 돌려도 됩니다.

---

## 6. 내 컴퓨터에서 확인하기

- **화면 보기:** `Material Price` 폴더의 `index.html`을 더블클릭해 브라우저로 엽니다. (그래프·엑셀 도구는 인터넷에서 불러오므로 인터넷이 연결돼 있어야 합니다.)
- **수집 한 번 돌리기:** `python scripts\collect.py` (`.env`의 인증키를 씁니다)
- **설정 파일 검사:** `python scripts\validate_config.py`
- **테스트:** `python -m unittest discover -s scripts\tests` (pytest가 설치돼 있으면 `python -m pytest scripts\tests`)

## 파일 안내

| 파일 | 무엇 | 사람이 고침? |
|---|---|---|
| `index.html`, `assets/` | 웹 페이지 | 아니오 |
| `assets/calc.js` | 추정 단가 계산식 (한 곳에만 둠) | 아니오 |
| `config/*.json` | 원소·재질·기본값 설정 | **예** (3장) |
| `data/*.json`, `data/bundle.js` | 수집 결과 (자동 생성) | 아니오 |
| `scripts/` | 수집 프로그램과 테스트 | 아니오 |
| `.github/workflows/update.yml` | 매일 자동 실행 설정 | 아니오 |
| `docs/PRD.md` | 기획서 | – |
