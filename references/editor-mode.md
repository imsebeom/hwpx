# 에디터 모드 (rhwp 실시간 편집)

> 코드: `editor/`(스킬 폴더 기준). 개발 이력: `Desktop/code/hwpx 에디터기반 에이전트스킬`(2026-09-25). 시험: `editor/tests/`.

사용자가 브라우저의 rhwp 에디터로 문서를 보면서, 터미널의 Claude와 같은 문서를 함께 고치는 모드다.
Claude의 수정은 다시 열지 않고 화면에 바로 반영되고, 사용자가 에디터에서 고친 내역은 Claude가 읽을 수 있다.

```
Claude ─(cli.mjs)─▶ server.mjs(localhost:7780) ◀─(long-poll)─ host 페이지 ─▶ rhwp-studio iframe(claude 플러그인)
                         └─ ~/.claude/cache/hwpx-editor/  latest.hwpx · changes.jsonl · session.json
```

CLI 경로는 아래에서 `$E` 로 적는다: `node "<스킬>/editor/cli.mjs"`.

## 1. 시작

1. `/hwpx` 작업이 **이미 있는 문서를 고치는 일**이면 먼저 묻는다: "에디터로 보면서 작업할까요?" 아니면 기존 파이프라인 그대로 간다.
2. 새 문서를 처음부터 만드는 일이면 기존 파이프라인(md2hwpx, 템플릿, 양식 채우기)으로 **초안 파일을 먼저 만들고**, 그 파일을 에디터로 연다. 에디터 모드는 초안 이후의 다듬기를 맡는다.
   **모든 워크플로의 마지막 단계가 에디터로 열기다**(2026-09-29 사용자 지시) — 만들거나 고친 hwpx 는 검증 뒤 묻지 않고 `$E start` 로 연다. 떠 있는 창에 저장하지 않은 편집이 있으면 `start` 가 세션을 바꾸기 전에 멈춘다(사용자에게 저장을 부탁하고, 버리라고 할 때만 `--force`).
3. 최초 1회 준비: `editor/studio-dist/` 가 없으면 `node "<스킬>/editor/setup.mjs"`. 원본 지문이 `prebuilt.json` 과 같으면 GitHub 릴리스의 미리 빌드한 에디터(17MB, 엔진 패치 포함)를 받아 풀고 끝난다. 다르면 지난 묶음을 받고 경고만 낸다. 받지 못하면 멈춘다 — 직접 빌드(rhwp 저장소 받기, npm 설치, 빌드. 10분 넘게, Rust 가 없으면 엔진 패치가 빠진다)는 `--build` 일 때만 한다. **엔진, 플러그인, setup.mjs 를 고쳤으면 `setup.mjs --build` 뒤 `release.mjs` 로 새 묶음을 올리고 `prebuilt.json` 을 커밋한다** — 안 하면 공유받은 PC 는 고치기 전 묶음을 쓴다. 이 PC 의 pre-push 훅이 지문이 어긋난 푸시를 막는다. ⚠ 원본을 고친 뒤 인자 없이 돌리면 **직접 빌드해 둔 `studio-dist` 를 고치기 전 묶음으로 덮어쓴다**(2026-10-17 한 세션에서 두 번) — 고친 뒤 시험할 때는 처음부터 `--build`.
   **엔진(Rust) 빌드 환경**(2026-10-25 이 PC 구성): rustup GNU 툴체인(`C:\dev\rustup`, `C:\dev\cargo`, 사용자 폴더의 `.cargo`, `.rustup` 은 그리로 가는 연결), `wasm-pack` 미리 빌드판, WinLibs MinGW-w64(`C:\dev\mingw64\bin`, `cargo test` 의 `dlltool` 이 부르는 어셈블러 때문에 필요). 소스는 툴체인 1.93.1 을 고정한다. 한글 사용자 경로를 피해 모두 `C:\dev` 에 둔다. 네이티브 빌드(엔진 시험, 진단 실행 파일)는 rustc 가 한글 `%TEMP%` 경로를 MinGW 링커에 넘겨 실패하므로, `config.toml` 의 `rustc-wrapper`(`C:\dev\cargo\rustc-tmp.rs` 를 빌드한 실행 파일)가 rustc 임시 폴더를 `C:\dev\tmp` 로 돌린다. **엔진은 2026-12-20 부터 v0.8.6 소스에 엔진 차분 하나(`editor/engine/engine.patch`, 근거와 만든 법은 `editor/engine/README.md`)를 붙여 빌드한다.** 규칙 기반 조판 엔진(개발 저장소 `C:/dev/clean/tree`)의 차분이고, 종전의 찾기, 바꾸기 엔진 패치 418개와 규칙 코어 넷(`patches/*.rs`)은 모두 이 차분에 들어 있어 지웠다. 이 문서가 근거로 적은 옛 엔진 패치 이름(`patches/<id>.rs`)은 그 기능이 들어간 때의 이름이고 지금은 차분 안에 있다. 엔진을 고치면 개발 저장소에서 차분을 다시 만들어 파일을 바꾸고 `node setup.mjs --clean --build` 한다(setup 은 차분의 지문을 `.build/.claude-engine` 과 `pkg/.claude-patched` 에 적고, 소스가 이미 다른 차분으로 고쳐져 있으면 `--clean` 을 요구하며 멈춘다). 폭 표 도구(`font-metrics.mjs`)가 읽는 한/글 실측 자료(폭 표, 대체 글꼴, 별명)는 저장소에 넣지 않고 `~/.claude/cache/hwpx-editor/metrics/` 에 둔다. 없으면 저장소의 공개 `hft-metrics.json` 만 읽는다.
   🔴 **빌드 산출물이 쌓이지 않게**: 옛 PC 에서 `target` 이 50~80GB 로 불었고 그 35GB 가 백업으로 드라이브까지 올라갔다. `C:\dev\cargo\config.toml` 이 산출물을 `C:\dev\target` 한 곳에 모으고(`.build/rhwp/target` 은 그리로 가는 연결) 증분 캐시와 디버그 정보를 끈다. `setup.mjs` 는 빌드 전에 산출물이 `HWPX_TARGET_LIMIT_GB`(기본 20)를 넘으면 `cargo clean` 한다. 소스 사본을 새로 받아도 `target` 을 따로 만들지 말고 이 설정을 탄다.
4. `$E start <문서.hwpx>` → **에디터 앱 창**(문서 없이 「에디터 열어」라고만 하면 `$E start` — 빈 문서 `editor/blank.hwpx` 를 작업 폴더에 「새 문서.hwpx」로 복사해 연다. 이름이 있으면 「새 문서 (2).hwpx」)(`editor/app.py`, WebView2, 최대화)이 열린다. 파이썬 `pywebview` 가 없으면 기본 브라우저 탭으로 연다(`--browser` 로 강제 가능). hwp 도 열리지만 저장은 hwpx 로 한다.
   **열 곳은 실행 환경으로 가른다**(2026-09-27): Claude Code 터미널(`CLAUDE_CODE_ENTRYPOINT=cli`)이나 사람이 직접 실행하면 앱 창, 그 밖(Claude 데스크탑 앱 등)은 **미리보기** — 창을 띄우지 않고 서버만 올린 뒤 작업 폴더의 `.claude/launch.json` 에 `hwpx-editor` 항목(`cli.mjs hold <상태 폴더>`, 포트, 주소)을 넣고 곧바로 끝난다. 데스크탑 앱 미리보기 창(내장 브라우저)에서 그 항목을 열면 문서가 뜬다. `hold` 는 떠 있는 서버에 붙어 있기만 해서 서버가 둘로 늘지 않는다. `--app`, `--preview`, `--browser` 나 `HWPX_EDITOR_MODE` 로 직접 고른다.
   🔴 **미리보기로 열면 창이 화면에 뜨지 않는다**(2026-09-27 실측). `preview_start`(주소나 `launch.json` 항목), `tabs_select`, `navigate` 모두 탭만 만들 뿐 Browser 창은 「숨김」으로 남고(`tabs_context` 가 알려 준다), 창을 띄우는 도구는 없다(`show_pane` 에 브라우저 항목이 없다). 사용자가 앱의 Browser 단추를 눌러야 보인다. 초보자는 그 단추를 모르므로 **`start` 직후 응답에 반드시 ① 열기 링크 `[에디터 열기](http://localhost:<포트>/)` ② 「앱의 Browser(내장 브라우저) 단추를 누르면 문서가 보인다」를 적는다.** `start` 가 서버를 먼저 띄우므로 `preview_start` 로 `launch.json` 의 `hwpx-editor`(hold) 항목을 열면 「포트 사용 중」으로 거부된다. 탭은 `navigate` 로 주소를 열어 하나만 둔다(탭이 둘이면 명령을 나눠 받는다). pywebview 가 있는 PC 에서 창이 바로 떠야 하면 `--app` 을 준다.
   ⚠ 데스크탑 앱의 `CLAUDE_CODE_ENTRYPOINT` 값은 공식 문서에 없어 「cli 가 아니면 미리보기」로 가른다. 데스크탑에서 처음 쓸 때 미리보기로 열리는지 확인한다. 미리보기(일반 브라우저)에서는 한/글 Ctrl+N 계열 단축키가 브라우저 몫이라 Ctrl+M 으로 대신한다(`--browser` 와 같다). 시험: 헤드리스 브라우저로 미리보기 주소를 열어 문서가 열리고, 서버 종료 뒤 `hold` 가 끝나는 것까지 확인.
   앱 창이어야 한/글 단축키가 다 된다 — 브라우저 탭에서는 Ctrl+N, Ctrl+T, Ctrl+W 가 브라우저 예약키라 페이지에 오지 않는다(크롬 보안 제한). 7절.
   전자서명 문서(KS X 6101 §16)와 암호화 문서(§15)는 열지 않고 멈춘다. 서명이 무효가 되는 것을 사용자가 알고도 원할 때만 `--force`.
   **에디터는 세션마다 하나다**(2026-09-25 — 공용 하나였을 때 두 Claude 세션이 서로의 문서를 덮어썼다). 상태 폴더는 `~/.claude/cache/hwpx-editor/<세션 ID 앞 8자>/`, 포트는 7780 부터 빈 것을 골라 그 폴더의 `port` 에 적는다. 모든 명령이 자기 세션의 에디터만 본다. 한 세션에서 둘을 쓰려면 `HWPX_EDITOR_INSTANCE=<이름>` 을 준다. 창 제목은 「HWPX 에디터 · <문서> · <인스턴스>」. **떠 있는 에디터 전부는 `$E list`**(`*` 가 이 세션의 것). 이 세션의 에디터가 없고 옛 공용 에디터(포트 7780, 공용 폴더)가 떠 있으면 그것을 계속 쓴다.
   🔴 **포트를 짐작하지 않는다**(2026-10-18 — 시험용으로 7781 을 정해 서버를 직접 띄웠는데 그 포트에 다른 세션의 에디터가 있었고, 브라우저 자동화가 그 주소로 남의 창을 열었다). 시험용 에디터도 `HWPX_EDITOR_INSTANCE=<이름>` 만 주고 `HWPX_EDITOR_PORT` 는 주지 않는다. 서버는 `$E start` 로만 띄우고 `server.mjs` 를 직접 실행하지 않는다. 브라우저 자동화(Playwright, Aside)는 **`$E url` 이 준 주소로만** 연다(이 인스턴스 서버가 떠 있을 때만 주소를 준다). 포트를 정해 주었는데 그 포트를 다른 에디터가 쓰면 `start` 가 주인 이름과 문서를 알리고 멈춘다.
   **한 인스턴스 안에서는 앱 창을 하나만 쓴다.** `start` 는 살아 있는 창이 있으면 그 창에 문서를 열고, `stop` 은 서버와 함께 창을 닫는다(저장하지 않은 편집이 있으면 멈춘다. 버리려면 `--force`). 창이 둘이면 명령을 나눠 받아 측정값이 뒤섞인다.
   🔴 **앱 모드(터미널 기본, `--app`)에서 다시 쓰는 화면은 앱 창뿐이다**(2026-10-21 사용자 지적). 종전에는 예전에 열어 둔 브라우저 탭이 서버에 붙어 있으면 앱 창을 띄우지 않고 그 탭에 문서를 열었다(Aside, Chrome 의 탭 둘이 명령을 나눠 받았다). 이제 앱 창은 주소에 `?client=app` 을 달고 오고, 서버 `/api/health` 가 `app` 을 따로 알린다. `start` 는 앱 창이 붙어 있을 때만 그 화면을 다시 쓰고, 아니면 앱 창을 새로 띄운다. 앱 창이 붙으면 서버가 브라우저 탭에 `yield` 를 보내고, 탭은 「앱 창이 열려 이 탭은 Claude 명령을 받지 않는다」를 띄운 뒤 명령 받기를 멈춘다(그 탭은 닫아도 된다). `--browser`, `--preview` 모드는 종전대로 붙은 탭을 다시 쓴다.
   🔴 **창이 쌓이던 것과 남의 창이 서버를 끄던 것도 같은 날 고쳤다.** ⑴ `--reopen` 으로 서버를 다시 띄우면 옛 앱 창이 다시 붙기를 기다리는데, 다른 화면(브라우저 탭, 남의 창)이 먼저 붙으면 기다리지 않고 앱 창을 하나 더 띄워 창이 셋까지 쌓였다. 이제 앱 모드는 `app` 이 붙기를 기다리고, 그래도 안 붙으면 옛 앱 창을 닫고 새로 연다. ⑵ 앱 창 주소에 `inst=<인스턴스>` 를 단다. 서버가 꺼진 인스턴스의 창은 같은 포트를 물려받은 다른 인스턴스 서버에 다시 붙는데(협의회 보고서 창이 지도안 서버에 붙었다), 이제 서버가 그런 창에 `yield` 를 보내고, 그 창이 닫히며 보내는 종료 요청도 무시한다. 종전에는 남의 창을 닫자 지도안 서버가 꺼졌다.
   **스킬 파이프라인 산출물(더미 줄 배치)과, 줄 배치가 빠진 문단에 글자처럼 취급하는 표가 있는 문서(양식 수정 도구가 줄 배치를 지운 문서, 줄 배치 없이 저장하는 생성기)는 rhwp 로 표 높이를 재서 연다**(`editor/rhwp_layout.mjs`, 1초 안쪽. 스킬이 빌드 끝에 같은 보정을 하므로 주로 다른 도구나 옛 산출물이 이 경로를 탄다). 그 산출물은 모든 문단에 한 줄짜리 더미 줄 배치를 달고 칸 높이를 한 줄 기준으로 적는데, rhwp 는 더미를 믿어 문단을 한 줄로 누르고, 더미를 걷어도 스스로 잰 줄 수가 모자라 표가 아래 표와 겹친다.
   서버는 한글(한컴오피스)을 쓰지 않는다(2026-10-02. 9/25~10/1 에는 한글로 줄 배치를 계산했다). 원본 파일은 건드리지 않는다. 겹침의 원인은 rhwp 의 「글자처럼 취급하는 표는 내용이 적힌 높이의 1.5배 이하로 넘치면 적힌 높이로 비례 축소」 규칙인데, 줄 배치가 없으면 행마다 줄일 수 있는 하한이 0 이라 두 줄이 한 줄 칸에 눌린다(rhwp#7419). 높이를 0 으로 두면 축소는 피하지만 쪽 나누기가 표를 높이 0 으로 보아 쪽 밖으로 밀어낸다. 그래서 **① 높이 0 으로 열어 rhwp 가 내용으로 잰 표 높이를 얻고 ② 그 값을 적어** 넘긴다. 문항 3에서 일곱 표가 한글 재저장본과 같은 쪽에 놓였고, 그 파일을 한글로 열면 원본과 PDF 6쪽이 픽셀까지 같다(한글은 이 값을 다시 계산한다). 셀 안의 표는 건드리지 않는다. 이것까지 실패해야 더미만 걷는다. **에디터의 rhwp 엔진에는 이 결함의 근본 수정 두 가지가 패치로 들어 있다**(`patches/tac-no-ls-shrink.rs`, `tac-no-ls-nested.rs`, setup.mjs 가 찾아 바꾸기로 넣는다) — ① 생성기가 쓴 표(줄 배치 없음, 표 높이 = 칸 높이 합)는 축소하지 않는다 ② 줄 배치 없는 문단이 품은 표 속 표가 자란 만큼 바깥 칸을 키운다. 그래서 행 높이와 표 속 표는 엔진이 바로잡고, 위 보정(실제 높이를 적어 넘기기)은 **쪽 나누기**를 맡는다(엔진은 쪽을 나눌 때 여전히 적힌 표 높이를 쓴다). Node 에서 돌릴 WASM 은 `studio-dist/node/`(setup.mjs 가 번들과 같은 빌드를 둔다. `studio-dist/rhwp.js` 는 번들과 짝이 달라 쓸 수 없다).
   **탐색기 더블클릭과 Aside 다운로드 「열기」로 여는 길**(2026-10-16): `editor/aside_open.pyw` 가 `.hwpx` 연결 프로그램 「HWPX 에디터 (Aside)」(`HwpxEditor.Aside`, HKCU)다. `python editor/aside_open.pyw --install` 로 후보를 등록하고, 기본값은 사용자가 「연결 프로그램 > 항상」으로 한 번 고른다(Windows 11 은 UserChoice 해시 때문에 프로그램이 기본값을 못 바꾼다). 부모 프로세스가 `aside.exe`(Aside 다운로드 「열기」)일 때만 에디터로 열고, 그 밖(탐색기 더블클릭 등)은 한/글 연결(`Hwp.Document.hwpx.130`)의 열기 명령으로 넘긴다. 에디터로 열 때는 경로 해시로 인스턴스(`aside-<8자>`)를 나눠 `start --no-browser` 로 서버를 띄우고 `Aside.exe <주소>` 로 새 탭을 연다. 같은 파일을 다시 열면 붙어 있는 탭을 다시 쓴다(실측 첫 열기 3.7초, 다시 열기 0.7초). 기록은 `~/.claude/cache/hwpx-editor/aside-open.log`, 되돌리기는 `--uninstall`.
5. `run` 은 보내기 전에 모든 문자열을 NFC 로 정규화한다(§5.3). 맥이나 웹에서 온 자모 분리 글자가 검색을 깨뜨리지 않게 하기 위해서다.

## 2. 대화 규칙

- 🔴 **떠 있는 문서를 고치는 요청은 빌드 스크립트가 있어도 `run` 으로 한다**(2026-10-21 사용자 지적). 스크립트를 고쳐 새 판을 만들고 `start --reopen` 으로 갈아 끼우면 사용자가 에디터에서 한 편집이 사라진다. `start` 는 같은 이름의 다른 판을 `--reopen="사유"` 없이는 열지 않는다(사유는 「사용자 요청」, 「저장본 기준 다시 빌드」뿐).
- **사용자가 말을 걸면 답하기 전에 `$E changes` 부터 본다.** 사용자가 에디터에서 고친 내역이 좌표로 나온다(`~ p12 │ 전 → 후`, `~ T1r0c1 │ 전 → 후`, 표 모양이 바뀌면 `! 표`). 커서 자리(셀 안이면 셀 좌표)와 **선택한 글자**도 함께 나온다. "이거", "여기", "선택한 부분"은 그것을 가리킬 가능성이 높다. 지금 커서는 `$E state`.
  사용자 입력이 한/영 전환 없이 친 한글로 보이면(`rmfTl` = 「글씨」) 그 줄에 `⚠ 한/영 전환 없이 친 「글씨」로 보인다`가 붙는다(2026-10-02). 에디터 창에 포커스가 남은 채 Claude 에게 보낼 말을 친 것일 수 있으니 고치기 전에 사용자에게 묻는다. 영어 모음이 섞이면 놓칠 수 있다(영어 낱말을 잘못 잡지 않으려는 조건).
  **편집 하나가 한 줄로 실시간 기록된다**(`plugin/edit-log.ts`, 2026-09-25). 플러그인이 rhwp 되돌리기 기록(CommandHistory)의 실행, 되돌리기, 다시 실행을 감싸고 글자 모양, 문단 모양 호출에서 **바뀐 속성의 전 → 후**를 잡아 0.2초 안에 `/api/ops` → `ops.jsonl` 로 보낸다. `changes` 는 이것을 먼저 보이고(이어 친 글자는 한 줄로), 그 아래 「글자 변화」로 문단, 셀 단위 글 diff 를 붙인다. 문서 전체를 다시 읽을 필요가 없다. 예:
  ```
  [21:28:45] 지움  T6r1c4 p0:22  「z」
  [21:28:48] 문단 모양  T6r1c3~r3c3  줄 간격 160% → 170%
  [21:28:48] 글자 모양(셀 블록)  T6r1c3~r3c3  글자 크기 10pt → 11pt
  [21:28:49] 셀 합치기  T6r1c3~r3c3
  [21:28:49] 되돌리기 셀 합치기
  ```
  **사용자도 같은 기록을 본다**(2026-09-26): 도구 모음의 「로그 보기」 단추(`plugin/log-panel.ts`)가 오른쪽 패널을 열어 편집 기록(= `changes` 의 줄, Claude 편집은 보라색으로 켜고 끌 수 있다)과 작업 기록(= `log`)을 2초마다 새로 보인다. 줄은 서버 `/api/logview` 가 `editor/log-format.mjs` 로 만든다 — CLI 와 같은 함수라 글이 같다. `ops.jsonl` 은 이제 `start` 때 비우지 않고 최근 5000줄을 남기며 `── 열림 <파일>` 구분 줄을 넣는다(`changes` 는 읽은 자리를 끝으로 옮겨 새 편집만). 도구 모음이 접혀 있으면(메뉴 줄 오른쪽 ⌄) 단추가 안 보인다.
  자리 표기: 문단 `p12:5`(글자 위치), 셀 `T6r1c3 p0:5`, 셀 블록 `T6r1c3~r3c3`, 글 선택 `시작 ~ 끝`. 표 이동, 개체 속성처럼 값이 명령 안에 없는 스냅샷 작업은 이름과 자리만 나온다. Claude 의 `run` 은 기록되지만 `changes` 에서는 뺀다. 원자료 전부는 상태 폴더의 `ops.jsonl`.
- 사용자가 에디터에서 고친 부분을 Claude가 되돌리거나 덮어쓰지 않는다. 겹치면 묻는다.
- 🔴 **에디터에 열린 문서를 고칠 때는 파일을 다시 만들거나 `start` 로 새로 열지 않고 `$E run` 으로 에디터 위에서 고친다**(2026-10-05 사용자 지시). 사용자도 같은 문서를 실시간으로 고치고 있다. 생성 스크립트의 원고(plan.json 등)를 고쳐 다시 빌드하면 파일과 에디터가 갈라지고, 다시 열려 하면 「저장하지 않은 편집」으로 멈추거나(`--force` 면 사용자 편집이 사라진다) 사용자가 화면에서 Ctrl+S 하는 순간 다시 빌드한 내용이 덮인다. 원고는 에디터에서 고친 뒤 같은 내용으로 맞춰 둔다(실물 → 원고). 표 구조를 통째로 바꾸는 것처럼 다시 빌드가 꼭 필요하면 먼저 사용자에게 저장을 부탁하고 그 저장본을 정본으로 삼는다.
  **`start` 가 이것을 막는다**(2026-10-17, 같은 지적 재발): 이 인스턴스 창에 같은 파일이나 `_YYMMDD_NN` 만 다른 판이 떠 있으면 「열지 않음: 같은 문서가 이미 에디터에 떠 있다」로 멈춘다(`--force` 로도 넘지 않는다). 이 메시지를 보면 `--reopen` 을 붙이지 말고 `run` 으로 돌아간다. `--reopen` 은 사용자가 다시 열라고 했거나 위의 저장본 기반 다시 빌드일 때만. 다른 문서는 막지 않는다.
  사례: 2026-10-05 과정안을 열어 둔 채 원고를 세 번 고쳐 다시 빌드하는 사이 사용자는 에디터에서 평가 방법 칸을 줄이고 자간을 좁히고 있었다. 파일과 에디터가 갈라졌고 `start` 가 멈췄다. 고칠 것을 `find_replace`, `set_cell` 배치 하나로 에디터에 옮겨 사용자 편집을 지켰다.
- ⚠ **`set_cell` 에 `keep_style: true` 를 주면 새로 넣는 모든 줄이 그 칸 «첫 글자»의 글자 모양을 물려받는다**(2026-10-05). 첫 줄만 굵게 해 둔 칸(「[활동 1] …」)을 통째로 바꾸자 칸 전체가 굵어졌다. 칸을 바꾼 뒤 `format_text {at: 칸, bold: false}` 로 전체를 풀고 제목만 다시 굵게 하거나, 처음부터 바꿀 줄만 `find_replace` 로 고친다.
- 🔴 **각주가 달린 문단에서 `find_replace`로 각주보다 앞쪽에 글을 넣거나 빼면 각주 표시가 옛 글자 위치에 남아 엉뚱한 낱말 뒤로 밀린다**(2026-10-23 가이드북 2부 합본, 연결어 보강 뒤 31곳). 글은 밀리는데 각주는 같은 글자 번호에 남는다(「웹앱(Web App)」의 각주가 「… 학생은 독서량」 뒤로). 오류 없이 지나가므로 고친 뒤 옛 판과 각주 바로 앞 글을 대조해야 드러난다. 각주가 많은 문서를 고칠 때는 XML 글 조각 안에서 바꾸는 빌더(예: 가이드북 `파트2/_apply_xml.py`)를 쓰고, `_fn_anchor_diff.py <옛 판> <새 판>`으로 대조한다. 밀린 것은 `_fn_restore.py`로 되돌린다. 같은 날 `image --replace` 는 그림을 바꾸지 않고 새 문단에 하나 더 넣었다(바꾸려면 BinData 파일만 갈아 끼운다).
- ⚠ **`$E run` 을 확인 명령과 한 줄에 섞지 않는다**(같은 날). 배치를 다시 실행하면 `find_replace` 가 바꾼 글을 다시 잡을 수 있다(「평가(형성평가)」 → 「평가(형성평가))」가 또 걸린다). 시간 초과로 백그라운드에 넘어간 `run` 은 늦게라도 적용되므로 `cli.mjs run` 프로세스가 남았는지 보고 의도하지 않은 것이면 끝낸다. 확인은 `outline`, `text`, `state` 로만 한다.
- 수정한 뒤에는 "화면에 반영했다"고만 말하지 말고 무엇을 바꿨는지 한 줄로 적는다. 사용자는 Ctrl+Z 로 Claude의 배치 하나를 통째로 되돌릴 수 있다.

## 3. 편집 명령

`$E run <ops.json>` 또는 `echo '<JSON>' | $E run -`. 배열 하나가 **트랜잭션 하나, undo 1스텝**이고, 하나라도 실패하면 배치 전체가 되돌려진다.
op 는 네 가지다. **먼저 `tool` 을 쓰고, 도구에 없는 일만 `doc` 으로 내려간다.**

| 모양 | 뜻 |
|------|----|
| `{"tool": "fill_by_label", "args": {"label": "담당 부서", "text": "과학부"}}` | 편집 도구 36종(`editor/plugin/lib/doc-tools.js`, 형제 프로젝트 hwpx에디터기반AI 에서 가져옴). 도구마다 스냅샷을 떠서, 실패하거나 셀 안 표가 사라지면 되돌리고 쪽수가 바뀌면 결과에 `pages` 경고를 싣는다 |
| `{"doc": "insertText", "a": [0, 14, 5, "글"]}` | WASM `HwpDocument` 메서드. 객체 인자는 JSON 문자열로 바뀌어 들어가고, JSON 반환은 파싱돼 나온다 |
| `{"m": "PutFieldText", "a": ["기안자", "홍길동"]}` | 한컴 웹한글컨트롤 호환 메서드(`@rhwp/hwpctrl`, 484개 중 339개 구현) |
| `{"run": "BreakPara"}` | HwpCtrl Run 액션 |

### 편집 도구 36종 (좌표: 문단 `p12`, 표 `T1`(본문 표만 문서 순서로), 셀 `T1r2c1`, 행 `T1r0`, 열 `T1c0`)

`$E outline` 이 이 좌표가 붙은 개요를 준다(스타일, 병합, 누름틀, 메모 위치, 머리말/꼬리말, 쪽수). 인자 전체는 `$E tools`.

- 읽기: `read_document`(from_para, to_para), `search_text`(query) — 위치와 앞뒤 문맥
- 문단: `replace_paragraph`(para, text, keep_bullet, keep_style), `insert_paragraphs`(after_para, texts[]), `delete_paragraphs`, `find_replace`(find, replace, **expected_count**, keep_width)
- 표: `set_cell`, **`fill_by_label`**(label, text, direction, occurrence — 좌표를 몰라도 라벨 옆 칸을 채운다), 행과 열 넣기/지우기, `merge_cells`, `split_cell`, `table_props`(page_break, repeat_header), `table_formula`(=SUM(B2:B5)), `create_table`(after_para, rows[][]), `delete_table`(table — 본문 표 `T5`, **표 속 표 `T3r1c0/T1`**: T3 의 r1c0 칸 안 첫째 표. 2026-10-17 엔진 패치 `cell-table-delete` 로 칸 안 표도 지운다. 표를 담던 칸 문단은 빈 문단으로 남으니 걷으려면 `delete_cell_paragraphs {cell, only_empty:true}`. 지운 뒤 바깥 표 높이는 저절로 줄어든다)
- 서식: `format_text`(at, text?, bold, size_pt, color …), `format_paragraph`(align, line_spacing, keep_with_next, page_break_before …), `apply_style`, `set_list`(number | bullet | none)
  - 🔴 **`format_paragraph`의 `left_margin_pt`, `indent_pt`, `space_before_pt`, `space_after_pt`는 pt 그대로 넘긴다**(15pt → 15, 내어쓰기 10pt → -10). 2026-12-24 전에는 환산 없이 넘겨 값 X가 X/200 pt였고, 그동안 「pt × 200을 넘긴다」는 우회법을 썼다. **우회값(3000, -2000 같은 수)이 남은 옛 스크립트는 200배가 되니 pt로 고쳐 쓴다.** 저장본의 `<hp:default>` 쪽 값이 pt × 200, `<hp:case>` 쪽이 pt × 100(HWPUNIT)이다
  - 표 바로 뒤 문단(`create_table`이 만드는 빈 문단)의 위 간격은 한/글에서도 거의 반영되지 않는다(16pt를 줘도 약 1px, 2026-12-24 한/글 PDF 실측). 표 아래를 띄우려면 그다음 문단에 준다
  - 표 번호는 캡션이 없는 표도 차지한다(표 셋 중 둘째, 셋째에만 캡션을 달면 「표 2」, 「표 3」. 한/글도 같다)
  - `run(ops, { quiet: true })`(플러그인 직접 호출): 실패해 되돌린 경우 사용자 화면의 「명령을 완료하지 못했습니다」 알림을 띄우지 않는다. 오류는 그대로 던진다. 사람이 화면을 보는 중에 API가 명령을 보내는 경우에 쓴다
  - `pageSvg(page)`(플러그인 직접 호출, 쪽 번호는 1부터): `{ page, pages, svg }`. 조판된 쪽을 SVG로 돌려준다. `outline`으로는 알 수 없는 줄 꺾임과 쪽 넘김을 볼 때 쓴다. 터미널에서는 `run`에 `{"doc": "renderPageSvg", "a": [0]}`(0부터)을 줘도 같다
- ⚠ **`{"run": "Undo"}`는 `null`만 돌려주고 되돌리지 않는다**(2026-10-07 실측, `format_text` 30pt 뒤). 되돌릴 때는 원래 값을 원본 hwpx의 `charPr height`(또는 `getCharPropertiesAt`)로 읽어 같은 도구로 다시 넣고, `getCharPropertiesAt`로 확인한다
- 문서 요소: `set_header_footer`(글만), `add_footnote`, `set_field`(누름틀)
  - `add_footnote` 는 표 칸 안에도 단다(2026-10-19): `para` 대신 `table`(T1 형식), `row`, `col` 을 주고, `after` 를 생략하면 칸 끝. 새 각주는 문서에 각주가 있으면 그 모양을, 없으면 「각주」 스타일(보통 9pt)을 따른다(종전에는 커서 글자모양 10pt). 엔진 패치 `fn-insert-*`, wasm `insertFootnoteInCell` 이 돌려주는 `noteControlIdx` 는 각주 글 함수에 표를 담은 문단 번호와 함께 넘기는 가짜 컨트롤 번호다
- **플러그인이 더한 것**(2026-10-02, 가이드북 세션 수정 요청):
  - `clone_table`(model, after_para, rows) — 문서에 있는 표(그림 상자, 예시 프롬프트 상자)를 본보기로 복제하고 칸 글만 바꾼다. 테두리, 칸 크기, 글자 모양이 본보기와 같다. `rows` 의 `null` 칸은 본보기 글 그대로, 칸 안 그림도 복제된다(바꾸려면 `image … --replace`). `create_table` 로 만들면 글자 크기가 문서와 달라진다
  - **표 속 표 좌표** `T15r0c0/T1r0c0`(바깥 칸 안 첫째 표의 0행 0열, `/` 로 더 깊이) — `format_text` 의 at, `set_cell` 은 `table:"T15r0c0/T1"` + row, col. `search_text` 가 이 좌표와 문맥을 돌려준다(종전에는 문단 번호와 빈 문맥). 칸 서식은 유지된다
  - `delete_cell_paragraphs`(cell, from_para?, to_para?, only_empty?) — **칸 안 문단 지우기**(2026-10-17). `delete_paragraphs` 는 본문 문단만 지운다. `cell` 은 `T3r1c0` 이나 표 속 표 좌표, 번호는 칸 문단 번호(0부터). 그림 아래 빈 줄처럼 빈 문단만 걷을 때는 `only_empty: true`. 번호 없이 부르면 칸 문단 목록을 오류로 돌려준다. 그림이나 표가 든 문단은 지우지 않고, 칸에는 문단 하나가 남는다. 다른 세션이 「칸 안 문단을 지우는 도구가 없다」며 사용자에게 Backspace 를 부탁한 일로 넣었다 — **도구 목록에 없어도 `doc` 경로(아래 표의 칸 메서드)로 되는지 먼저 보고, 사용자에게 손 편집을 넘기지 않는다**
  - `insert_paragraphs` 를 **글 없는 문단(빈 문단, 표 문단) 뒤에** 하면 새 문단 글자 모양을 앞뒤 15문단의 같은 문단 모양 본문이 가장 많이 쓰는 것으로 맞추고 `style` 로 알린다(빈 문단의 소제목 12pt 를 물려받았다). 글 있는 문단 뒤는 종전대로 그 문단을 따른다

도구에 들어 있는 안전장치: 글머리 기호 보존(keep_bullet), 마크다운 기호 제거, 빨간 작은 안내 문구 자리에 채우면 검은 본문 서식으로 돌리기, 셀 안 표가 든 셀 통째 교체 거부.
`set_header_footer` 의 쪽 번호는 글 안에 `{쪽}`(현재 쪽), `{전체쪽}`(총 쪽수)으로 쓴다(「- {쪽} -」 → 한/글 2024 에서 「- 1 -」「- 2 -」, 2026-10-17 실측). 「쪽 번호」라는 글자를 그대로 쓰면 거부한다. 자리별 마당(가운데, 오른쪽, 굵게+밑줄)은 아래 `doc` 경로의 `applyHfTemplate` 로 넣는다(5절).

`$E inspect` 는 문서 종류(공문, 계획서, 보고서, 가정통신문)를 알아내 날짜, 시간, 금액, 개인정보 표기를 검수하고, `$E slots` 는 아직 안 채운 칸을 좌표로 준다. 양식을 채운 뒤에는 둘 다 돌린다.
`$E goto T1r2c1` 은 사용자 화면의 커서를 그 자리로 옮기고 글자를 선택한다 — "여기를 고쳤다"를 보여 줄 때만 쓴다. ⚠ 이동 직후 키보드로 바로 치면 첫 글자가 먹히고 선택이 바뀌지 않았다(2026-09-25 실측). 사용자에게 "선택된 글자를 바꿔 치라"고 안내하지 않는다.

### 빌더와 에디터 (2026-10-18)

빌더(scripts/*.py, md2hwpx)와 에디터(도구 36종, WASM 메서드)는 서로의 일을 다리 셋으로 넘겨받는다.

| 하려는 일 | 쓰는 것 |
|-----------|---------|
| 에디터 도구를 화면 없이 파일에 쓰기(스크립트, 일괄 처리) | `node editor/apply_ops.mjs <문서> <작업.json 또는 -> -o <결과.hwpx> [--keep-going]`. 작업 JSON 은 `run` 과 같고(`tool`, `doc`), 하나라도 실패하면 결과를 쓰지 않는다. `m`, `run`, `image` 는 화면이 있어야 해서 거부한다(그림은 빌더의 `insert_image_at`). 도구 목록은 `--tools` |
| 열린 문서에 빌더 기능(차트, 도장, 메모, 칸 수식) 넣기 | `$E builder <스크립트> <인자… {in} … {out}>`. 화면 문서를 먼저 저장해 `{in}` 으로 넘기고, 결과 `{out}` 을 새 판으로 다시 연다. 에디터의 Ctrl+Z 기록은 여기서 끊기니 되돌리려면 `$E builder --undo`(직전 문서를 새 판으로 다시 연다) |
| 원고(md)에서 바로 에디터로 | `$E start 원고.md [--theme ink|--accent #색|--design] [--template report] [--no-layout] [--rebuild]`. md2hwpx(디자인 옵션이 있으면 md2hwpx_design)로 만들어 연다 |

`builder` 예(스크립트 이름만 주면 `scripts/` 에서 찾는다):

```bash
$E builder chart_hwpx.py {in} {out} --data 자료.json --type bar --anchor "월별 일정"
$E builder seal_hwpx.py {in} {out} --image 도장.png --anchor "(인)"
$E builder add_review_memo.py {in} {out} --memos 메모.json
$E builder add_equation.py {in} --output {out} --script "{a} over {b}" --table 2 --row 1 --col 0
```

에디터에만 있는 것(도구 36종의 표 칸 병합, 열 너비, 캡션, 각주, 행 복제, 정규식 바꾸기 등)은 `apply_ops.mjs` 로 빌더 흐름에서 쓴다. 빌더에만 있는 것 중 양식 복제(F/H)와 시험지(J)는 문서를 새로 짜는 일이라 다리에 넣지 않았다.

### 그림 넣기 `$E image <그림 파일> [좌표] [--end] [--replace] [--width mm] [--desc 설명] [--wrap 배치 [--align 정렬] [--x mm] [--y mm] [--page]]`
**칸 그림 바꾸기는 `--replace`**(2026-10-02): 그 칸의 그림을 모두 지우고 그림이 남긴 빈 문단을 걷은 뒤 넣는다. 글이 없는 칸(그림 상자)은 빈 문단을 모두, 글이 있으면 그림이 있던 문단만 걷는다. 결과의 `replaced` 가 지운 그림 수다
에디터를 닫지 않고 그림을 넣는다(2026-09-27 추가, 되돌리기 한 번). 좌표(`p12`, `T2r0c0`)를 주면 그 문단이나 칸의 앞, `--end` 면 끝에 넣고, 없으면 사용자 커서 자리에 넣는다. PNG, JPEG, GIF, BMP.
폭을 안 주면 원본 픽셀 크기를 쓰되 본문 150mm, 칸은 칸 폭을 넘지 않게 줄인다. 본문 그림은 글자처럼 취급으로 들어간다.
칸 좌표(`T2r0c0`)에 넣으면 칸 문단 안에 글자처럼 취급 그림으로 들어가고 표 높이가 함께 맞춰진다(엔진 패치 `cell-pic-inline-*`, 약속값 `paperOffsetXHu = -2147483648`). 스튜디오의 끌어 놓기는 여전히 칸 위에 뜬 그림으로 넣는다. `run` 의 `insertPicture` 는 그림 바이트를 넘길 수 없어 쓰지 않는다.
**글자처럼 취급하지 않는 그림은 `--wrap`**(2026-10-19, 본문만): `--wrap square`(어울림, 글이 그림 둘레로 흐름), `topbottom`(자리 차지), `behind`(글 뒤로), `front`(글 앞으로). `--align left|center|right` 로 단 안 가로 정렬, `--x`, `--y`(mm)로 기준에서 떨어진 거리를 준다. 기준은 기본이 문단(세로)과 단(가로)이고 그림이 쪽 안에 머문다. `--page` 를 주면 세로, 가로 모두 **쪽(본문 영역)** 기준으로 놓고 겹침을 허용한다(워터마크, 도장 자리). 문단을 나누지 않고 좌표 문단의 앞(`--end` 면 끝)에 붙인다. 칸 좌표에 주면 거부한다. 예: `$E image 사진.png p12 --wrap square --align right --width 40`, `$E image 바탕.png p0 --wrap behind --page --x 150 --y 20`. 한/글에서 열어 어울림 그림 옆으로 글이 흐르고 글 뒤 그림이 그 자리에 놓이는 것을 확인했다.

### WASM 직접 호출과 HwpCtrl

**위치는 추측하지 않는다. 먼저 읽는다.** 문단 번호는 0부터, 구역도 0부터다. 글자 오프셋은 문단 안 글자 수 기준이다.

⚠ **서식 JSON 을 문자열로 미리 만들어 넘길 때는 공백을 빼라**(2026-10-02 실측). rhwp 의 `json_str` 은 `"headType":"Bullet"` 처럼 쌍점 뒤 공백이 없는 꼴만 찾아, 파이썬 `json.dumps` 기본값(`": "`)으로 만든 `applyParaFormatInCell` 인자는 문자열 키(`headType`, `alignment` 등)가 **오류 없이 무시된다**(숫자 키는 적용됨). `separators=(",", ":")` 를 주거나, 객체 그대로 넘겨 CLI 가 직렬화하게 한다. **같은 날 수정**: 플러그인이 `{`, `[` 로 시작하는 JSON 문자열 인자를 공백 없이 다시 직렬화한다. 글을 받는 메서드(이름에 Text, Html, search, replace, Field, memo, caption)는 건드리지 않는다(빌드가 매개변수 이름을 지워 `_json` 으로는 못 가린다). 표 칸에 글머리표를 다는 값은 본문 예시 프롬프트 상자와 같은 `{"headType":"Bullet","numberingId":1,"paraLevel":0}` 이다.

```json
[{"doc":"getParagraphCount","a":[0]},
 {"doc":"getStructure","a":["summary"]},
 {"doc":"searchText","a":["준비물",0,0,0,true,false,true]},
 {"doc":"getParagraphLength","a":[0,14]},
 {"doc":"getTextRange","a":[0,14,0,50]}]
```

### 자주 쓰는 메서드 (시그니처 전체: `editor/.build/rhwp/pkg/rhwp.d.ts`, 439개)

| 목적 | 호출 |
|------|------|
| 쪽 수, 문단의 쪽 | `pageCount()`(`getPageCount` 는 없다), `getPageOfPosition(sec, para)` → `{page}`(0부터) |
| 글 넣기 | `insertText(sec, para, offset, text)` |
| 글 바꾸기 | `replaceText(sec, para, offset, length, newText)` / `replaceAll(query, newText, caseSensitive)` |
| 글 지우기 | `deleteText(sec, para, offset, count)` |
| 문단 나누기 | `splitParagraph(sec, para, offset)` — 새 문단을 만들 때. 줄바꿈 문자를 insertText 에 넣지 않는다 |
| 글자 서식 | `applyCharFormat(sec, para, start, end, {bold, italic, underline, strikethrough, fontSize, textColor, fontId, ...})` |
| 문단 서식 | `applyParaFormat(sec, para, {alignment, lineSpacing, indent, marginLeft, spacingBefore, spacingAfter, keepWithNext, pageBreakBefore, ...})` |
| 스타일 | `getStyleList()` → `applyStyle(sec, para, styleId)` |
| 표 | `createTableEx({sectionIdx, paraIdx, charOffset, rowCount, colCount, treatAsChar})`, `insertTextInCell(sec, parentPara, controlIdx, cellIdx, cellPara, offset, text)`, `insertTableRow`, `mergeTableCells` |
| 칸 안 문단 | 나누기 `splitParagraphInCellByPath(sec, ppi, pathJson, offset)`, 합치기 `mergeParagraphInCell(sec, ppi, ctrl, cell, cellPara)`, 범위 지우기 `deleteRangeInCellByPath(sec, ppi, pathJson, 시작문단, 시작위치, 끝문단, 끝위치)` — pathJson 은 `[{"controlIndex":0,"cellIndex":3,"cellParaIndex":0}]`. 빈 문단 지우기는 `delete_cell_paragraphs` 도구가 낫다 |
| 서식 있는 덩어리 | `pasteHtml(sec, para, offset, html)` — 첫 블록은 대상 문단에 이어 붙고, 목록은 글머리표 문단이 된다. 새 덩어리는 빈 문단을 만든 뒤 그 앞머리에 붙인다 |
| 필드 | `{"m":"GetFieldList"}`, `{"m":"PutFieldText","a":[이름,값]}`, `setFieldValueByName(name, value)` |
| 본문 전체 | `$E text` (표 셀 포함 UNICODE 텍스트) |

글자 서식 키 전체: bold italic underline strikethrough fontSize fontId textColor shadeColor underlineType underlineColor
outlineType shadowType shadowColor shadowOffsetX shadowOffsetY strikeColor subscript superscript emboss engrave emphasisDot
underlineShape strikeShape kerning fontIds ratios relativeSizes.
문단 서식 키 전체: alignment lineSpacing lineSpacingType indent marginLeft marginRight spacingBefore spacingAfter headType
paraLevel numberingId widowOrphan keepWithNext keepLines pageBreakBefore fontLineHeight singleLine autoSpaceKrEn
autoSpaceKrNum verticalAlign englishBreakUnit koreanBreakUnit borderConnect borderIgnoreMargin tabAutoLeft tabAutoRight.
(출처: rhwp `src/document_core/helpers.rs` 의 parse_char_shape_mods, parse_para_shape_mods. 실측 확인은 bold 만.)

### 요청 → 명령 사전 (KS X 6101 기능 목록 기준, 2026-09-25 한컴 렌더로 실측)

| 사용자 요청 | 표준 | 명령 | 결과 |
|------|------|------|------|
| 제목이 쪽 끝에 혼자 남지 않게 | `keepWithNext` (표 78) | `applyParaFormat(s, p, {"keepWithNext": true})` | 속성 적용 확인 |
| 이 문단부터 새 쪽 | `pageBreakBefore` | `applyParaFormat(s, p, {"pageBreakBefore": true})` | 한컴 통과. ⚠ 바로 앞 빈 문단이 이전 쪽을 넘치면 **빈 쪽이 생긴다** — 적용 전후 `pageCount` 를 비교하고, 늘어난 쪽이 비었으면 사용자에게 알린다(빈 문단 제거 방법은 미실측) |
| 문단이 쪽에서 안 쪼개지게 | `keepLines`, `widowOrphan` | `applyParaFormat` 같은 이름 키 | 미실측 |
| 표 제목 행을 쪽마다 반복 | `tbl@repeatHeader` (표 194) | `setTableProperties(s, 표문단, 컨트롤, {"repeatHeader": true})` | 한컴 통과 |
| 표를 행 경계에서만 나누기 | `tbl@pageBreak` | 같은 함수 `{"pageBreak": 2}` — 값 체계가 표준과 다르다: **0 나누지 않음, 1 셀 단위, 2 행 경계** | 속성 적용 확인 |
| 그림 표가 쪽 아래로 넘쳐 각주와 겹침(나누지 않음 + 쪽 영역 제한 꺼짐) | `pos@treatAsChar` | 같은 함수 `{"treatAsChar": true}` — 통째로 다음 쪽으로, 글 순서 유지 | 한컴 통과(2026-10-19 가이드북 3장 그림 3-2). ⚠ `{"restrictInPage": true}`(쪽 영역 안으로 제한)만 켜면 한/글은 그림만 다음 쪽 맨 위로 보내고 뒤 글을 앞 쪽에 먼저 흘려 글 순서가 그림과 뒤바뀐다(에디터도 2026-10-20 부터 같게 그린다) |
| 표 캡션과 번호 | `caption` + `autoNum` (§10.9.2.5) | 같은 함수 `{"hasCaption": true, "captionDirection": 2}` (0 왼쪽, 1 오른쪽, 2 위, 3 아래) → "표 N" 자동 번호 | 한컴 통과. 캡션 제목 글자 넣기는 미실측 |
| 책갈피 | `bookmark` | `addBookmark(s, p, offset, 이름)`, `getBookmarks()` | 적용 확인 |
| 수식 | 부속서 I | `insertEquation(s, p, offset, "a over b", 1000, 0)` (글자 크기 HWPUNIT, 색 0) | 한컴 통과 |
| 머리말/꼬리말 글 | `header`/`footer` | `createHeaderFooter(s, isHeader, 0)` → `insertTextInHeaderFooter(s, isHeader, 0, 0, offset, 글)` | 한컴 통과 |
| 머리말/꼬리말 쪽 번호, 총 쪽수 | `autoNum` PAGE, TOTAL_PAGE | 마당: `applyHfTemplate(s, isHeader, 0, 2)` (1 왼쪽, 2 가운데, 3 오른쪽 쪽 번호, 6~8 은 굵게+밑줄). 글 사이: `insertTextInHeaderFooter` 뒤 `insertFieldInHf(s, isHeader, 0, 문단, offset, 1)` (1 쪽 번호, 2 총 쪽수) | 한컴 통과("전체 4쪽", 가운데 "2"). rhwp 0.8.6 은 이 필드를 저장 시 버리지만 이 스킬은 되살린다 — Rust 가 있으면 패치 빌드한 WASM 이, 없으면 `save` 의 보정이. 파일 이름 필드(3)는 아직 저장되지 않는다 |

표 위치 찾기: `searchText(표 안 글자, 0,0,0, true,false, true)` 의 `cellContext.parentPara`, `ctrlIdx` 가 `setTableProperties` 의 둘째, 셋째 인자다.

## 4. 에디터 모드에서 하지 않는 일

에디터 모드는 **실시간 편집만** 한다(사용자 결정, 2026-09-25). rhwp API 가 없는 아래 작업은 에디터에서 흉내 내지 않는다.
요청이 오면 "에디터 모드에서는 안 되는 작업"이라고 알리고, 사용자 동의를 받아 `$E save` → `$E stop` 후 기존 워크플로로 처리한다.

| 작업 | 기존 워크플로 |
|------|---------------|
| 새 문서를 템플릿으로 생성 | A (md2hwpx, build_hwpx) |
| 양식 복제, 양식 부분 추출 | F, H |
| 문서 병합 | I |
| 시험지 생성 | J |
| 첨삭 메모 삽입 | N |

rhwp 저장본은 기존 스크립트가 그대로 받는다(왕복 보존력 실측: 22쪽 픽셀 차이 0%, 필드, 표, 그림 개수 동일).

## 5. 저장

- **저장할 때마다 새 판을 만든다**(사용자 지시 2026-09-25). `$E save` → 원본과 같은 폴더에 `<이름>_<YYMMDD>_<NN>.hwpx`.
  원본 이름 끝의 `_YYMMDD`, `_YYMMDD_NN` 은 떼고 오늘 날짜의 최대 순번 + 1 을 붙인다(스킬 `build_version.py` 와 같은 규칙).
  예: `제출_문항1-2_…_임세범_260921.hwpx` → `…_임세범_260925_01.hwpx`, `_02`, `_03` …
- 이미 있는 파일은 어떤 경우에도 덮어쓰지 않는다(`$E save <경로>` 로 지정해도 같다). 원본도 그대로 둔다.
- **`$E save`(경로 없이) 뒤에는 화면 Ctrl+S 와 다시 열기도 새 판을 쓴다**(2026-10-02, 사용자 선택 「새 판으로」). 세션의 연결 원본이 새 판으로 옮겨진다. 경로를 준 `$E save <경로>` 는 내보내기라 연결을 바꾸지 않는다. 종전에는 처음 연 파일에 묶여 판을 올릴 때마다 `start` 로 다시 열어야 했다.
- 저장 전에도 `~/.claude/cache/hwpx-editor/latest.hwpx` 는 Claude 수정 때마다, 사용자 편집은 입력이 멎고 20초 뒤 워커에서 갱신된다(검증용 사본).
- 저장본은 기존 검증 도구를 그대로 쓴다: `verify_hwpx.py --result`, 모양은 `python scripts/rhwp_convert.py pdf <저장본> <out.pdf>` 로 확인.
- 끝나면 `$E stop`.
- ⚠ **사용자가 에디터 화면에서 저장하면(Ctrl+S, 저장 단추) 대화상자 없이 연결된 원본에 덮어쓴다**(사용자 지시 2026-09-29, 한글의 Ctrl+S 와 같게).
  위 새 판 규칙은 `$E save` 에만 걸린다. 세션에서 처음 덮어쓰기 전에 원본을 `<작업 공간>/backup/<YYYYMMDD_HHMMSS>_<이름>` 에 한 번 남긴다.
  호스트 페이지가 스튜디오에 파일 핸들 흉내를 붙이고(`host.js bindSourceHandle`), 서버 `/api/save-source` 가 쪽 번호 보정 뒤 원본에 쓴다(hwpx 만. hwp 원본은 종전대로 대화상자).
  「다른 이름으로 저장」은 대화상자에서 고른 자리에 쓴다 — 그때는 파일 이름만 남으므로 경로가 필요하면 사용자에게 묻는다. **어디에 무엇을 저장했는지는 `$E log` 로 본다.**

### 큰 문서: 그림 축소 보기(2026-09-29)

- **150MB 넘는 hwpx 는 그림만 줄인 사본을 연다**(`HWPX_EDITOR_PROXY_MB` 로 기준을 바꾸고, 0 이면 끈다). 200KB 넘는 그림을 긴 변 1,200px JPEG(품질 80)로 바꾼다(`editor/image_proxy.py`, Pillow). 화면 위 문서 이름 옆에 「그림 축소 보기(저장하면 원본 그림으로)」가 뜬다.
  실측: 한국문화 교재 통합본 567MB(그림 486장, 624MB) → 58MB, 412장 축소, 16초. 두 번째부터는 원본 크기와 수정 시각으로 캐시해 바로 연다. 앱 창 열기 14초, 편집 한 번 약 5초(스냅샷이 문서 전체를 올린다), 저장 25초.
- **저장(`$E save`, 화면 Ctrl+S 모두)은 줄인 그림을 원본으로 되돌린다**(`editor/image-proxy.mjs restoreImages`). rhwp 는 저장할 때 그림 id 를 새로 매기므로(image902 → image116) 이름이 아니라 sha1 로 짝을 짓고, 원래 확장자와 media-type 도 되돌린다. 사용자가 새로 넣은 그림은 그대로 남는다.
  원본 그림은 열 때 떠 둔 `<작업 공간>/proxy-orig.hwpx` 에서 가져온다 — 화면 저장을 한 번 하면 원본 파일의 그림 이름이 바뀌기 때문이다. 시험: 두 번 연속 화면 저장 뒤에도 그림 486장의 바이트가 원본과 같고, 한글에서 원본과 같은 133쪽으로 열린다.
- 이유: 서버가 문서를 base64 문자열 하나로 보내는데 567MB 는 V8 문자열 상한(약 5.4억 자)을 넘어 `/api/doc` 이 실패했고, 화면은 오류 없이 90초를 기다렸다. 엔진은 원본도 열지만(0.9초) 메모리를 3GB 가까이 쓴다(wasm32 상한 4GB).
- 작업 공간이 문서 하나에 1GB 남짓 는다(proxy-orig, proxy, 화면 저장 백업). `start` 가 7일 넘게 쓰지 않은 다른 인스턴스 폴더를 지운다(서버가 떠 있으면 남긴다). WebView2 프로필은 인스턴스마다 두지 않고 `~/.claude/cache/hwpx-editor/webview` 하나를 함께 쓴다(2026-10-08 — 세션마다 60~400MB 프로필이 쌓여 130개 9.3GB 였다).
- 🔴 **`studio.getDocumentState()` 는 부를 때마다 문서 전체를 내보내 해시를 구한다**(58MB 문서에서 1.3초 넘게). 호스트가 이것을 매초 불러 주 스레드가 쉬지 못했고, 화면 안의 모든 요청이 수십 배 늦었다(10MB wasm 받기 9초, 문서 받기 43초. 일반 Edge 에서는 0.07초, 0.7초). 그래서 host.js 는 편집 카운터가 바뀔 때만 이것을 부른다. 반복 호출에 쓰지 않는다.

### 작업 기록 `$E log [N | --all]`

`~/.claude/cache/hwpx-editor/editor-log.jsonl` 에 **비우지 않고 쌓인다**(`changes.jsonl` 은 start 때마다 비우는 「읽지 않은 편집」 큐라 기록이 되지 못한다).
남는 것: 시작(파일 경로) / 불러옴(한글 줄 배치 적용, 캐시, 더미만 걷음 — 표가 겹칠 수 있다, 저장된 줄 배치 그대로) / 편집(사용자와 Claude, 바뀐 좌표, 커서) /
저장(Claude 는 전체 경로, 사용자 화면 저장은 파일 이름과 크기) / 다른 파일 열기 / 오류 / 종료.
화면 저장은 호스트 페이지가 iframe 의 `FileSystemFileHandle.createWritable` 과 `showOpenFilePicker` 를 감싸 잡는다(스튜디오는 저장 이벤트를 내보내지 않는다).
"뭘 저장했지", "아까 뭘 고쳤지" 같은 물음에는 이것부터 본다.
**디버깅용으로 더 남는 것**(2026-10-17, KTX 표 잘림을 기록으로 못 짚어 판마다 파일을 열어 찾은 뒤 넣었다):
- 불러옴 줄의 `[엔진 xxxxxxxxxxxx]` — 그 창이 쓰는 WASM 지문(`studio-dist/node/rhwp_bg.wasm` sha256 앞 12자). 옛 창과 새로 빌드한 창을 가린다
- 불러옴 아래 `· 표 높이 T3/칸1/T1 3×2 9000 → 1560` — 열 때 표 높이 보정(rhwp_layout)이 바꾼 표마다 이름(본문 `T번호`, 표 속 표는 `/칸<XML 순서>/T번호`), 크기, 전후 높이(HWPUNIT). 값이 이상하면 여기부터 본다
- `Claude 명령 N개` 아래 op 마다 한 줄(도구와 인자, `doc.메서드(인자)`, 그림은 base64 대신 크기)과 `→ 결과`(400자까지). 실패한 배치도 남는다
- 스킬 빌드 단계(`fix_namespaces.py` → `rhwp_convert.apply_layout`)의 표 높이 보정은 에디터 밖에서 일어나므로 `~/.claude/cache/hwpx-editor/build-log.jsonl` 에 따로 쌓인다(파일 경로, 엔진, 바뀐 표 높이). 에디터를 열기 전에 들어간 값의 출처는 여기서 찾는다

### 메모 보기, 달기, 고치기, 지우기 `$E memos` (2026-10-06, 10-27, plugin/memo-panel.ts)

문서에 달린 메모(한/글의 검토 메모)를 사용자와 Claude 가 함께 보고 다룬다.
- 달기: 사용자는 오른쪽 클릭 「새 메모」, Claude 는 `$E memos add <p12|T1r2c1|T1r2c1/T1r0c0> <본문> [--at 걸 글] [--author 이름]`(표 속 표는 `/` 로 잇는다. `--at` 은 칸의 모든 문단에서 찾는다. `--at` 이 없으면 문단 전체(칸은 첫 문단), 작성자 기본 Claude, 본문의 `\n` 은 줄바꿈).
- 서식: 카드가 메모 본문의 글자 모양을 그대로 보여 준다. 「고치기」 칸의 단추나 Ctrl+B, I, U 로 굵게, 기울임, 밑줄, 취소선, 글자색을 준다. Claude 는 `$E memos format <번호> [--at 글] [--bold] [--italic] [--underline] [--strike] [--no-bold ...] [--color #rrggbb]`.
- 고치기, 지우기: 패널 카드에 마우스를 올리면 「고치기」(카드 안에서 고침, Ctrl+Enter 저장, Esc 취소), 「지우기」. Claude 는 `$E memos edit <번호> <본문>`, `$E memos del <번호>`.
  지워도 **걸린 글은 남는다**(메모 시작, 끝 표식과 본문만 걷는다, `patches/memo-crud-*.rs`). 넷 다 스냅샷 하나라 Ctrl+Z, `$E undo` 한 번으로 돌아온다. 작성자와 작성 일시는 고쳐도 그대로다.
  검증(2026-10-27, 개발 폴더 `lab/claude-memocrud.rs`): 실제 문서 넷의 메모 163개(칸 안, 본문, 10문단에 걸친 메모)를 하나씩 지우고 저장해 다시 열면 나머지 메모(본문, 걸린 글, 작성자)와 문서 글이 그대로이고 문단 위치표가 다시 연 것과 같다. 글자마다 글자 모양 번호도 원본과 같다(메모 표식만 든 run 은 사라진다). 지우고 고친 판을 한/글로 열어 다시 저장하면 한/글도 메모를 지운 수만큼 적게 읽고, 고친 본문이 보이며, 나머지 메모는 원본과 같다(쪽수 같음). 화면까지 다시 볼 때는 `node editor/tests/memo_crud_e2e.mjs <메모 든 문서 사본>`(창 없이 cli 셋, 패널 단추 둘, 되돌리기, 저장본 다시 열기).
- 여러 메모를 한꺼번에 다는 일(학생 작품 첨삭)은 여전히 워크플로 N 이 맞다.

- 화면: 메모가 있는 문서를 열면 오른쪽에 메모 패널이 저절로 열린다(작성자, 날짜, 쪽, 걸린 글, 본문). 본문에서는 걸린 글이 노란 바탕으로 칠해지고 끝에 번호 표가 붙는다.
  패널의 메모를 누르면 걸린 글 앞으로 커서와 화면이 가고, 번호 표를 누르거나 커서가 걸린 글에 들어가면 패널의 그 메모가 강조된다. 도구 모음 「메모 N개」 단추로 숨기고 다시 연다(숨긴 것은 기억한다).
- Claude: `$E memos` 가 문서 순서로 번호, 좌표(`p12`, `p19-p20`, `T3r1c2`, 표 속 표는 바깥 칸 + 「안쪽 표」), 쪽, 작성자, 날짜, 걸린 글, 본문을 준다. `$E memos 4` 는 4번 메모가 걸린 글로 사용자 화면을 옮긴다. 번호는 패널 번호와 같다.
  사용자가 「메모 반영해 줘」, 「3번 메모대로 고쳐」라고 하면 이것부터 읽는다. 좌표가 `find_replace`, `set_cell` 의 대상이 된다.
- 자료는 엔진 패치 `getMemoList`(`patches/memo-list*.rs`)다. `getFieldList` 는 메모 본문, 작성자, 날짜를 내주지 않고 **걸린 글이 문단을 넘는 메모를 빠뜨린다**(FieldRange 가 한 문단 범위만 적는다). 위치는 캐럿 축이다.
- 🔴 **한/글은 메모 필드의 `zorder` 가 메모 번호(`Number`)와 같아야 메모를 온전히 읽는다**(2026-10-06 한/글 2024 실측, `patches/memo-zorder.rs`). rhwp 저장기는 이 속성을 쓰지 않아, 에디터에서 저장한 문서를 한/글로 열면 메모 13개의 끝 표식(fieldEnd)이 모두 사라졌다(메모가 걸린 범위를 잃는다). 변형 시험: zorder 없음, 0, 99 는 모두 사라지고 번호와 같을 때만 남는다. metaTag 는 무관하다.
- 🔴 **python-hwpx `add_memo_with_anchor` 가 쓴 그대로의 메모는 한/글에서 본문 대신 메모 id 숫자가 보인다**(같은 날 실측). python-hwpx 는 본문을 구역 끝 `<hp:memogroup>` 에 두고 필드 subList 에는 id 만 적는데, 한/글은 이 묶음을 읽지 않는다(다시 저장하면 묶음이 사라진다).
  워크플로 N(`add_review_memo.py`)은 같은 날 고쳐 이제 한/글 모양으로 저장한다. **그 전에 만든 문서**는 에디터가 묶음을 읽어 같은 id 의 메모에 본문을 붙이므로(`patches/memogroup-read.rs`) 에디터로 열어 저장하면 한/글 모양(subList 에 본문)으로 나가 한/글에서도 본문이 보인다. 종전에는 묶음의 문단이 문서 끝에 본문처럼 나타났다.
- 한계: `.hwp`(HWP5) 문서의 메모는 걸린 자리와 작성자만 나오고 본문이 비어 있다(rhwp 가 HWP5 메모 본문을 읽지 않는다). 글상자 안 메모는 패널에만 나오고 본문 표시가 없다. python-hwpx 메모를 한/글이 다시 저장한 문서는 날짜가 깨져 있어 비워 보인다.
- 날짜: 한/글은 `CreateDateTime` 끝에 Z 를 붙이지만 값은 지역 시각이다(Command 의 FILETIME 05:13 UTC 인 메모가 `14:13:01Z`). 숫자를 그대로 보인다.

### 글꼴 폭: 설치된 글꼴 파일에서 읽기 (2026-10-06, editor/font-metrics.mjs)

줄을 어디서 나눌지는 글자 폭의 합으로 정해진다. 한/글은 설치된 글꼴 파일의 폭 표(hmtx)를 읽고, 엔진(rhwp)은 브라우저 안에서 돌아 빌드에 넣은 폭 표만 쓴다. 표가 없는 글꼴은 한글 1.0em, 그 밖 0.5em 으로 어림해 줄 나눔과 쪽이 어긋났다(한컴산뜻돋움이 그랬다 — 실제 한글 폭 0.932em).

- 이제 **엔진에 폭 표가 없는 글꼴은 서버가 이 PC 의 글꼴 파일에서 읽어 넘긴다.** 문서를 열 때 서버(`/api/doc`)가 문서의 글자 모양이 가리키는 글꼴 가운데 엔진에 표가 없는 것(`hasBuiltinFontMetric`)을 골라 폭 표를 읽고, 호스트 페이지가 문서를 열기 전에 엔진에 등록한다(`registerFontMetrics`, 엔진 패치 `patches/font-metrics-runtime*.rs`). 서버 전처리(`rhwp_layout.mjs`)의 엔진도 같은 표를 받는다.
- 글꼴 찾기: 시스템 글꼴 폴더, 사용자 글꼴 폴더, **한/글이 자기 폴더에 두고 쓰는 글꼴**(`Program Files (x86)\HNC\…\Shared\TTF`)을 훑어 이름표의 가족 이름, 전체 이름과 문서의 글꼴 이름을 맞춘다(한글 이름, 영문 이름 모두). 같은 가족의 굵은 얼굴이 있으면 함께 등록한다. 색인은 `~/.claude/cache/hwpx-editor/font-index.json`(바뀐 파일만 다시 읽는다, 처음 1초).
- 엔진에 표가 이미 있는 글꼴(함초롬바탕, 맑은 고딕 등 대조 문서 글자의 99.2%)은 건드리지 않는다. 이 PC 에 없는 글꼴은 종전처럼 어림한다(한/글도 대체 글꼴로 계산한다).
- 확인: `node editor/font-metrics.mjs <문서.hwpx>` 가 글꼴마다 「내장 / 파일(어느 파일, 한글 폭) / 못 찾음」을 보인다. 열 때 읽은 글꼴은 `$E log` 의 「글꼴 폭」 줄에 남는다.
- 검증(2026-10-06): 읽은 폭이 fontTools 와 17개 얼굴 30만 자에서 모두 같다. 대조 문서 317개에서 표가 없던 글꼴 30종을 등록하니 줄 나눔이 달랐던 문단 5개가 맞아지고 나빠진 문단은 없다(97.99 → 98.00%). 이 문서들에서는 표 없는 글꼴이 글자의 0.4% 뿐이라 숫자는 작다 — 새 글꼴 문서가 올 때 표를 빌드에 넣지 않아도 되는 것이 값어치다.
- 한계: 에디터 화면의 「파일 > 열기」로 연 문서와 `.hwp` 는 이 등록을 거치지 않는다(서버가 글꼴 목록을 hwpx 머리에서 읽는다). 한/글 옛 글꼴(.hft)은 읽지 않는다.

## 7. 한/글 단축키 (editor/plugin/hancom-keys.ts)

근거는 한/글 2020·2022·2024 도움말 「단축키 일람」(help.hancom.com/hoffice130/ko-KR/Hwp/view/toolbar/shortcut(table).htm).
rhwp 는 브라우저 예약키를 피하려고 한컴 키 일부를 옮겨 두었는데(Ctrl+N 계열 → Ctrl+M, Ctrl+Shift+C/R/T → Alt+Shift+C/H/D),
앱 창에서는 한컴 원래 키가 된다. rhwp 가 옮겨 둔 키도 그대로 남아 있다.

2026-09-25 앱 창에서 **실제 키 입력(SendInput, 스캔 코드 포함)으로 실측**, 영문과 한글 입력기 두 상태 모두:

| 키 | 동작 | 실측 |
|----|------|------|
| Ctrl+A (표 셀 안) | 그 셀 글 전체 선택(표 속 표 칸도 그 칸만, 끝 문단의 글자처럼 취급 그림, 표까지 — 캐럿 축 길이, 2026-10-05). 본문에서는 문서 전체(rhwp 기본) | 통과 |
| Ctrl+N,N / Ctrl+N,E | 각주 / 미주 | 각주 통과 |
| 각주 편집 중 | Ctrl+C/X/V/A(그 각주 글만), Shift+방향키, 위아래 키, 범위 지우기와 덮어쓰기, 찾아 바꾸기(각주 글 포함), 칸 안 각주 누르기, 다른 각주 눌러 옮겨 타기. 첫 문단 커서는 번호 뒤(2)부터라 Home, 왼쪽 키, 번호 누르기, Ctrl+A 뒤 지우기가 번호를 건드리지 않는다(2026-10-19, `fn-number-floor-*`). 고른 각주 글에 Ctrl+B, I, U 와 툴바 글자 서식이 들고 툴바 표시와 토글 방향도 각주 글에서 읽는다(`fn-char-format-*`, 엔진 `applyCharFormatInFootnote`, 되돌리기 한 번, 한/글에서 굵게 확인). 머리말 편집 중에도 Ctrl+B, I, U 가 같은 허용 목록을 지나 서식 경로로 간다(머리말 쪽은 화면 확인 안 함) | 통과 |
| Ctrl+N,T | 표 만들기(rhwp 는 격자 선택 팝업) | 통과 |
| Ctrl+N,I | 그림(파일 열기 창) | 통과 |
| Ctrl+N,G | 구역 설정 | 통과 |
| Ctrl+N,M, B, C, H, S, K, A, Z, F | 수식, 글상자, 캡션, 머리말, 감추기, 개체 고치기, 표 나누기, 표 붙이기, 계산식 | 연결만(글상자는 그리기 상태라 화면 판정 불가) |
| Ctrl+M,K/R/B/D/G/Y/C/W | 글자 색 검정/빨강/파랑/자주/초록/노랑/청록/흰색 (한컴 값, #993366 등) | 빨강 통과 |
| Ctrl+Q,F / Ctrl+Q,A / Ctrl+H | 찾기 / 찾아 바꾸기 | 통과 |
| Ctrl+K,N / Ctrl+K,B / Ctrl+K,E | 문단 번호 모양 / 책갈피 / 필드 입력 | 셋 다 통과(2026-09-26) |
| Ctrl+K,H / R / D / C / F | 하이퍼링크 / 상호 참조(책갈피 쪽 번호) / 날짜·시간 문자열 / 날짜·시간 코드 / 날짜·시간 형식 | rhwp 에 없어 새로 만들었다(`plugin/k-commands.ts` + 엔진 패치 `field-ex-*.rs`). 다섯 모두 통과, 한/글로 열어 다시 저장해도 필드가 남는다(2026-09-26) |
| Ctrl+Shift+C / R / T | 가운데 / 오른쪽 / 배분 정렬 | 가운데 통과 |
| Ctrl+F10 | 문자표 | 통과 |
| Ctrl+J, Ctrl+Shift+Insert, Ctrl+Shift+Delete, Alt+Shift+P/S, Alt+Insert | 쪽 나누기, 문단 번호, 글머리표, 위/아래 첨자, 줄·칸 추가 | 연결만 |

rhwp 에 기능이 없어 **안 되는 한컴 키**: Ctrl+N,P(쪽 번호 매기기 — 머리말/꼬리말 쪽 번호는 Claude 에게 요청), Ctrl+N,L(문단 띠), Ctrl+N,O(OLE), Ctrl+N,D(호환 문서), Ctrl+Q 의 L/1~0/B/R/I, Ctrl+K 의 H, R, D, C, F(하이퍼링크, 상호 참조, 날짜/시간), Ctrl+G 의 L/Z/R/D, Ctrl+W 계열, F8 맞춤법, F9 한자, Alt+I 상용구, Alt+Shift+C 보통 모양(rhwp 는 이 키를 가운데 정렬로 씀).

- **셀 블록(F5로 여러 셀을 고른 상태)에서도 서식 키가 선택한 셀 전체에 먹는다**(2026-09-25 수정). rhwp 는 셀 선택 중에 온 키를 「그 외 키」로 보고 셀 선택부터 풀어 버려(`input-handler-keyboard.ts`) Alt+Shift+A/Z(줄 간격), Alt+L(글자 모양) 같은 키가 커서 셀 하나에만 들어갔다. `hancom-keys.ts` 가 캡처 단계에서 rhwp 단축키 맵의 `format:*` 명령 전부와 블록 계산, 줄·칸 추가/삭제를 선택을 풀기 전에 부른다. 실측(실제 키 입력): 세 셀 블록에서 Alt+Shift+Z 가 세 셀 모두 160→170%, 블록 밖 셀은 그대로 / Alt+L 이 글자 모양 창을 열고 Esc 뒤에도 블록이 남는다.
  **셀 블록의 한 글쇠 명령**(한/글 도움말 「셀 블록 상태에서 <F5>」)도 같은 층이 받는다. rhwp 는 M, S 만 받았다.

  | 글쇠 | 동작 | 실측 |
  |----|------|------|
  | P | 표/셀 속성(셀 탭) | 통과 |
  | L / C | 각 셀 테두리 / 배경(셀 테두리/배경 창의 해당 탭) | 둘 다 통과, 한글 입력기에서도 |
  | B / F | 여러 셀 테두리 / 배경(하나의 셀처럼 적용) | 연결만 |
  | W / H | 셀 너비 / 높이를 같게 | W 통과(2×2 블록), H 통과(두 줄). 머리 행이 낀 범위에서는 rhwp 의 H 가 아무것도 하지 않았다 |
  | M / S | 셀 합치기 / 나누기 | M 통과, 영문과 한글 입력기 각각 두 번 |

  한/영, 한자 키는 셀 선택을 풀지 않고 입력기만 바꾼다(rhwp 에 넘기면 「그 외 키」라 선택이 풀린다). **안 되는 한/글 키**: A(표 자동 채우기), F7(칸 전체 블록), F8(줄 전체 블록) — rhwp 에 기능이 없다.
  **셀 블록 범위는 걸친 병합 셀이 모두 들어갈 때까지 넓힌다**(`claude-plugin.ts` 의 `installMergedCellRange`, 2026-09-25). rhwp 는 시작 셀과 끝 셀의 첫 행, 첫 열로만 사각형을 만들어, 병합 셀에서 끝나는 드래그가 방향에 따라 다르게 잡히고(왼쪽 위 → 오른쪽 아래는 되고 오른쪽 위 → 왼쪽 아래는 병합 셀 아래 줄이 빠짐) 병합 셀을 반만 걸친 범위의 셀 합치기가 **알림 없이** 실패했다(「되다 안 되다」의 정체). 선택 그리기, 서식, 합치기가 모두 커서의 `getSelectedCellRange` 를 거치므로 그 메서드를 감쌌다. 실측: 문항 3 정보표에서 6학년(r2c4)부터 4행 병합 셀(r9c0)까지 잡고 M → r2~r12 11×6 한 칸으로 합쳐졌다.
- **대화상자 글쇠**(2026-09-25): rhwp 는 글자 모양, 문단 모양 등 이름표에 「기준 크기(Z)」처럼 글쇠를 표시만 하고 받지 않았다. `hancom-keys.ts` 의 `onDialogKey` 가 모든 `.dialog-wrap` 대화상자에서 한/글처럼 받는다 — Alt+글쇠는 입력칸이면 그 칸으로 가 값을 고르고, 체크 상자, 라디오 단추, 단추(설정(D))는 누른다. **보이는 탭 안에 같은 글쇠가 여럿이면 옮기기만 한다**(Windows 규칙. 문단 모양 확장 탭의 한글(K)과 외톨이줄 보호(K)). Ctrl+Tab / Ctrl+Shift+Tab 은 탭 넘기기. 실측: 문단 모양 Alt+S 줄 간격, Ctrl+Tab 확장, Alt+K 두 번 한글(K) → 외톨이줄 보호(누르지 않음) / 글자 모양 Alt+Z 기준 크기, Alt+W 장평, Alt+T 글꼴.
  **문단 모양의 정렬 아이콘**은 글쇠 표시가 없어 따로 받는다 — 한컴 도움말 「문단 정렬 방식」의 단축키 글자(M 양쪽, L 왼쪽, R 오른쪽, C 가운데, T 배분)를 대화상자 안에서 **Ctrl+Shift+글자**와 **Alt+글자**(그 탭에 같은 글쇠 항목이 없을 때만)로 누른다. 도움말은 Ctrl+Shift 만 적고 대화상자 안의 Alt 는 적지 않는다. 나눔 정렬은 도움말에 단축키가 없다. 실측: Alt+C 가운데, Alt+R 오른쪽, Ctrl+Shift+L 왼쪽, Alt+T 배분, Alt+M 양쪽.
  대화상자의 Esc 는 오버레이에 걸려 있어 **포커스가 대화상자 밖이면 먹지 않았다**(열자마자 누르거나, 탭을 누른 뒤). 그때는 닫기 단추를 누른다. 닫힌 뒤 포커스가 페이지 몸통에 남으면 본문 입력칸으로 돌린다(안 그러면 다음 Alt+L 이 안 먹었다).
  **셀 블록 음영은 문서가 바뀔 때마다 다시 그린다**(2026-09-25). rhwp 는 `document-changed` 때 그림, 표 선택 표시만 다시 그려, 셀 블록에 줄 간격이나 글자 크기를 넣어 셀 높이가 바뀌면 음영이 옛 자리에 남았다. 실측: 세 셀 블록에 Alt+Shift+Z 세 번 → 셀 높이 166, 38 → 194, 42 에 음영이 그대로 따라왔다.
  ⚠ 시험 스크립트로 셀 블록을 다시 잡을 때는 Esc 를 두 번 누른다. 되돌리기 직후에는 한 번으로 선택 모드가 안 풀려 F5 가 한 단계 밀리고(셀 하나, 또는 표 전체), M 이 「안 먹는」 것처럼 보이거나 표 전체를 합쳤다.
- 두 단계 키의 두 번째 글쇠가 한글 입력기에 잡히면, 기본 동작을 막아도 조합이 이어지다 「ㄱ」 같은 글자로 확정되어 **선택 영역을 덮어쓴다**(실측). 입력칸 포커스를 뺐다 돌려 조합을 끝내고 그 조합·입력 이벤트를 버린다.
- ⚠ **알캡처 같은 캡처 프로그램이나 매크로 프로그램의 전역 단축키**는 운영체제가 먼저 가져가 에디터에 오지 않는다(실제 한/글에서도 같다). 단축키가 안 먹으면 그런 프로그램부터 의심한다.

## 6. 한계 (0.8.6 기준 실측)

형제 프로젝트 `Desktop/code/hwpx에디터기반AI`(OpenAI API 채팅형, 같은 rhwp 0.8.6)의 실측 중 여기 해당하는 것:

- **문단 모양 대화상자에서 아무것도 안 바꾸고 설정을 누르면 문단에 네 변 실선 상자가 생겼다**(2026-09-25 수정). 두 결함이 겹쳤다 — ① 배경 없는 문단의 `patternType` 이 0 으로 읽히는데 대화상자 무늬 선택지에 0 이 없어(없음 = -1) 「배경이 바뀌었다」고 보고 `fillType` 을 보낸다 ② 엔진은 `fillType` 이 오면 문단의 BorderFill 을 **기본값(네 변 실선)에서** 새로 만든다. 패치 `patches/para-bf-base-*.rs` 가 본문, 셀 문단 모두 **그 문단의 지금 BorderFill 에서** 시작하게 한다(요청에 borderFillId 가 없을 때). ①은 그대로라 편집 기록에 `patternType 0 → -1` 이 찍히지만 문서에는 해가 없다. 각주, 머리말/꼬리말 문단은 패치하지 않았다.
- **표 오른쪽(아래) 끝까지 셀을 합치면 없던 오른쪽(아래) 선이 생겼다**(2026-09-25 수정). rhwp 는 합친 셀에 주 셀(왼쪽 위)의 BorderFill 을 그대로 쓴다. 패치 `patches/merge-edge-*.rs` 가 한/글처럼 오른쪽 선은 오른쪽 가장자리 셀, 아래 선은 아래 가장자리 셀에서 가져온다. 실측: 문항 3 정보표 r9c0~r12c5 합치기 → 오른쪽 선 실선(1) 대신 없음(0), 왼쪽, 위, 아래는 그대로.
- **셀 안에서 Alt+C 모양 붙이기, 글자 모양, 문단 모양 대화상자의 설정이 알림 없이 실패했다**(2026-09-25 수정). 키보드로 만든 셀 안 선택(Home, Shift+End)은 위치에 `cellPath` 가 없는데 서식 명령은 `cellPath` 로만 셀 경로를 만들어 「경로가 비어있습니다」로 던졌다. 플러그인(`installCellPathFill`)이 커서의 `getSelectionOrdered` 에서 빈 `cellPath` 를 평평한 좌표로 채운다(rhwp `cellAxisPath` 규칙, 1단에서는 실제 경로와 같다). 모양 복사는 두 단계다 — 첫 Alt+C 는 커서 자리 모양을 기억만 하고(화면 변화 없음), 블록을 잡고 다시 Alt+C 하면 붙인다. 편집 기록은 서식 호출이 던지면 `글자 모양 실패(오류)` 로 남긴다.
- **여러 셀을 고르고(F5 블록) 대화상자로 서식을 바꾸면 첫 칸에만 들어갔다**(2026-09-27 수정, `installCellBlockDialogs`). 표/셀 속성(세로 정렬 등)과 문단 모양은 커서 칸 하나에만 적용됐고, 글자 모양은 텍스트 선택이 없다고 대화상자가 아예 열리지 않았다. 툴바, 단축키, 스타일, 문단 번호, 셀 테두리/배경은 원래 블록 전체에 적용된다(3×4 표 실측 12/12). 블록이면 글자, 문단 모양은 rhwp 의 블록 경로(`applyCharFormat`, `applyParaFormat`)로 보내고, 표/셀 속성은 커서 칸에서 바뀐 항목만 나머지 칸에 같은 스냅샷 안에서 넣는다(되돌리기 한 번에 전부 돌아옴, 바꾸지 않은 칸 너비와 여백은 그대로). 실측 도구는 디버그 포트 창에서 `cursor.clearSelection()` 뒤 `moveTo`, `enterCellSelectionMode`, `expandCellSelection` 으로 블록을 잡는다 — `clearSelection` 을 빼면 앞 텍스트 선택의 기준점이 남아 대화상자가 엉뚱한 범위를 받는다.
- **글자처럼 취급 개체(표, 그림, 수식) 뒤에서 편집이 한 칸씩 어긋나고, 개체가 선택 범위에 들지 않았다**(2026-09-27 수정, `patches/caret-axis-*`). 스튜디오 캐럿 위치는 **캐럿 축**(글자와 글자처럼 취급 개체, 각주를 한 칸씩)인데, 엔진의 입력, 삭제, 복사, 글자 모양, 셀 글 읽기는 **글자 축**, 문단 나누기는 **나누기 축**을 받아 스튜디오가 그대로 넘기던 것이 원인이다(rhwp devel 도 같다). 고친 것:
  엔진 `convertCaretOffset`(본문과 셀 경로, mode 0 글자, 2 나누기, 4 개체 바로 뒤인가, 5 캐럿 길이), 캐럿 축 선택 삭제와 복사(`deleteRangeCaret*`, `copySelectionCaret*` — 범위 안 개체까지), 개체 뒤 삽입 표지(`setInsertAfterInline`), 붙여넣기 한 문단 경로의 캐럿 축 삽입, 선택 음영(줄 시작을 캐럿 축으로, 개체가 있는 문단은 개체 자리에서 나눠 글 조각과 개체 상자로 칠함), 연결층 `wasm-bridge.ts` 끝 블록(약 40개 메서드의 축 변환), Backspace, Delete 로 지울 한 칸이 개체면 선택 삭제 명령으로(되돌리기에서 개체도 돌아옴).
  실측(「앞글[표]뒤글」): 표 뒤 입력, 표 뒤 글 선택 삭제, 문단 전체 선택 음영(앞 행, 표 상자, 뒤 행), 복사해 붙이면 표 동반, 표를 걸친 삭제와 되돌리기, 표 뒤 글자 굵게, 표 뒤 엔터, 표 앞뒤 Backspace, Delete 모두 기대대로. `cargo test --lib` 3,898 통과. 스튜디오 `npm test` 실패 8건은 이 PC 체크아웃의 CRLF 로 소스 정규식이 안 맞는 것으로 고친 파일과 무관. ⚠ 셀 안 개체(셀 속 글자처럼 취급 표, 수식)는 코드 경로만 같고 실측하지 않았다. 수식 상자 음영은 본문만. 외부 앱으로 복사하는 HTML 에는 표가 들지 않는다(원래 글자만 내보냄). 찾기/바꾸기, 필드 정보는 글자 축 그대로 두었다.
- **가운데 정렬 문단을 첫 글자부터 고르면 선택 음영이 줄 왼쪽 여백부터 칠해졌다**(2026-09-27 수정, `patches/sel-left-at-glyph.rs`). rhwp `cursor_nav.rs` 가 본문에서 줄 첫 글자부터 고른 줄은 음영 왼쪽을 단 왼쪽 끝으로 잡았다(셀 안은 원래 글자 자리). 언제나 첫 글자 자리에서 시작한다. 제목 한 줄 실측 x 113.4 → 286.4(첫 글자 캐럿과 같음), 오른쪽 끝과 여러 줄 선택이 다음 줄로 이어질 때 오른쪽 끝까지 칠하는 것은 그대로. rhwp devel 도 같은 코드다.
- **글머리표, 문단 번호가 있는 문단을 처음부터 고르면 음영이 글머리표 자리에 칠해졌다**(2026-10-05 사용자 보고 「표 속 글머리표가 글자인 듯 아닌 듯」, `patches/sel-skip-marker.rs`). rhwp 는 글머리표를 `char_start: None` 런으로 그리고 캐럿 계산은 그 런을 건너뛰는데, `cursor_nav.rs` 선택 음영 계산(본문, 칸 두 곳)만 `unwrap_or(0)` 으로 0번 글자처럼 셌다. 「과정」 두 글자를 골라도 글머리표만 칠해지던 것이 두 글자에 맞게 칠해진다(칸 안 실측). 캐럿처럼 그 런을 건너뛴다.
  같은 결함이 **칸 안 캐럿**에도 있었다(`patches/cell-caret-skip-marker.rs`, `cursor_rect.rs` 1단 칸, 표 속 표 칸 두 곳). 「• 」 두 글자짜리 런이 먼저 걸려 0~2번 캐럿이 모두 글머리표 위에 그려졌다. 클릭과 편집은 바른 위치에서 일어나는데 캐럿이 최대 두 글자 앞에 보여, 사용자 눈에는 복사, 붙여넣기, 지우기가 엉뚱한 자리에 되는 것처럼 보였다(사용자 보고). 캐럿 x 203.4/210.7/217.0 → 217.4/229.6/241.7. 본문 캐럿(`cursor_rect.rs` 「번호/글머리표 TextRun 은 건너뛴다」)과 클릭 위치 계산은 원래 건너뛰었다.
- **글자 색은 색 목록에서 고른다**(2026-09-27, `plugin/color-palette.ts`). rhwp 는 글자 색 빠른 단추와 글자 모양 대화상자의 색 칸이 운영체제 색 선택기만 열었다. 둘 다 누르면 목록(테마 색 10개와 밝게 3, 어둡게 2단계, 표준 색 10개, 최근 사용한 색 10개)이 뜨고, 「다른 색...」이 원래 선택기다. 대화상자 둘째 칸(음영 색)의 기본 단추는 「색 없음」(흰색). 최근 색은 에디터 창의 localStorage 에 둔다(공용 프로필 안에서 포트마다 따로).
- **표 선을 마우스로 클릭하면 표가 개체로 골라진다**(2026-09-26 수정, `installTableClickSelect`). rhwp 는 ① 선 위 mousedown 을 곧바로 크기 조절 드래그로 잡고 떼었을 때 1 쪽 픽셀 미만, 바깥 선일 때만 표를 골라 확대 화면의 손떨림이 선 이동(편집 기록의 「셀 크기」)이 됐고 ② 바깥 윗선 클릭은 클릭 처리가 표 판정까지 가지 않았다. 누른 자리에서 화면 4px 안에서 떼면 크기 조절 대신 표를 고르고(안쪽 선 포함), 바깥 선 근처(화면 5px)인데 안 골라졌으면 떼는 순간 고른다. 끌면 종전대로 크기 조절이다. 키보드로는 셀 안에서 Esc 한 번이다(F11 은 커서가 든 표가 아니라 다른 개체를 고를 수 있다 — 미수정). 실측(운영체제 실제 마우스): 윗선, 안쪽 선을 흔들림 0/3px 로 누르면 네 번 모두 표 선택, 50px 끌기는 셀 크기 조절, 셀 가운데 클릭은 커서 이동.
- **칸을 여러 열(행) 고르고 고른 범위 끝 테두리를 끌면 고른 열(행)이 지금 크기 비율대로 함께 바뀐다**(2026-10-17 사용자 요청, 한/글 방식, 스튜디오 패치 `cell-drag-proportional.ts`). 종전에는 끝 열(행) 하나만 바뀌었다. 열은 고른 행의 칸만 바꾸고 오른쪽 이웃 열이 그만큼 줄어 표 폭을 지킨다(표 끝 테두리면 표가 커진다). 행은 그 행의 모든 칸을 바꾸고 아래 행은 그대로라 표 높이가 바뀐다(아래 행은 글 높이 아래로 줄지 않아 이웃을 줄이면 끈 양의 일부만 늘었다). 줄일 때는 고른 열(행) 가운데 하나라도 최소 크기(300)에 닿는 데서 멈춘다. 한 칸만 골랐거나 범위 안쪽 테두리를 끌면 종전대로다. 표 속 표와 여러 쪽에 걸친 표의 행은 종전대로다. 실측(화면 없는 브라우저, 3×4 표): 0~2열 +40px → 8490/10485/12488 이 +802/+997/+1184(모두 9.5%), 넷째 열 −2985 / −30px 비례로 줄어듦 / 0~1행 +30px → 각 +1110 / 합친 칸(0~1열) 포함 → 합친 칸 +2947 = 아래 행 두 칸 +1320, +1627 / 되돌리기 한 번에 원상.
  ⚠ **CDP `Input.dispatchMouseEvent` 로 보낸 클릭은 rhwp 클릭 처리에 닿지 않는다**(셀 가운데를 눌러도 커서가 안 움직였다). 마우스 시험은 운영체제 입력(SetCursorPos + mouse_event)으로 하고, 화면 좌표는 CDP 의 CSS 좌표 × devicePixelRatio + 창 클라이언트 원점으로 구한다.
- **표 안에 표 만들기**(2026-09-26, `installNestedTableCreate`). rhwp 의 `table:create` 는 셀 안에서 막혀 있고(canExecute `!inTable`) 셀 안에 표를 만드는 엔진 API 도 없다. `pasteHtmlInCell` 은 `<table>` 을 탭 글로 펴 버린다. 플러그인이 명령 정의를 감싸, 셀 안이면 표 만들기 격자를 띄우고 한 스냅샷 안에서 ① 문서 끝에 임시 표를 **셀 안쪽 폭에 맞춘 colWidths** 로 만들고 ② `copyControl` ③ 임시 표와 그것이 더한 빈 문단 삭제 ④ `pasteInternalInCell(ByPath)` 로 커서 자리에 붙인다. 되돌리기 한 번으로 통째 취소되고, 내부 클립보드는 이 표로 바뀐다. Ctrl+N,T, 도구 모음, 메뉴 모두 이 길을 탄다. 실측: 문항 3 채점표 T6r1c4 에서 2×4 표가 칸 폭 42px(셀 안쪽 12416 HWPUNIT)로 들어가고 문단 수 17 그대로, 되돌리기 한 번에 원상.
  ⚠ `getControls` 의 셀 안 표 `Width` 는 실제 폭이 아니다(본문 폭이 남는다). 실제 폭은 `getTableCellBboxesByPath`.
- **표 속 표를 마우스로 다루기**(2026-10-02, 사용자 보고 「표 속의 표는 클릭, 크기 조절이 안 된다」). rhwp 0.8.6 스튜디오는 표 참조를 (구역, 문단, 컨트롤)로만 들어 맨 바깥 표만 가리켰고, 엔진 hitTest 는 안쪽 표 테두리와 빈 자리에서 바깥 칸을 돌려줬다. 상류 devel #7214, #7442 를 옮겼다: 엔진 `nested-table-hit`(더 깊은 칸이 있으면 바깥 칸 글 조각을 버린다), `nested-table-path`·`-wasm`(`resizeTableCellsByPath`, `getCellPropertiesByPath`. 우리 row-resize-th 본문을 나누지 않으려고 thread_local 칸 경로로 대상 표만 바꿔 끼운다), 스튜디오 `nested-table-cache`·`-cursor`·`-handler`·`-mouse`·`-table`·`-bridge`(칸 경로를 캐시, 테두리 클릭, 끌기, Ctrl/Alt+방향키에 싣는다), 플러그인 `installTableClickSelect` 도 경로를 넘긴다. 상류에 없는 보완: 안쪽 표 테두리의 바깥쪽 몇 px 은 hitTest 가 바깥 칸을 주므로, 근처에 다른 표 테두리가 있을 때만 둘레 ±4px 를 찔러 더 깊은 칸의 표로 판정한다. 실측: 문항카드 1×1 표 속 표 테두리 hover 커서, 클릭하면 안쪽 표 선택(경로 깊이 2), 아래 테두리 +250px 끌기(282 → 18972 HWPUNIT, 뒤 표가 밀림), 오른쪽 −60px, 되돌리기 두 번에 원상, 바깥 표 값 불변. 상류 시험 문서(18×9 표 속 표) 안쪽 열 경계 끌기, F5 + Ctrl+오른쪽이 안쪽 표만 바꾼다.
- **칸 안 그림**(2026-10-02, 사용자 보고 「표 속, 표 속 표 속 그림의 삽입, 크기 조절, 이동이 안 된다」). ① 그림 넣기(배치 모드)와 그림 파일 끌어 놓기가 칸을 누르면 그림을 표를 담은 본문 문단의 떠 있는 그림(어울림)으로 넣어 표 위에 얹혔다 → 칸 문단의 누른 자리에 글자처럼 취급으로 넣는다(`cell-pic-place`, `cell-pic-drop`, 엔진 약속값 `paperOffsetXHu = i32::MIN`, 칸 안쪽 폭을 넘으면 비례 축소). 표 속 표 칸은 엔진 `cell-pic-nested` 가 안쪽 칸 폭으로 줄을 다시 나눈다. ② 칸 안 글자처럼 취급 그림은 끌기가 아예 시작되지 않았다 → 놓은 글자 자리로 잘라 붙인다(`cell-pic-move-start`, `cell-pic-move`, 엔진 `convertCaretOffset` 모드 7 = 컨트롤 번호 → 캐럿 칸, 되돌리기 한 번. 끄는 동안 푸른 세로선). 놓을 자리는 mouseup 좌표로 다시 판정한다(끄는 처리는 프레임마다 첫 이동만 써서 마지막 위치가 빠졌다). ③ 손잡이 크기 조절은 원래 됐다. 실측: 표 속 표 칸 그림을 바깥 칸, 다른 표 속 표 칸으로 옮기면 칸이 그만큼 커지고(28 → 312px), 저장본을 한글로 열어도 같은 모양(4쪽).
  둘째 판(같은 날, 사용자 화면 「그림이 엉뚱한 데 가 있고 문단이 다 어그러짐」): 아궁이 문항카드에서 <자료 1> 그림을 <자료 2> 여러 줄 문단 끝으로 옮기자 ① 줄 나누기가 문단 끝 글자처럼 취급 개체를 흐름에서 빼고 높이를 **첫 줄**에 붙였다 → `tac-end-line`(개체 하나가 글 뒤에 있으면 마지막 줄, 안 들어가면 개체만 담은 새 줄. rhwp 의 칸 나누기용 판정 `inline_control_requires_own_line` 을 켠다) ② 칸 붙여넣기, 그림 넣기 뒤 칸 안 뒤 문단 세로 위치를 안 매겨 겹쳤다 → `cell-paste-vpos`, `cell-pic-nested` ③ 표 높이 맞추기(tac-host-sync)가 맨 바깥 표만 다뤄 표 속 표는 옛 적힌 높이로 비례 축소돼 그려졌다 → `tac-nested-sync`(열 때 안쪽 표마다 「잰 높이 − 적힌 높이」를 기억하고, 쪽 나누기 전에 안쪽부터 다시 재어 바뀐 표만 높이와 담은 줄을 고친다). 한글 PDF 와 같은 모양(그림 새 줄, 앞 줄은 양쪽 정렬로 벌어짐, 빈 <자료 1> 칸은 줄어듦)
  ⚠ 시험 도구 함정: CDP `Input.dispatchMouseEvent` 에 NaN 좌표를 주면 호출이 오류로 끝나 mouseup 이 문서에 오지 않아 텍스트 선택 끌기가 남는다. 그 상태의 시험 결과(선택이 이상하게 남음)는 에디터 결함이 아니다.
- **표를 고르면 다른 쪽의 표 속 표에도 선택 상자가 생기고, 그 안의 그림이 눌리지 않았다**(2026-10-06, 메모 보기 시험 중 발견. 사용자 「메모 열었을 때 그림이나 표 개체 선택에 문제는 없었나」, 메모와 무관). 번호(구역, 문단, 컨트롤)로 표를 찾는 엔진 조회(`getTableBBoxAtPage`, `getTableCellBboxes`, 칸 커서)가 쪽의 그리기 나무에서 **표 속 표도 같은 번호로 집었다** — 표 속 표는 칸 안 문단 번호를 쓴다(문항카드: 3쪽 본문 표와 2쪽 그래프 상자가 둘 다 문단 7, 컨트롤 0). 스튜디오는 쪽마다 상자를 묻고 성공한 쪽마다 그리므로 2쪽 그래프 상자에 두 번째 선택 상자가 생겼고, 그 안을 누르면 고른 표 안으로 보아 그림이 선택되지 않았다. `patches/nested-table-skip-*.rs`: 번호 조회는 `cell_context` 가 없는 최외곽 표만 맞춘다(표 속 표는 경로 API 몫). 실측은 보이지 않는 크로미움(개발 폴더 `test/objselect/obj_stale4.mjs`): 번호가 겹치는 3쪽 표를 고르면 상자 하나, 그 상태에서 그래프 그림을 누르면 그림 선택.
- **표 속 표 칸의 그림을 줄여도 상자 높이와 다음 문단이 그대로였다**(2026-10-06, 사용자 보고 「표 속의 이미지 크기 줄였을 때 표의 크기 자동 조절이나 다음 단락 위치 조정이 안 된다」). 두 가지였다. ① 경로 판 그림 속성 설정(`setCellPicturePropertiesByPath`)의 줄 다시 나누기, 세로 위치 매기기 보정(09-28 `cell-pic-delta`)이 1단 칸에만 있었다 → `cell-pic-resize-nested`: 표 속 표 칸이면 칸 문단을 다시 나누고 뒤 문단 위치를 매긴 뒤 안쪽 표부터 높이를 다시 잰다. ② 안쪽 표 다시 재기(`tac-nested-sync`)는 쪽 나누기 앞 맞춤이 **글자처럼 취급 바깥 표**에서만 불러, 문항카드처럼 바깥 표가 쪽 크기 상자(글자처럼 취급 아님)면 그림을 줄이거나 글을 지워도 안쪽 표가 옛 높이로 남았다(커지는 것은 조판이 내용대로 늘려 됐다) → `nested-sync-nontac`: 편집한 바깥 표가 글자처럼 취급이 아니어도 그 안의 표 속 표는 다시 잰다.
  한/글 2024 실측(그림 21494 → 12896 으로 바꾼 사본을 다시 저장): 안쪽 상자 24976 → 16378, 다음 문단 23694 → 15096(그림 높이 차만큼), 바깥 표 66825 그대로. 고친 엔진: 안쪽 상자 333 → 218.4px(= 16378), 120% 로 키우면 390.3, 칸에 Enter 3회와 글 3줄 뒤 497.0, 글을 지우면 454.3 으로 복귀.
  ⚠ 에디터를 `stop --force` 로 끄면 rhwp 자동 저장 복구본이 남아 다음 시작 때 「문서 복구」 창이 뜬다. 그 창이 떠 있는 동안의 키 입력은 본문으로 가서 **goto 가 잡은 선택을 지우고 글을 친다**(2026-09-26 시험에서 밟았다, 되돌림). 키 시험 전에 떠 있는 대화상자를 확인한다.
- **Ctrl+K 넣기 기능과 도구 모음**(2026-09-26). 엔진에 「표시 글을 감싼 필드 넣기」가 없어 `insertFieldEx`(패치 `field-ex-helper`, `-method`, `-wasm`)를 더했다 — 본문과 셀(경로) 모두, `{kind: hyperlink|crossref|summary, text, params}`. `params` 는 한/글 HWPX 원문과 같은 `<hp:parameters>` 이고 그 모양은 실물에서 가져왔다: 하이퍼링크, 상호 참조는 rhwp 시료의 한/글 파일(`samples/hwpx_sample2.hwpx`, `issue6284/…charts.hwpx`), **날짜 코드는 한/글 COM(`InsertDateCode`)으로 만든 파일** — 한/글의 날짜/시간 코드는 DATE 가 아니라 **문서 요약 필드(`type="SUMMERY"`, Command `$createtime`, Prop 8)**이고 한/글은 열 때 표시를 문서 작성 일시로 다시 쓴다. 날짜 문자열(D)은 그냥 글이다. 모든 넣기는 스냅샷 하나(되돌리기 한 번). 도구 모음: 하이퍼링크 단추(rhwp 는 data-cmd 가 없어 죽은 단추), 수준▲▼(rhwp 는 「개요 N」 스타일 문단만 → 문단 번호, 글머리표 문단은 `paraLevel` 0~9), 개체 속성(셀 안이면 표/셀 속성)을 고쳤다. 실측: 다섯 키로 넣고 저장한 파일을 한/글이 열고 다시 저장해도 HYPERLINK, SUMMERY, CROSSREF 가 그대로, 단추 셋 모두 통과.
  **필드 경계**(패치 `field-closed-edges`): rhwp 는 필드 끝에 친 글을 필드 안으로 넣었다(누름틀용 규칙). 하이퍼링크, 상호 참조, 날짜, 문서 요약 필드는 경계에 친 글을 밖에 둔다.
  🔴 **빈 머리말이 한/글을 죽이던 것**(패치 `hf-empty-para`): rhwp 는 글 없는 머리말 문단을 `<hp:p></hp:p>`(run 없음)로 저장하고, 그 파일을 다시 열면 그 문단을 버려 **다음 저장에서 문단 없는 subList** 가 되는데 **한/글은 그 파일을 열다 죽는다**(COM 이 「원격 프로시저를 호출하지 못했습니다」). 빈 문단에도 빈 run 을 쓰고, 문단이 없으면 빈 문단 하나를 쓴다. 한/글로 열 수 없는 저장본이 의심되면 `unzip -p <파일> Contents/section0.xml` 에서 `<hp:subList …></hp:subList>` 를 먼저 본다.
  ⚠ 한/글 COM 시험 파일을 만들 때 `zipfile.writestr(원본의 ZipInfo, …)` 를 쓰지 않는다 — 원본 ZipInfo 의 오프셋이 바뀌어 다음 읽기가 「Bad CRC」로 실패한다(손상으로 오인했다). `ZipInfo(이름, 날짜)` 를 새로 만든다. `hwp.Open` 은 절대 경로만 받는다.
- **제목 아래가 비고 표가 통째로 다음 쪽으로 가던 것**(2026-10-02 수정, 사용자 보고 「여기서 왜 페이지 바꾸나」, 가이드북 3절 표 3-1, 패치 `stale-reset-edit`, `stale-reset-fill`).
  한/글은 저장할 때 쪽 맨 위 문단의 줄 배치에 `vertpos=0` 을 적고, rhwp 는 이것을 「여기서 쪽이 바뀐다」로 믿는다. 그런데 rhwp 는 편집 뒤 세로 위치를 다시 셀 때 이 표시를 일부러 남기고 저장본에도 0 을 다시 써서,
  앞 내용이 줄어도 표가 쪽을 21%만 채우고 넘어갔다(_01~_05 판 내내). 한/글은 열 때마다 다시 조판해 멀쩡했다.
  ① 편집으로 흐름이 밀리면 그 뒤 리셋을 풀어 흐름에 잇는다 ② 열 때, 저장 좌표가 그 쪽을 채웠다고 말하지 않고(직전 끝이 본문 높이의 50% 미만이거나 110% 초과) rhwp 로 재도 반이 비었으면 리셋을 따르지 않는다.
  한/글이 끊은 리셋은 직전 끝이 본문의 90~105% 라 그대로 따른다(rhwp 가 높이를 작게 재 반도 안 찼다고 볼 때도). 한 번 무시한 구역에서는 저장 좌표의 증거를 더 보지 않는다.
  실측: 문서 300개(에디터와 같은 전처리) 중 바뀐 5개 모두 한/글 쪽수와 같아짐, 나빠진 것 0. 편집 시험(한/글 원본에서 표 칸 글, 앞 문단 지움) 한/글과 같은 5쪽, 저장 뒤 다시 열어도 같음. `cargo test --lib` 3,889 통과.
  같은 날 이어서: 리셋이 풀린 뒤 칸 안에 각주가 든 글자처럼 취급 표가 쪽 맨 아래에 걸리면 표와 각주가 겹쳤다 — 이 경로의 쪽 맞춤만 칸 각주 높이를 빼지 않았다(블록 표는 뺀다). 패치 `tac-table-footnote` 로 각주 높이(구분선 포함, 안전 여유는 빼지 않음)를 빼고 맞춘다. 문서 300개 중 바뀐 것은 2-9절 원고 두 판뿐이고 한/글처럼 표 9-2 가 7쪽으로 갔다. 가이드북 3절 편집 흐름 시험 실패 73 → 5(남은 5건은 원본 rhwp 에서도 실패하는 큰 표 넘침).
  이어서 그 5건 중 쪽 끝 넘침(1쪽 소제목이 꼬리말 위로 1.9px): 쪽 나누기가 글자처럼 취급 표 줄을 「줄 높이 + 줄 간격 절반 + 바깥 위 여백」으로 줄여(cap) 셈하는데 화면은 저장 vpos(줄 간격 전체)로 그려 표마다 2.2px 씩 어긋났다. 패치 `tac-cap-ladder`: **쪽 기준 저장 좌표**의 스텝이 문단 전체 높이와 1px 안에서 같으면 줄이지 않는다(구역 처음부터 이어 센 좌표는 rhwp 자신의 값이라 제외 — 넣었더니 쪽을 꽉 채운 표 뒤 빈 문단이 다음 쪽으로 밀렸다). 문서 300개 중 열 때 바뀐 문서 0, 편집 흐름 3절 5 → 3(남은 p12 는 처음 적재 때 표 비례 축소, 별개 결함).
  이어서 그 3건(같은 날): ① `cell-floor-stack` + `tac-row-ladder` 개정 — 칸 내용 끝을 줄을 차례로 쌓아 잰다. 그림을 바꿔 넣은 칸은 그림 뒤 빈 문단 vertpos 가 옛 값(1600)으로 남아 최댓값만 보면 빈 줄이 칸에서 빠졌고, 비례 축소가 그 줄을 눌러 그림 상자가 421px(한/글 441.9px)로 그려졌다 ② 보정값 `claude_measure_offset` = 잰 높이 − max(적힌 높이, 처음 그린 높이)(`claude_opened_table_height`, 2% 넘게 클 때만) — 처음부터 내용대로 그린 표는 편집 뒤 그만큼 작게 적혀 화면과 21px 어긋났다 ③ `split-empty-stale` — 칸을 위아래로 나눈 새 빈 칸이 원본 그림 줄 높이(28421)를 물려받아 382.7px 이던 것. 3절 편집 흐름 실패 0, 문서 300개 열 때 바뀐 문서 0.
  이어서 한/글 원본(260927 판) 5건: 앞쪽 칸을 편집하면 3쪽 끝 소제목이 9.7px 넘쳤다. 화면(렌더러)만 표 뒤에서 「느린 기준」을 다시 잡을 때 빈 문단 뒤 줄 간격을 이중으로 빼(`height_cursor.rs` trailing-ls 다리) 저장 위치로 8px 씩 밀었다. 패치 `lazy-base-empty-bridge`(저장 위치가 이어지면 다리를 놓지 않음, 화면 커서만 — 쪽 나누기까지 바꾸면 300개 중 5개 쪽 배치가 흔들림, 미주 흐름 제외)와 `stale-reset-edit` 의 문단 안 쪽 바뀜 풀기(흐름이 밀리면 쪽을 넘는 문단의 줄을 쌓아 다시 매김 — 화면 보정 없이 넣었을 땐 실패를 늘렸다). 세 원고 편집 흐름 실패 0, 300개 열 때 쪽 배치 불변, 화면 넘침 2개 문서 3 → 0.
  ⚠ 다른 집필진 원고(2-9절, 생성기 줄 배치)는 표에 행을 넣었다 지우면 465px(원래 419.7px)로 남는다 — rhwp 가 칸 문단을 다시 싸며 줄이 늘고, 새 엔진은 그 내용대로 그린다(기준 엔진은 줄 위치 최댓값만 봐 원래 높이로 「돌아온」 듯 보였다). 회귀 대조는 **전처리(`rhwp_layout`)도 같은 엔진으로** 다시 해야 한다 — 옛 엔진 전처리본으로 대조하면 표 높이가 어긋나 가짜 실패가 난다.
- **진단**: 앱 창을 `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=9333` 로 띄우면 `node editor/tests/cdp_eval.mjs 9333 "<식>"` 에서 `S.__claudeIH()` 로 입력 처리기(커서, 기록, formatCopyState 등)를 볼 수 있다. 조용히 실패하는 기능은 이것으로 해당 함수를 직접 불러 오류 문구를 받는다.
- `getControls()` 는 **셀 안 표도 돌려준다**(list 2). 본문 표만 세려면 `c.list < 구역 수` 이고 `getTableDimensions` 가 성공하는 것만 센다.
- 표가 든 문단 끝에서 `splitParagraph` 하면 **표가 새 문단으로 딸려 간다.** 표 뒤에 문단을 만들 때는 `insertParagraph(s, idx)`.
- 0번 문단은 구역 정의(secd)를 담고 있다. 지우지 않는다.
- `applyCharFormat` 의 끝 오프셋은 포함되지 않는다. 글자 크기는 1/100 pt(16pt = 1600).
- SDK `getSelectionContext()` 는 커서가 **표 셀 안이면 target 이 null** 이다. `changes` 의 "커서 문단"이 비면 셀 안일 수 있다.
- 한컴 자동 글머리표는 저장 후 한컴에서 기호가 안 보인다. 글머리표가 필요하면 기호를 글자로 넣는다. 자동 번호는 `ensureDefaultNumbering` 으로 정상.
- 빈 문서(`createEmpty`)는 hwpx 내보내기가 실패한다. 새 문서는 템플릿 파일로 시작한다.


- hwpctrl 의 `HAction.Execute` 는 파라미터셋 값을 아직 읽지 않고, `InsertCtrl("tbl")` 은 항상 5×5 다. 표와 서식은 `doc` 경로로 한다.
- 수정 내역 diff 는 글자 기준이다. 서식만 바뀐 변경은 "서식이나 개체만 바뀜"으로만 기록된다.
- 빈 문단에 긴 텍스트를 대치하면 `char_offset 범위 초과`가 날 수 있다(master-of-hwp 보고). 이때는 insertText 로 넣는다.
- 한컴 전용 글꼴은 웹 글꼴로 대체되어 화면의 줄바꿈이 한컴과 조금 다를 수 있다. 쪽수가 중요한 문서는 저장 후 한글로 열어 확인한다(rhwp 렌더도 한글과 다를 수 있다).
- ⚠ **줄 위치값(linesegarray)이 한/글 계산값인 큰 문서에서 `insert_paragraphs`, 칸 안 문단 나누기를 하면 그 뒤가 rhwp 계산으로 다시 깔려 쪽수가 크게 튄다**(2026-10-29 합본 53→59, 51→59). 빈 문단을 `replace_paragraph`로 채우거나 기존 문단 끝에 이어 쓰면 튀지 않는다. 튄 쪽수는 한/글로 저장한 판을 다시 열면 돌아온다. 합본에서 문단 범위를 떼어 낸 hwpx는 linesegarray를 지우고 연다(남기면 첫 쪽이 비고 앞부분이 사라져 보인다).
- 에디터 탭을 닫으면 명령이 60초 뒤 "브라우저 응답 없음"으로 실패한다. `$E start` 를 다시 부르면 된다.
- 앱 창(app.py)을 닫으면 그 창이 붙어 있던 서버도 함께 내려간다(2026-10-01). 다음 명령은 서버가 없다고 실패하니 `$E start` 로 다시 연다. 브라우저 탭과 미리보기는 닫아도 서버가 남는다.
