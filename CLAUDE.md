# hwpx 에디터 기반 에이전트 스킬

`/hwpx` 스킬(`~/.claude/skills/hwpx`, 저장소 imsebeom/hwpx2)에 rhwp 에디터 모드를 붙이는 개발 폴더.
사용자는 브라우저의 rhwp 에디터로 문서를 보고, 터미널 Claude 가 같은 문서를 실시간으로 고친다.
**2026-09-25 스킬로 통합 완료** — 코드 원본은 이제 `~/.claude/skills/hwpx/editor/`(설명서 `references/editor-mode.md`, 시험 `editor/tests/`)이다. 이 폴더의 `editor/` 는 개발 당시 사본이고 **여기서 고치지 않는다.** `.build/`(rhwp 소스, Rust 빌드 캐시)는 이 폴더에만 있다.
- 🔑 **hwpx 스킬 업데이트 세션은 이 폴더에서 시작한다**(2026-10-18 사용자 결정). 저장소가 둘이고 원격은 같다(imsebeom/hwpx, imsebeom/hwpx2):
  - 스킬 본체 `~/.claude/skills/hwpx` = 두 저장소의 **main**. 스킬 코드, 엔진 패치(`editor/patches/`), 문서는 거기서 고치고 커밋한다. 푸시 전 `node editor/setup.mjs --build && node editor/release.mjs` 로 미리 빌드 묶음을 올리고 `prebuilt.json` 을 커밋한다(pre-push 훅이 막는다). 원격은 `origin`(hwpx2), `hwpx`(hwpx), `jkf87`(푸시 금지).
  - 이 폴더 = 두 저장소의 **dev** 브랜치(실험실 `test/conformance/lab`, 채점기, 줄 나눔 도구, 앵커). 로컬 브랜치 master 가 `origin/dev` 를 따른다. 푸시는 `git push origin master:dev && git push hwpx master:dev`.
  - 푸시는 사용자가 요청할 때만, 그 전에 저작권 검토(한컴 바이너리에서 읽은 값 없음, 블랙박스 실측과 독자 구현만)를 거친다. REA 저장소의 한컴 추출물은 어느 쪽에도 옮기지 않는다.
- 노션: https://app.notion.com/p/3f1b9a4fc96d81799519c353c423deee (「hwpx 스킬 개발」 — 2026-10-06 사용자 결정으로 스킬 전체 범위, 2026-03-21 시작, **상태는 「관리」**(운영 중이 아니라는 사용자 지시 — 세션정리가 「진행 중」으로 바꾸지 않는다). 세션정리 2단계의 프로젝트 relation 은 여기)
- 구분: 앱 개발

## 구조
- `editor/plugin/claude-plugin.ts` — rhwp-studio 플러그인. JSON op(`doc`/`m`/`run`)를 한 트랜잭션으로 적용
- `editor/setup.mjs` — rhwp v0.8.6 받기, npm `@rhwp/core` prebuilt WASM 넣기, 플러그인 등록, 빌드 → `studio-dist/`, `sdk/`
- `editor/server.mjs` — 의존성 없는 브리지(localhost:7780). 명령 큐, long-poll, 스냅샷, 줄 diff
- `editor/host/` — 에디터를 띄우는 호스트 페이지. 1.5초 주기로 사용자 편집 감지
- `editor/cli.mjs` — Claude 용 CLI(start, run, text, outline, state, goto, inspect, slots, tools, changes, save, undo, stop)
- `editor/hwpx-zip.mjs` — 의존성 없는 zip 읽기/쓰기, 저장 단계 머리말/꼬리말 쪽 번호 보정
- `editor/plugin/lib/` — 형제 프로젝트 hwpx에디터기반AI(커밋 866416b)의 doc-tools/doc-rules/collab-ops 를 고치지 않고 복사(SOURCE.md)
- `editor/patches/hwpx-hf-autonum.rs` — rhwp hwpx 저장기 패치(쪽 번호 표식 → hp:autoNum). Rust 가 있으면 setup 이 적용해 WASM 을 직접 빌드
- `editor/EDITOR.md` — Claude 용 사용 설명서(스킬 통합 시 references 로)
- `test/roundtrip.mjs` — rhwp 로 열고 다시 저장하는 보존력 시험

## 결정
- 🔴 **조판 예외 금지(2026-10-31 사용자 지시 「예외는 이제 모두 제거 및 금지다. 규칙기반으로 가야함」)**: HWPX 조판에 문서별 예외, 근거 없는 숫자, 증상을 막는 조건을 넣지 않고 기존 예외는 규칙 경로로 대체해 제거한다. 규칙은 `lab/rule_flow.py`, `lab/rule_sim.py` 로 한/글 저장값과 먼저 대조한다
- 🔴 **명세 기반 엔진 교체(2026-10-31 사용자 결정 「저작권 우려를 감안해도 이렇게 할 수밖에 없네」)**: 규칙을 하나씩 실측으로 찾지 않는다. REA 분석으로 동작 명세(`REA/hwp2024/layout_re/spec/`, 원격 없음)를 쓰고 그 명세로 조판 엔진을 새로 구현해 HWPX 옛 경로와 예외 패치를 지운다. 에디터 화면, 편집 기능은 새로 만들지 않는다. 디컴파일 코드는 옮기지 않고, 공개 저장소에는 새로 짠 코드와 대조 결과만 올린다. 엄밀한 클린룸은 아니며 사용자가 위험을 알고 결정했다. 푸시, 릴리스는 종전대로 요청 때만
- 에디터 화면은 직접 빌드해 로컬 제공(사용자 선택). github.io 호스팅에 의존하지 않는다.
- Claude 수정은 실시간 반영(사용자 선택: hwpctrl 실시간만). hwpctrl 호환층은 `Execute` 가 파라미터셋을 안 읽고 `InsertCtrl` 이 5×5 고정이라 문서 작성에 부족 → 플러그인에 WASM `HwpDocument` 직접 호출(`doc`) 경로를 함께 둠. 둘 다 다시 열지 않고 화면에 반영, 배치=undo 1스텝.
- 사용자 편집 전달은 "말을 걸 때 읽기"(사용자 선택). `changes` 가 줄 diff + 커서 문단을 준다.
- 저장할 때마다 새 판 `<이름>_<YYMMDD>_<NN>.hwpx`(사용자 지시). 덮어쓰기 없음, 원본 보존.
- rhwp API 가 없는 작업(A 생성, F/H 양식, I 병합, J 시험지, N 메모)은 에디터 모드에서 하지 않는다 — 저장, 종료 후 기존 워크플로(사용자 선택: 실시간만 유지, Python 처리 후 재적재 안 함).
- 스킬 통합은 사용자가 실제 문서로 써 본 뒤에 한다(사용자 선택).

## 실측 (2026-09-25)
- 왕복 보존력: 실사용 hwpx 4개 + 스킬 템플릿 산출물 2개(22쪽)를 rhwp 로 열고 저장 → 한컴 쪽수 동일, 픽셀 차이 0%, 필드(메모) 표 그림 개수 동일.
- hwp→hwpx(rhwp): 공문 2건 중 1건 0%, 1건 표 셀 한 곳 줄 간격 차이(0.4%).
- 라이브 편집 실측 통과: insertText, replaceAll(표 셀 포함), applyCharFormat(bold, fontSize 1600=16pt, textColor), splitParagraph, pasteHtml(첫 블록은 대상 문단에 이어 붙음, 목록은 글머리표 문단), undo(배치 통째로).
- 사용자 타이핑 → 입력이 멈춘 뒤 1건으로 기록, 커서 문단 포함. 저장본은 verify_hwpx 통과, 한컴에서 정상 열림.
- rhwp 에 없는 것: 메모 생성, 문서 병합(InsertFile), 꼬리말 쪽 번호(insertFieldInHf 는 hwpx 저장 시 필드가 빠짐 — rhwp 에 보고할 만한 결함).
- KS X 6101 반영(2026-09-25): start 가 전자서명(§16), 암호화(§15) 문서를 거절(--force), run 이 문자열을 NFC 정규화(§5.3), EDITOR.md 에 요청→명령 사전(한컴 렌더 실측: repeatHeader, 캡션, pageBreakBefore, 수식, 머리말 글).

## 함정
- 🔴 **시험용 에디터는 포트를 정하지 않고 `HWPX_EDITOR_INSTANCE=<이름> node cli.mjs start …` 로만 띄우고, 브라우저는 `cli.mjs url` 이 준 주소로만 연다**(2026-10-18). 7781 을 정해 `server.mjs` 를 직접 띄웠다가 그 포트에 있던 다른 세션의 에디터 창을 Playwright 로 열었다. 스킬 f8f152e 부터 포트를 정해 주면 남의 포트일 때 `start` 가 멈춘다
- **Node 24.11 `fs.rmSync`/`fs.cpSync`(recursive)는 한글 경로에서 node 를 소리 없이 죽인다**(종료 코드 127). vite 가 outDir 를 비울 때도 같다. setup.mjs 는 자체 rmrf/copyDir 를 쓰고 빌드 전에 dist 를 지운다.
- 🔴 **`test/conformance/lab` 스크립트에서 `tempfile.mkdtemp` 를 쓰면 바로 뒤에 `atexit.register(shutil.rmtree, d, True)` 를 붙인다**(2026-10-20). 지우지 않은 `rendery_`, `nativescore_` 가 사흘 만에 Temp 에 122GB 쌓여 C 드라이브 여유가 31GB 로 떨어졌다(14개 수정 b606c42, d0d43d6).
- Claude Code 의 작업 디렉터리가 폴더 안에 잡혀 있으면 그 폴더를 옮기거나 이름을 바꿀 수 없다.
- StreamDocs(standard.go.kr) 링크는 밖에서 열면 "문서를 열 수 없습니다" — 세션에 묶여 있다.
- 🔴 **스킬 파이프라인 산출물은 rhwp 에서 문단이 한 줄로 눌려 그려진다**(2026-09-25 생각쓰기캠프 문항 3에서 사용자 발견).
  `hwpx_helpers.LINESEG_DUMMY`(와 `exam_builder._lineseg`)가 polaris-dvc 호환용으로 **모든 문단에 한 줄짜리 lineseg 캐시**를 박는데,
  한글은 열 때 다시 계산하고 rhwp 는 캐시를 믿는다. `reflowLinesegs()` 는 캐시가 비었거나 높이 0인 문단만 고쳐 이 더미에는 0건이다.
  **처방: `server.mjs` `/api/doc` 이 보내기 전에 `hwpx-zip.mjs stripDummyLinesegs()` 로 더미 문자열과 정확히 같은 것만 걷어낸다**(원본 파일은 그대로).
  캐시가 없으면 rhwp 가 스스로 계산한다 — 문항 3에서 성취기준, 평가 요소가 두 줄로 바뀌고 쪽수 6쪽(한글 PDF와 같음) 확인.
  ⚠ 9/25 왕복 시험의 「스킬 템플릿 산출물 픽셀 차이 0%」는 **한글로 렌더해 잰 것**이라 rhwp 화면의 이 결함을 잡지 못했다
- 🔴 **스킬 산출물의 표가 rhwp 에서 아래 표와 겹쳤다 — 한글 줄 배치를 옮겨 심어 해결**(2026-09-25, 같은 문항 3, 스킬 커밋 042a754).
  - 원인: 산출물은 칸 높이를 한 줄 기준으로 적는다. 더미 줄 배치를 걷으면 rhwp 가 스스로 줄을 나누는데, **잰 줄 수가 그리는 줄 수보다 하나 적어** 행이 덜 늘고 다음 표가 위로 올라온다. rhwp v0.8.6 과 devel(1,541커밋 뒤, `~/.cache/rhwp-devel` 빌드) 모두 같다
  - **한글 재저장본은 rhwp 에서 정확히 그려진다.** 한글이 바꾸는 것은 줄 배치와 **표 `sz height`(4862 → 5573)** 둘이고 `cellSz` 는 그대로다. 둘 다 옮겨 심어야 한다 — 줄 배치만 옮기면 여전히 겹친다
  - 처방: `editor/hancom_layout.py` 가 사본을 한글로 열어 저장하고 **문단끼리 짝지어** 줄 배치를, 표끼리 짝지어 `sz height` 를 원본에 옮긴다(원본은 문단 203개 중 3개에 줄 배치가 없어 순서대로 옮기면 한 칸씩 밀린다). 결과가 한글 재저장본과 **6쪽 3,478자 좌표까지 같다**. 재저장본을 통째로 쓰지 않는 것은 그림이 BMP 로 부풀기 때문이다(104KB 유지)
  - 🔴 **한글 COM 은 `PageCount` 를 묻지 않고 `SaveAs` 하면 조판 전 줄 배치(더미)를 그대로 저장한다.** 스크립트가 쪽수를 먼저 읽고, 저장본에 더미가 남으면 실패로 처리한다
  - 🔴 **앱 창이 둘 떠서 측정이 뒤섞였다.** `stop` 이 서버만 내려 옛 창이 새 서버에 다시 붙고 `start` 가 창을 또 열었다. 두 창이 명령을 나눠 받아 같은 칸이 41.9px/36.5px 로 나오고 SVG 와 셀 상자가 어긋났다 — **그 사이의 「한글 재저장본도 겹친다」, 「측정이 글꼴 로딩 때문에 흔들린다」는 이 때문에 나온 잘못된 결론이었다.** 이제 cli 가 앱 창 pid 를 기록해 창을 하나만 쓴다
  - 원인이 아닌 것(변형 시험): 문단 id 2147483648, 셀 세로 정렬, hasMargin, 자간 -7%.
    ⚠ 「treatAsChar 도 아니다」는 창 둘일 때 잰 틀린 결론이었다 — 최소 재현으로 **`treatAsChar="1"` 이 원인 조건**임이 드러났다(#7419)
  - 도구: `~/.cache/rhwp-devel/cmp.mjs`(2쪽 글자 줄과 셀 상자), `allpages.mjs <pkg> <a> <b>`(전 쪽 글자 좌표 대조), `variants.py`, `winshot.py`(에디터 창을 앞으로 올리지 않고 PrintWindow 로 캡처 — 사용자 화면을 뺏지 않는다)

## 컨텍스트 앵커
- (10-19 ~ 10-31 블록은 CLAUDE-ARCHIVE.md 「컨텍스트 앵커 이력」으로 내렸다. 다음에 30k 를 넘으면 11-02 깨끗한 바탕 블록부터)
- **11-02 🔑 깨끗한 바탕 전환(사용자 결정)**: 사용자 「예외가 서로 상충하는게 문제가 아닐까. 일단 예외를 싹다 삭제한 상태로 시작해야하는게 아닌지. 지금 빌더는 두고 다른 걸 만드는 식으로」, HWP 방침 「코어로 옮김」. 스킬 main 은 판 158(y 104/41,554, 패치 418, 커밋 972e9c1)로 비교 기준이며 건드리지 않는다. 새 바탕은 `C:/dev/clean`(git `tree`, master 가 정본, 패치 재적용 없음, 커밋은 로컬뿐). 패치 분류 `classify.tsv`: A 조판 예외 159 뺌, B 기능 137, C 코어 연결 122, D 판단 불가 6.
  - 상충 실례: rhwp 원본 `fit_hwpx_rowbreak_synthetic_cell_lines` 를 옛 패치가 눌러 왔다. 원본 예외도 지울 대상이다.
  - 판 `cl_s15`(`bf1aca6` 앞, 담당 측정, `exe_s11` 은 팀장 직접 재측정으로 일치): y 78, 줄 지움 쪽수 100%(327), 문단 쪽 100%(6,973/6,976), 불일치 106, 저장 줄 쪽수 99.4%, 문단 쪽 99.3%, 불일치 133, x 941, 1,090, HWP 쪽수 60/60(PageCount, 판 158 56/60), HWP 위치 1,482/11,165. 판 158: 줄 지움 쪽수 99.4%, 문단 쪽 98.0%, 불일치 132, x 956, 1,120.
  - 삭제: `typeset.rs`, `pagination/engine.rs`, 옛 표와 글 그리기 몸통 등 ce550e3 이후 약 -6만 줄. 남은 옛 코드: `layout.rs` 13,077, `line_breaking.rs` 5,633, `table_layout.rs` 7,781, `height_measurer.rs` 3,947, `paragraph_layout.rs` 3,015, `height_cursor.rs` 2,495, `float_placement.rs` 1,581, `table_partial.rs` 623.
  - 풀린 쪽수 5개: d076 Word 호환 글꼴 줄 높이, d242 캡션 줄 채우기, d010 각주 줄 채우기와 음수 들여쓰기 자동 탭, d186, d331 첨자 폭 16/25. d162 문단 기준 표 바깥 위 여백. 「25% 규칙」은 틀린 해석이고 명세의 최소 폭 1440 이 맞다(사본 146종 72% → 100%). 274GB 할당 결함은 줄 맞춤 단 폭이 음수(최소 폭으로 해결).
  - 🔴 함정: 한/글 PDF 쪽이 841pt 로 저장되면 세로 0.99894배 착시가 난다(칸 높이 937.0 오판, 보정 938.0). 쪽수는 PageCount 기준이고 PDF 는 모아찍기일 수 있다(h08, h22, h23, h56). 실행 중인 팀원은 SendMessage 가 안 닿을 수 있다: 멈췄다 재개하고 수신 답을 확인한다. 하위 담당 둘이 같은 폴더에 쓰면 커밋이 섞인다(worktree 로 나눔). 세션이 재시작되면 팀원이 사라지니 하위 담당 id 로 재개하거나 새로 띄운다.
  - 시험: 전체 마지막 3,736 통과, 5 실패(3738, 3820, 3821 표 행 안 각주, pol 214 대 215쪽. 4149 시간 비교. 2214 는 기대값 938.0 으로 단독 통과). 지운 시험 약 90개는 `tests_removed.txt`, 분류 `tests_removed_class.tsv`.
  - 🔴 11-03 정정: 위와 그동안의 「저장 줄 쪽수 99.4%, 문단 쪽 99.3%, 불일치 133」은 저장 줄 입력 값이 아니다. nativescore 는 입력에서 줄을 항상 지우며, 두 값은 정답본만 다르다(fresh, oracle). 저장 줄 입력의 쪽수 지표는 없었고 담당이 새로 만드는 중이다. y 대조는 327개 중 315개이고 빠진 12개의 사유는 미확인이다.
  - 🔑 11-03 판별: y 73 은 저장 줄에 기댄 값이다. 한/글은 저장 줄을 안 쓰므로 저장 줄을 버린 판이 실제 규칙 차이다(`671e514` 담당 측정 y 502, x 719, 881, 회귀 1,444, HWP 55/60, 위치 5,111, 저장 판 y 73, x 715, 890, 회귀 537, HWP 60/60, 1,444). 지표는 두 벌로 본다.
  - 삭제 진행(담당 rule-engine-4, `C:/dev/clean/tree`): `height_cursor`, `height_measurer`, 옛 칸 단위 계산, HWP3 빈 쪽 삽입과 문서 내용 비율 추정. 남은 분기 목록 `C:/dev/clean/branches.md`. 키 입력 d137 1만 자 144ms(판 158 175~190ms, 담당 측정). 시험 판단은 측정한 값 그대로의 사본 결과가 있을 때만 기대값을 바꾼다(`#2699` 사본 9, 9, 2). 실행 중인 팀원에게 메시지가 안 닿으니 결정은 멈췄다가 재개해 전달한다.
  - 완료 기준(사용자에게 제안, 다른 말 없음): ① `branches.md` 근거 없는 분기 0, 옛 조판 경로 삭제 ② 표본 쪽수 100%, 글 유실 0, 2pt 넘는 줄 0.2% 이하(HWP 위치 기준은 원인 분류 뒤), 저장 줄 버린 판이 저장 판에 근접 ③ 작업에 안 쓴 새 문서로 같은 지표 ④ 전체 시험, 편집 시험, `--clean --build`, 브라우저, 타이핑 판 158 이하 ⑤ 사용자 확인 뒤 스킬 main 반영, 남은 차이 목록 전달.
  - 🔑 11-03 오후 **판정 기준을 이 PC 정답본으로 전환(팀장 결정)**: 옛 정답본 `test/conformance/out/fresh/rt` 는 10-19 Hwp 13.0.0.866 으로 다른 설치 글꼴(Pretendard, HY 계열) 환경에서 만들어졌다. 이 PC 는 13.0.0.4131. 같은 입력으로 이 PC 정답본 `C:/dev/clean/oracle_pc` 를 만들어 보니 쪽수 다른 문서 12, 줄 나눔 다른 문서 64. 글꼴 지표도 이 PC 에서 다시 뽑음(`sx/met_pc`). 내장 글꼴 폭 표(hft-metrics, 19종)도 옛 PC 실험값이라 다시 잼. 그 판(`c904c97`, 담당 측정): 이 PC 기준 저장 판 불일치 110, 쪽수 97.6%, y 240/40,812, 버린 판 y 376. 이 PC 한/글은 9개 문서 PDF 를 약 0.77배로 축소해 내보냄(원인 미상, 보정해서 잴 것). 금칙은 줄 나눔 단위별 규칙(글자 단위면 137자 모두, 한글 어절 + 라틴 글자 단위면 라틴 31자, 사본 3종). 미설치 글꼴은 「편집기가 없다고 알린 글꼴은 한/글 내장 한컴바탕 대체」 규칙 하나와 사본으로 잰 폭 표. 앞서 적은 옛 정답본 기준 수치(쪽수 100%, y 73 등)는 그 환경에서만 맞다.
  - 🔑 11-04 **저장 줄 규칙(사본 sx/seg_probe.py, cell_seg_probe.py)**: 한/글은 줄 flags 에 0x60000 이 있고 horzpos, horzsize 가 계산값과 같은 줄은 저장 textpos 가 틀려도 그대로 쓰고, 처음 무효인 줄부터 다시 나눈다(본문, 칸 같음). 그래서 실제 문서는 저장 판이 주 지표, 「버린 판이 실제 규칙 차이」라는 11-03 판단은 틀렸다. 정답본 줄은 모두 유효해야 하므로 엔진이 무효로 보는 정답본 줄 수가 엔진 기하 결함 지표(본문 482 → 8, 칸 290 → 3). HWP3 줄 정보는 한/글 변환본 줄 시작과 같아 「줄 시작만 믿는 저장 줄」로 씀. 그 밖에 띠 조각(양옆 두 조각, textFlow), HWP3 어울림 LARGEST_ONLY, 글자 단위 여백 1 = 5 HU, 쪽 번호 기준선, HWP3 12000 문턱 삭제, 측정 도구 `&quot;` 착시 수정(HWP 위치가 옛 값보다 26 작게 나옴).
  - 11-04 판 g27(`C:/dev/clean/tree` 888d7e6, 팀장 직접 재측정 = 담당 값): 저장 판 불일치 89, 쪽수 97.6%, y 250/41,734(0.6%), x 739/1,143, 입력 그대로 불일치 1 / 버린 판 y 383 / HWP60 60/60, 1,224(버린 2,008) / HWP3 17/17, 1,016/37,199 / lib 3639+0 / 키 1만 자 중앙 133ms(판 158 176ms). 남은 분기(branches.md 888d7e6 전수): 옛 13, 후보 2, 임시 7, 미해명 1, 옛 조판 파일 26,223줄 대 새 코어 6,293줄. 담당 rule-engine-12 가 옛 코드 삭제 중. 🔴 실행 중인 팀원에게 SendMessage 가 거의 매번 안 닿는다: 결정은 TaskStop 후 재개 메시지로 주고 「지시 수신」 답을 확인한다.
  - next_steps(담당 rule-engine-4): 버린 판 y 와 HWP 위치 묶음 → 저장 줄 입력 쪽수 지표와 빠진 12개 → 줄 끝 빈칸 사본, edit_sequence 건수 → `hwpspec`, `hwp3-sample16` → 임시 분기(저장 줄 표지, `drop_stale_saved_lines`) 삭제 → `layout_shape_item`, 그림 위치, 옛 줄 나눔 경로 삭제. 그 뒤 팀장: 표본 밖 검증, `--clean --build`, 브라우저 `··` 확인, 스킬 main 반영은 사용자 확인 뒤. 릴리스, 푸시는 요청 때만. 앵커의 착안점 문구 때문에 dev 푸시 전 사용자 확인.
- **11-21 멈춤(사용자 「이번주 토큰을 많이 썼군. 지금 하는 것까지 하고 잠시 멈춰보자」)**: master 는 7ec35f9 그대로. 담당 셋(rule-engine-24, defect-diag-12, newdoc-fix-12) 모두 멈춤, 상태는 각 progress*.md 끝.
  - 조판(r24 계열, wt_r17 가지): r24B~E 와 nvfix e610352, 998fa7c 를 모은 r24F 는 7i 나빠짐 0, 해시 510 같음, wasm32 통과, itall 8411/189 새 실패 1(visual_baseline k-water-rfp 왕복 40px). 원인은 불러오기 reflow 가 세로쓰기 칸을 가로 폭으로 나눈 것(VERTICALALL 파서 고침 af79308 이 드러냄), 658ce1a(r24G)로 고침. r24G 측정 + itall(`/c/dev/tmp/r24/jobG.sh`, 결과 `sx/itall24_r24G.txt`, `nv/all_r24G.log`)은 잠금 아래 무인으로 돎. 다음: r24G 결과 → master → nvfix f06941e, 5f7cc63, 6af08a1 집기 → 세로 칸 한/글 저장 줄 폭 7940 사본
  - 새 문서(nvfix): f06941e(12f 캡션 번호 일반 규칙, 끝 갭, 줄 머리 복구 삭제), 5f7cc63(12h 칸, 글상자 안 머리말 규칙 줄, 사본 12판 0.08pt 안), 6af08a1(12g 닿지 않는 대체 갈래 삭제). 모두 나빠짐 0, 통합 새 실패 0. 400 HU 대체값 0회, emptynl 576회(어느 시험인지 미확인), 12h 해시 무변화 이유 미확인, 값 진단 다시
  - 진단(diag 7207b9e = master + D 글상자 안 쪽 감추기 + E 그림자 비킴 + 측정 exe 인쇄 프로필, 🔴 기준 해시가 h24 세 쪽 바뀜): 바뀐 쪽 모두 한/글 PDF 쪽, 나빠짐 0, 새 HWP 글 유실 0. 🔴 통합 실패 516 이 다른 판(189, 201)보다 약 327 많은데 환경 탓인지 미확인, 해소 전 master 반영 안 함
  - 🔴 팀원은 측정 끝 알림을 받지 못하고 멈춘다(11-20 밤 9시간 정지). 팀장이 끝 표지(J4DONE 등)를 `until grep` 백그라운드로 직접 지켜 깨운다
- **12-02~12-03 진행(/goal 계속, master 7ec35f9 → 199415b, 근거와 판정 수치는 `C:/dev/clean/branches.md` 끝 항목들)**: df95e1e(⑮a 양식 캡션 x) → f80f5d2(⑮c 양식 캡션 기준선 = 개체 위 + h/2 + (1/2 − descent) x 크기 + 29 HU, 사본 JOB19~21) → 804c945(SPREAD 2판) → c62e72b(SPREAD 3판 칸 폭 max(안 글자 전진, U+3000), CS15 사전 예측 18/20) → c98eba6(⑥ 글상자 안 개체 기준 영역, JOB28~31 90 사본) → 199415b(각주 영역 높이를 코어 하나로, 구분선 75 HU, FN1, FN2). 모두 해시 나빠짐 0, 통합 8408/186 새 실패 0, lib 3779/0.
  - 완료 기준 현황: ② 쪽수 다섯 묶음 100%, hwpx 2pt 넘는 줄 0(새 HWP 21줄은 저장 줄 비교 착시로 확인, JOB25~27), 글 유실은 d223(깨진 표, 맞추지 않음)뿐 ④ `--clean --build`(v0.8.6 + 199415b, cb199) 통과, 타이핑 47~62ms(판 158 181~197) ① crit1.md, crit1b.md 로 옛 판단 9 중 ③④⑥ 닫음, 남은 것 ①②⑤⑦⑧⑨(⑤⑦은 FL 사본 대기), 세로쓰기 Q4-D2 는 편집기 기능 경로로 재분류.
  - 진행 중(한/글 작업은 사용자 hwp.exe 가 닫히기를 잠금 밖에서 기다림): 칸, 글상자 안 문단 채움 미그림(rule_text.rs 1018, JOB32a/32b), 높이 0 표 미그림(line_breaking.rs 313 inline_control_size_hwp, 브라우저 d010 이 빈 원인, JOB34), 통합 실패 31 분류와 이 PC 정답본(oracle_it, 시험 pdf/ 는 이 PC 한/글 판이 아님).
  - skill_pending: 스튜디오 public/fonts 심볼릭 링크가 18바이트 글 파일로 배치(웹 글꼴 404, 판 158 도 같음), editor rhwp_layout.mjs 「높이 0 으로 열어 재기」가 새 엔진과 안 맞음.
  - 정리 대기(삭제는 사용자 승인): `C:/dev/clean/oracle_pc/rt/.claude/launch.json`(브라우저 시험이 만듦, 지표 영향 없음), 진단 작업 트리 wt_rbdiag, wt_pb1, wt_d13cdiag, wt_d13gen, wt_fndiag, wt_del1.
  - 🔴 함정: 한/글 작업을 itlock 안에서 사용자 hwp.exe 를 기다리게 걸면 잠금을 쥔 채 다른 담당을 막는다(12-03 3시간). 순서는 잠금 밖 대기 → itlock → hwpguard. 스크립트를 이름 치환(sed)으로 만들면 경로 줄도 바뀐다(wt_tb30 → wt_tb40). 빌드 뒤 판정을 잇는 대기 프로세스가 소리 없이 죽을 수 있다(fnjwait2), 끝 표지만 믿지 말고 프로세스를 본다.
- **12-07 07:15 멈춤(사용자 「지금 작업까지만 하고 멈추라. 토큰은 다른 곳에도 써야하니」)**: master 10aa931(nf13-en32 미주 번호 자리, 통합 8414/182 새 실패 0). 담당 셋 모두 멈춤, 돌고 있는 빌드와 hwp 없음. 상태는 각 progress*.md 끝 「12-07 멈춤」 절.
  - 조판(rule-engine-25, progress.md): hwpspec 179 대 한/글 178. 사본 S0~S8 로 나뉘는 표는 한/글이 엔진 쪽 끝 한계보다 470 ≤ δ < 520 HU 더 받음(위, 아래 여백, 캡션, 앵커 줄 간격과 무관), 나뉘지 않는 표는 δu < 50. 후보 475(캡션 글 높이 950 의 절반), 483. 다음: 캡션 글 크기 바꾼 사본(예측 먼저) → 그 양을 rule_flow 첫 조각 한계에 규칙으로 → 판정 묶음. 미커밋 wt_srb, wt_hsd
  - 자동 번호(newdoc-fix-13, progress_nv.md): 규칙 H2(그림, 표, 수식 numberingType 개체를 문서 순서로 셈, 캡션은 주인 개체 번호, 본문 autoNum 은 현재 값) annum2 5/5. HWP3 은 한/글 변환본대로 그림 PICTURE, 표 TABLE 채움. wt_annum(nf13-annum) 미커밋 3 파일 +40 −6, 예측 pred_anj_add d18cd71a. 재개: `bash /c/dev/clean/nv/c13/anjrun.sh`, 끝 표지 anj.txt ANJDONE
  - 수식(defect-diag-13, progress_diag.md): 가로는 바깥 여백을 줄 폭과 원점 모두에(24/24). eqtac(c9db853)의 세로 고침은 틀림(원래 엔진이 한/글과 같음), 앞선 「세로 H2b 맞음」은 한/글 상자 추정 착시. issue_1308 기대값 변경 근거 없음. 다음: eqtac 을 가로만 남긴 판으로 예측 먼저 → 10aa931 위 별도 트리 재판정
  - 🔴 담당은 측정 끝을 못 듣고 멈춘다(12-05 18:02 ~ 12-07 07:05 정지). 끝 표지를 팀장이 직접 지켜 깨운다
- **12-13 11시 멈춤(사용자 「토큰이 부족하네 일단 또 한동안 멈춰라」, 담당 셋 주간 한도 도달)**: master 10aa931 → 7cb9c6d(근거와 판정 수치는 `C:/dev/clean/branches.md` 끝 항목들). 담당 셋(rule-engine-27, newdoc-fix-15, defect-diag-15) 멈춤, 돌던 빌드(tqfix b24)는 팀장이 끔, 한/글 없음. 상태는 각 progress*.md 끝.
  - 올라간 것: 표 세로 자리 코어화(칸 안 표, 바탕쪽, 머리말 쪽 기준, 캡션, 음수 오프셋), 머리말, 꼬리말 코어 쌓기(칸 안, 폭별, 옛 흐름 누적 삭제, 모형 M 개체 자리, 한 문단 개체 모두 그리기, 대체 갈래 삭제), 수식(전진표 이 PC 한/글 PDF 측정, 분수, 연산자, 첨자 0.68, 근호 0.5, 글꼴별 표, 괄호, 이웃 간격, 그리스, 함수 이름, 큰 연산자), 양식(글자 모양 0 번, 누름 단추 캡션, 장평), 부호 있는 오프셋 글 0 으로 읽기
  - 🔴 함정: hwpx 사본에 음수 오프셋을 「-1500」 처럼 쓰면 한/글은 0 으로 읽는다(& 0xFFFFFFFF 로 쓸 것). Git LFS 때문에 upstream 로컬 clone 이 끊김(GIT_LFS_SKIP_SMUDGE=1). master 가 자주 움직이면 팀장이 wt_lead 에서 cherry-pick 해 올린다
  - 완료 기준 ④ a, b: master 04dfe13 에서 --clean --build 통과, 편집 13/13, 타이핑 키 중앙 59ms(판 158 192ms). c) 브라우저 br.py 미실행. 최종 master 로 다시 돌릴 것. 실패 사본 폴더 ed_04dfe13, ed_04dfe13_lp(각 1~2GB) 삭제는 사용자 승인 대기
  - 미반영: 조판 TQ(쪽 끝 앵커 위아래 표 음수 오프셋 통째 다음 쪽, wt_cap26m rule_flow.rs 미커밋 +17, 사본 tt0 근거), 수식 d15ml(wt_d15ml, 줄 바꿈 #, 행렬, 대문자 첨자. SMALLMATRIX, VMATRIX 파서 결함과 LADDER 사본 확인 전에는 골든 승인 안 함)
  - 다음: 위 둘 판정 → 새 문서 ③(글자처럼 도형 영역)과 남은 목록 → 수식 CASES, EQALIGN, PILE 행 간격, lim → 완료 기준 ③ newval2(스크립트 sx/meas_nv2.sh 준비됨, 봉인 유지) → ④ 최종 → ⑤ 사용자 확인
- **12-17~12-18 진행(사용자 「계속」, 팀장 혼자, master 7cb9c6d → 1d94aaf, 로컬 커밋만)**: 근거, 예측, 판정은 `C:/dev/clean/branches.md` 끝 항목들.
  - 올라간 것: 수식 규칙 실측(첨자, 근호, 큰 연산자, 놓는 자리), 새 문서 묶음에서 드러난 쪽 나눔, 띠, 단 균형, 저장 줄, Word 대상 규칙, 칸 안 다단(사본 140개 중 137개)
  - 완료 기준 ③ newval2(봉인 해제 12-17. 첫 측정 043f407: HWPX 82/84, HWP 33/34). 지금 저장 판 쪽수 84/84, 34/34, 글 모자람 0, 줄 불일치 51, 버린 판 HWP 29/34
  - 판정 nva12: 해시 변화 0, lib 3608/0, 통합 실패 178(기준 181, 새 실패 1 은 임시 파일 이름 겹침), 편집 13/13, wasm 통과
  - 새 도구: `sx/charpos.py`(글자마다 한/글 PDF 와 2pt 대조, HWPX 와 HWP), `/c/dev/tmp/d14/smpdiff.py <exeA> <exeB>`(시험 문서 976개를 두 판으로 비교), `lnpos.py`(쪽의 줄 위치 나란히). 🔴 표본에 없다고 안 만든 꼴이 시험 문서에 있었다. 새 규칙은 판정 전에 smpdiff 로 바뀐 시험 문서를 먼저 본다
  - 🔴 `C:/dev/clean/tree` 는 분리 HEAD 로 쓰던 폴더다. master 는 참조라서 올린 뒤 `git log -1 master` 로 확인한다
  - 다음: 글자 위치 큰 묶음(v004, v006, v083, v007, v060, w002, w005 가로) → 기준 ① 남은 목록(progress_nv.md) → ④ 최종 master 로 cb.sh, br.py(브라우저, 아직 한 번도 안 돌림) → ⑤ 사용자 확인 뒤 스킬 main
- **12-18~12-20 진행(팀장 혼자, master 1d94aaf → e66da17, 로컬 커밋만, 근거는 `C:/dev/clean/branches.md` 끝)**: nva27 칸 각주 앵커 줄 쪽, nva28 nva32 테두리 글자 겹침, nva29 줄 머리 빈칸, nva30 nva31 기울임과 한양 넷 글자 폭, nva34 대상 Word 줄 끝 금칙 묶음, nva35c 각주 표시 장식 구역 값, nva36 칸 흐름 개체 단위. nva33 은 사본으로 틀려 기각. 판정은 매번 해시 0, lib 3608/0, 통합 8430/177 새 실패 0, 편집 13/13, wasm, 시험 문서 976 변화 0
  - 12-20 /goal 「목표달성 작업 이어서」: 강조점 nva37(사본 ep, 예측 맞음 4/5). 한/글은 강조점을 결합 문자 글자로 함초롬바탕, 크기 높이 x 장평, 빈칸 빼고 글자마다 그린다. 엔진 `renderer::emphasis_marks` 하나를 svg, web_canvas, skia 가 씀. newval2 v018, v019 없음 16 → 0. 판정 chaina37 진행 중(`/c/dev/tmp/d14/chaina37.log`, 끝 표지 CHAIN37DONE)
  - 🔴 측정 도구 `sx/charpos.py`: pymupdf rawdict 의 결합 문자 원점은 틀린다(앞 묶음 끝으로 몰림). 강조점만 texttrace 원점으로 고침. 고친 도구 기준 nva36: HWPX 세로2 28 가로2 35 없음 18 / HWP 세로2 86 가로2 170 없음 17
  - 🔴 사용자가 12-20 에 이 폴더와 REA 를 `.skills` 아래로 옮김. `C:/dev` 사본 생성기 127개와 REA 참조 23개의 옛 경로를 바꿈. 옛 경로가 남은 스크립트는 `import` 단계에서 멈춘다(`probe_defaults` 없음)
  - nva37 커밋 d153849(master): 통합 8430/177 새 실패 0, 시험 문서 976 중 강조점 2문서만 바뀜
  - nva38 커밋 b555c16(master): 없는 글꼴 그림 문자 폭(사본 ej), 회전 묶음 자식 글상자 줄 폭과 글 자리 = 행렬로 옮긴 자식의 바깥 상자(lw2, w019 「관계」, 첫 판 「묶음 sz」는 h10 23쪽을 나쁘게 해 고침), 문단 머리 표식 세로 정렬, 각주 안 위첨자 번호(사본 sp2: 구역 footNotePr 값이 정함, 0.75배, 0.21em 올림). newval2 HWP 가로2 170 → 111, 세로2 86 → 64. 통합 8430/177 새 실패 0
  - 🔴 새 작업 트리에는 git 추적 밖 자료(samples, tools/*, tests/generated 등 18,355 파일)가 없어 lib, 통합 시험이 「파일 없음」으로 깨진다. 판정 전에 wt_d15ml 에서 채운다(branches.md 끝)
  - 완료 기준 ④ 최종(b555c16) 통과: cb.sh(편집 13/13, 타이핑 51ms 대 판 158 178ms), br.py 첫 실행 다섯 문서 정상(br.py 대기 조건 두 곳 고침, branches.md 끝)
  - 기준 ① 현황 `C:/dev/clean/crit1_1220.md`: 옛 판단 9 모두 닫힘, 근거 없는 분기 0, 옛 조판 파일 합 3,322줄(11-04 26,223). 기준 ② 표본: newval2 2pt 넘는 글자 HWPX 63/669,540, HWP 175/592,756, 쪽수 100%
  - nva39 커밋 7246c81(master): 강제 줄 바꿈 뒤 글자 겹침 자리(w009 77쪽). 통합 새 실패 0, 해시와 시험 문서 976 변화 0
  - newval2 남은 차이는 고칠 수 없는 것(하이픈 사전), 기능(메모 표시), 미해명(v015 35쪽, 결합 부호 줄), 압축 줄 몫뿐(branches.md 끝)
  - 최종 master 7246c81 로 cb.sh(편집 13/13, 타이핑 51ms), br.py(다섯 문서) 다시 통과. 다음: ⑤ 사용자 확인 뒤 스킬 main 반영
  - 기각, 미정: 덩어리 하이픈 확장(사본 uh 151 → 149, 사전 차이. 옛 TeX hyphen.tex 도 한/글 사전과 안 맞음), 결합 부호 뒤 빈칸(사본 cm2, 아랍 숫자 앞에서만 안 늘어남)
- **12-20 ⑤ 스킬 main 반영 완료(사용자 승인 「반영」, 「큰 차분 하나」, 「함께 반영」, 로컬 커밋만)**: 스킬 1433a66, 93a648e, c448529. 근거는 `C:/dev/clean/branches.md` 끝 「12-20 ⑤」.
  - 스킬 엔진은 이제 `editor/engine/engine.patch`(v0.8.6 대비 tree 7246c81 차분) 하나를 setup 이 git apply 해 빌드한다. 옛 엔진 패치 .rs 418, 규칙 코어 4, revert_patch.py 삭제. 엔진을 고치면 tree 에서 차분을 다시 만들어 바꾸고 `setup.mjs --clean --build`
  - 폭 표 도구는 fm7l, 한/글 실측 자료는 저장소 밖 `~/.claude/cache/hwpx-editor/metrics`(다른 PC 에는 없다. 없으면 공개 hft-metrics.json 만 읽음)
  - 검증: 그린 SVG 445문서 3,947쪽 같음, setup --clean --build, 편집 13/13, br.py 다섯 문서, 웹 글꼴 폴더, 폭 표 118/118 측정 지표와 같음, 새 clone 차분 적용
  - 🔴 함정: core.autocrlf=true 라 engine.patch 가 커밋 때 LF 로 바뀌어 저장됐다(원래 CRLF 줄 3,829). `.gitattributes` 의 `-text` 와 다시 add 로 고침. 차분을 바꿀 때 `git ls-files --eol` 이 i/mixed 인지 본다
  - 남은 것(요청 때만): 푸시와 릴리스(prebuilt.json 이 옛 묶음이라 pre-push 훅이 막는다. release.mjs 뒤 prebuilt.json 커밋), 다른 PC 용 실측 자료 전달 방법, 남은 차이 목록(branches.md 끝)
- **12-21 푸시, C:\dev 이전, 다른 프로젝트 반영(사용자 지시)**
  - 스킬 main 8a8c1c0 을 origin, hwpx 두 원격에 푸시(릴리스 editor-e8232642ae73, README 갱신). 이 폴더 dev 는 푸시하지 않음(확인 대기)
  - 🔴 `C:\dev` 의 clean, tmp, prune, re, ref, hv, pwrun, dl 은 `D:\.completed\hwpx dev` 로 옮기고 `C:\dev\<이름>` 은 정션으로 남겼다(옛 경로 그대로 동작, 안쪽 정션 954개 다시 만듦, 기록 `D:\.completed\hwpx dev\_move.log`). 빌드 캐시 target* 와 cb199, 10월 낱개 로그는 삭제. C 에 남긴 것: cargo, rustup, mingw64(환경 변수), sftpgo(돌고 있는 drive.egpt.kr 서버). C 여유 485 → 948GB
  - 다른 프로젝트 전수 조사(old, 보관, 아카이브, .test 제외, .years 포함): 스킬을 경로로 부르는 스크립트 160개는 없는 이름 0. 고친 곳: `.deploy/2610 HWPX PWA`(site 다시 빌드, ot-fuzz 21/21, e2e-p2p 일치, 배포 승인 대기), `.deploy/notion2hwpx`(vendor 동기화 32a1cd5, 함초롬바탕 유지 de7f8d8, 배포 승인 대기). 학교교육과정 위키는 원본 rhwp v0.9.2 끼워 넣기 API 를 써서 그대로 둠(v0.8.6 화면은 8개 호출 중 loadFile 만 지원)
  - 원본 rhwp 는 v0.9.3(12-21, v0.8.6 뒤 약 1만 커밋, renderer 23.7만 → 46.5만 줄). 제안: 바탕을 v0.9.3 으로 올리고 우리 조판 코어를 다시 얹기, 먼저 시험 적용으로 충돌 규모 측정(사용자 답 대기). 받아 둔 소스 `~/.cache/rhwp-src/v0.9.3`
  - 12-21 오후(사용자 「순차적으로 다 하자」): 협업 사이트 배포(두 주소 wasm md5 6a0b7402), notion2hwpx Cloud Run 재배포(리비전 00020-xiw, 공개 노션 페이지로 후보와 운영 확인), 이 폴더 dev 푸시(9e9c715, 가드 통과). 위키는 그대로
  - v0.9.3 시험 적용(`C:/dev/clean/rebase093/trial_v093.tsv`, 도구 trial_apply.py, 트리 변경 없음): 차분 389 파일 중 그대로 붙는 것 277(새 코어 15 파일 2.5만 줄 포함), 충돌 111(9.4만 줄, 대부분 옛 조판 삭제: table_layout, layout.rs, paragraph_layout, line_breaking), 대상 없음 1. 충돌 영역 renderer 42, document_core 26, parser 12, serializer 12, model 10. 본작업(바탕 올리기)은 사용자 결정 대기
- **12-21 v0.9.3 바탕 올리기 본작업 시작(사용자 「시작하자」, master 와 스킬은 통과 전까지 그대로)**: 기록 정본은 `C:/dev/clean/rebase093/progress.md`
  - 작업 트리 `C:/dev/clean/wt_r093`(가지 `r093`), 빌드 캐시 `C:/dev/clean/target-r093`. 엔진 저장소에 코드 경로만 담은 스냅샷 가지 `up-v0.8.6`, `up-v0.9.3`. 참고 트리 `refs/r093/{markers,zdiff3,xtheirs}`
  - 3방향 병합 충돌 184 파일. 방침: 충돌 파일 기본은 원본 판, 옛 조판 경로(layout, composer, pagination 등)와 측정 기반(style_resolver, font_metrics_data, overlays), 조판 트리에 묶인 rendering.rs, cursor_rect.rs 는 master 판. 수식 폴더는 원본 판(우리 실측 규칙을 다시 얹을지는 뒤에 대조). 조각 단위 자동 풀기는 문법과 뜻이 깨져 쓰지 않음
  - 원본 옛 조판 파일 381개와 보조 모듈 17개 삭제(`deleted_upstream_pipeline.txt`, 아랍 문맥 글자꼴 같은 원본 기능이 조판 경로 안에 있어 함께 빠짐: 뒤에 되살릴지 판단)
  - 도구: `apply_policy.py`, `hunks.py`(충돌 조각 보기와 풀기), `port/lib.py`(master 에서 항목 떼어 넣기), `port/p01_paragraph.py`, `p02_model.py`, `prune_mods.py`. 우리 변경 보관 `ours_patches/`(137 파일)
  - 컴파일 오류 흐름(cargo check --lib): 1056 → 734 → 342 → 215(이름 해석 단계. 이 뒤 형 오류 단계가 따로 나옴). 호환 층 `src/renderer/composer/upstream_compat.rs`(원본 호출부가 부르는 줄 위치 다시 계산은 규칙 코어에서 빈 함수)
  - 12-21 오후: `cargo check --lib --bins` 통과(가지 r093 c6df92fb, 로컬). 표본 hwpx 327개 모두 열리고 쪽수 327/327 한/글과 같음(`/c/dev/tmp/r093run/pc.sh`, pccmp.py), 문서 40개 SVG 내보내기 멈춤 0. 조판은 master 규칙 코어, 그리기와 편집 명령은 원본
  - 방침 변경: `queries/rendering.rs` 는 원본 바탕에 master 쪽 나누기 함수를 넣음, `commands/text_editing.rs` 는 master 판. 보기 창 단위 조판과 내보내기 때 줄 다시 적기는 규칙 코어 전체 조판으로 대신(판정 때 여는 시간, 편집 뒤 저장본 확인)
  - 아직 잇지 못한 자리는 `r093-stub` 표지(약 110곳: 편집 명령 진입점, 글꼴 진단, 원본 저장 줄 보조). `grep -rn r093-stub src` 가 0 이 되어야 단계 A 끝. 도구는 `rebase093/port/`(stub_callers.py, unstub_up.py, realize.py, del_dead_stubs.py)
  - 12-21 저녁~밤(가지 r093 0699f643, 로컬): 단계 B(우리 변경 다시 얹기) 파서부터. HWPX 파서(section, mod, header), HWP5 본문 파서 병합, 규칙 파서 함수는 `parser/rule_parse.rs` 로 모음. newval2 글자 위치(exe_r093d): HWPX 84문서 중 83, HWP 34문서 중 33이 master 와 같음(쪽수 모두 같음). 남은 v083, w002 는 원본 모형이 하이픈 표지(비트 19)를 지운 것(p32 로 고침, 재측정 중). 고친 원인: 불러오기 첫 쪽 나누기의 band_fit_pending, HWP 저장 줄 표지, 각주 모양 바이트 순서
  - 도구: `/c/dev/tmp/r093run/meas.sh <이름>`(빌드 + newval2 측정, 끝 MEASDONE), `wide.sh <이름>`(일곱 묶음 + 시험 문서 976 을 master exe_nva39 와 쪽수, 문단 쪽, 규칙 줄로 대조, 끝 WIDEDONE), `lsdiff.py`, `cpcmp.py`, `svgcmp.py`, `linex.py`
  - 사용자 확인(12-21): 조판은 원본을 따르지 않는다. 이번 한 번 바탕을 올린 뒤 원본은 필요한 기능이 생길 때만 골라 받는다
  - 12-21 밤(가지 r093 de5c74f8, 로컬): 단계 A 끝(임시 대체 0, 시험 코드까지 컴파일). 조판 대조 wide_r093g: 일곱 묶음 모두 master 와 같고 시험 문서 976 중 975 같음. lib 3,580 통과 6 실패(원본 새 규칙과 master 규칙이 맞서는 자리, 판단 대기). 통합 it_g: 통과 12,236 실패 1,768, master 와 이름 대조 새 실패 68(환경을 채우기 전 385), 원본 새 시험 실패 1,685(절반가량이 원본 조판 기대값), master 에만 있던 시험 722
  - 통합 시험은 전용 트리 `C:/dev/clean/wt_r093t`(캐시 target-r093t)에서 `/c/dev/tmp/r093run/itall.sh <이름>`(끝 ITALLDONE), 대조 `itcmp.py <master 로그> it_<이름>.log <접두>`. master 기준 로그 `C:/dev/clean/sx/itest_nva39.log`(8,430/177), lib `C:/dev/tmp/d14/gm_lib_nva39.log`
  - 🔴 함정: 원본 clone 은 autocrlf 로 CRLF 라 거기서 복사한 자료는 해시가 달라진다(up_lf 에서 복사, `rebase093/sync_lf.py`). 시험 트리의 samples, pdf, mydocs 는 정션이 아니라 실제 사본이어야 한다(경로 정규화로 「저장소 밖」 판정). 이상 징후 기준선(text_overlap, off_canvas, body_overflow)은 원본 조판과 원본 검출기로 잰 값이라 우리 조판과 바로 비교할 수 없다
  - PDF 가져오기는 미연결(원본 조판 함수를 부름), 수식 규칙은 아직 원본 판, 스튜디오 패치 7개는 v0.9.3 화면에 안 붙음
  - 12-22 새벽(가지 r093 06a66946 근처, 로컬): it_h 통과 12,254 실패 1,750, master 대조 새 실패 61. 쪽수 정답지(한/글 PDF 약 1,080 문서)는 새 표본 6종 10건만 다르고 master 도 같은 값이라 기존 격차로 적음(`rebase093/gaps_newdocs.md`). wasm 빌드 통과(`/c/dev/tmp/r093run/pkg_a`, 17.0MB), 편집 시험 master 13/13 대 r093 12/13(edit_sequence tacOn → rowHigh → rowLow, 담당 r093-libfix), 타이핑 키 중앙 67ms 대 master 55ms(부하 중 측정, 다시 잴 것)
  - 그리기 대조 도구 `svgall.py`(master CLI `C:/dev/clean/exe_m39cli.exe` 와 보이는 글자 자리 비교): 시험 문서 976 중 같음 675 → 757(담당 r093-draw, 작업 트리 wt_r093e 가지 r093e. 수식, 양식, 강조점을 master 판으로). 화면 이식(담당 r093-studio, 사본 `C:/dev/clean/rebase093/editor_r093`, 스킬은 그대로): 화면 패치 모두 붙음, setup --build 통과, headless 브라우저 확인. 미확인은 그림 끌어 옮기기 계열
  - 🔴 함정: 묶음 생성 도구(`scripts/rust-test-suite-manifest.mjs`)는 정션 경로나 정션인 scripts 폴더에서 돌리면 아무 일도 하지 않고 rc 0 으로 끝난다. 실제 경로(`D:/.completed/hwpx dev/clean/...`)에서 돌리고, 새 시험 파일 편입은 `--adopt-new`
  - 12-22 아침(가지 r093 5556033d, 로컬): 담당 둘이 사용 한도로 멈춰(12-24 15시 재개) 팀장이 이어받음. 판정: 일곱 묶음 628문서 조판이 master 와 같음, 시험 문서 975/976, newval2 글자 위치 같거나 나음, 통합 it_n2 새 실패 19(목록 14, 원본 전용 1, 구획 번호만 바뀐 3, IR 왕복 1), 편집 13/13, 타이핑 58ms(master 49, 판 158 176~197), 화면 사본 아홉 문서 쪽수 한/글과 같음. 목록 `rebase093/tests_upstream_only.tsv`, `tests_master_stale.tsv`. 남은 것: IR 왕복 8건, 원본 새 시험 실패 1,583 분류, 사본 setup.mjs 를 엔진 차분 꼴로, 스킬 반영은 사용자 확인 뒤
  - 🔴 함정: 끝 확인 사슬(`tac/final.sh`)은 LC_ALL=C 라 편집 시험이 9/13 으로 나온다. `edtests93.sh` 는 로캘 없이 따로 돌린다. 빌드나 시험이 도는 동안 같은 트리 소스를 고치면 결과가 섞인다(멈추고 다시 건다)
  - 12-22 낮(가지 r093 4e4d17bb, 로컬): IR 왕복 래칫 통과(284 → 0: 버린 줄의 문단 머리 줄 수, 갈린 구역 끝 표지, 단 정의 없는 구역의 적힌 쪽 설정을 읽을 때 채움, 기준선 한 줄). 최종 앞 판 1000d8cd 전체 재판정은 앞과 같음(일곱 묶음 같음, 통합 새 실패 19). 원본 새 시험 실패 1,583 의 77% 는 원본 조판 기대값. 사본 `rebase093/editor_r093` 에서 깨끗한 빌드(v0.9.3 받기 → 엔진 차분 20.9MB → wasm → 화면) 통과, 그 빌드로 편집 13/13, 타이핑 60ms, 아홉 문서 쪽수 한/글과 같음. 남은 것: 스킬 반영(사용자 확인 대기), 깨끗한 빌드 wasm 이 본 트리 빌드와 바이트가 다른 이유, 헤드리스로 못 본 것(인쇄, 앱 창, OS 키보드와 마우스)
  - 12-22 13시(r093 4e4d17bb 전체 재판정 끝): 일곱 묶음 628문서 같음, 시험 문서 975/976, 통합 it_n4 새 실패 18 모두 목록에 있음(목록 밖 0). 깨끗한 빌드 wasm 이 본 트리와 다른 이유: `git apply` 가 autocrlf 로 사전을 CRLF 로 풂(사본 setup 이 `-c core.autocrlf=false` 로 붙이게 고침, 소스 바이트 일치) + 빌드 경로 문자열(같은 소스도 환경에 따라 수 KB 다름, 바이트 일치는 판정에 못 씀). 스킬 반영과 창 기반 시험은 사용자 확인 대기
  - 🔑 12-22 오후 **스킬 main 반영 완료(사용자 승인 「반영」, 로컬 커밋만)**: 스킬 770aefe, b1b016f, ac63ab4(새 표 번호 고침: 동시 편집 시험 20/21 → 21/21). 엔진 차분은 이제 rhwp v0.9.3 대비(20.9MB, 만든 법 `editor/engine/README.md`), 엔진 작업 기준은 `C:/dev/clean/tree` 가지 `r093`(10e67fbf, 작업 트리 wt_r093). 협업 사이트는 새 엔진으로 로컬 빌드와 시험까지 끝, 배포 승인 대기. master 7246c81 은 v0.8.6 바탕으로 남음. 스킬에서 --clean --build, 편집 13/13, 아홉 문서 통과. 창 기반 키 시험은 앞 에디터와 같은 결과(통과 4, 실패 2: Ctrl+M,R, Ctrl+Shift+C. keys_app.py 의 창 제목이 옛 형식이라 임시 사본으로 돌림: skill_pending). 남은 것: 푸시와 릴리스(요청 때만, prebuilt.json 옛 묶음), 쪽수 격차 7종(`rebase093/gaps_newdocs.md`, kaf_appendix 54 대 56 포함), 원본 새 기능 미연결(머리말, 각주 경로 편집, PDF 가져오기), 다른 프로젝트(협업 사이트, 위키) 재반영 여부
  - 12-22 저녁(사용자 승인 「배포」, 「푸시와 릴리스」, 「키 시험 실패 원인, 위키를 우리 엔진으로, 원본 새 기능 연결」): 협업 사이트 배포(두 주소 wasm md5 bb906c28), 스킬 릴리스 editor-8f9142f2a47a 와 푸시(e6157df, 미푸시 0). 키 시험 실패 원인은 단축키가 아니라 `cli goto`: 각주나 글자처럼 개체가 든 본문 문단에서 플러그인이 글 길이를 넘기고 스튜디오 focusBodyParagraph 는 커서 축 길이와 비교해 늘 실패(옛 에디터도 같음, 고칠 곳 `plugin/claude-plugin.ts` goto, 스킬 수정은 승인 대기). 위키용 빌드(원본 v0.9.3 화면 + 우리 엔진)는 `C:/dev/clean/rebase093/wiki_studio`: 절 99개 중 쪽수 96 같음, 다른 3개는 한/글이 새 빌드와 같음, 겹침 374 → 254. 위키 폴더 교체, 쪽 그림 다시 만들기, 배포는 승인 대기. 원본 새 기능 연결은 가지 r093e 에서 진행(머리말 안 경로 편집 일부, 남은 목록은 progress.md 끝)
  - 12-22 밤(사용자 「고쳐라」, 「위키는 새 빌드가 나오면 교체」): 스킬 3ec94d9 goto 고침(로컬, 푸시와 릴리스 안 함). 엔진 r093 668024e8(머리말, 꼬리말 안 표를 경로로 고치기, 머리말 등 그릇 안 표 편집 뒤 측정 다시: 관련 시험 33 중 30, 끝 확인과 ot-fuzz 21/21 앞 판과 같음). 위키를 원본 v0.9.3 화면 + 엔진 668024e8 로 교체하고 쪽 그림 170개 절 다시 만들어 배포(실제 사이트 wasm md5 da22da5f, 옛 화면 보관 `D:/.completed/hwpx dev/wiki_studio_v092_backup`). 🔴 스킬 엔진(10e67fbf)은 아직 옛 판: 새 기능 묶음 판정 뒤 차분 재생성. 남은 것: 머리말 글자 수(덧말, 겹침) 2, 머리말 누름틀 타이핑 1, 미주 영역 편집, PDF 가져오기
  - 12-22 자정 무렵(사용자 「계속해」): 엔진 r093 60f9b930(PDF 가져오기를 규칙 코어에 이음: 기본 빌드는 꺼짐, 표본 PDF 둘 쪽수 같음, PDF 이름 시험 584/70. 머리말 선택과 누르기 자리 수). 통합 it_n5 새 실패 18(앞과 같은 목록), 원본 전용 실패 1,583 → 1,563, 끝 확인 앞과 같음. 스킬 95a2d9b(로컬)로 엔진 차분 갱신: --clean --build, 편집 13/13, ot-fuzz 21/21, 아홉 문서. 스킬 미푸시 2(3ec94d9, 95a2d9b), 협업 사이트는 10e67fbf 그대로. 분류 정정: 머리말 덧말 2건은 덧말 그리기 미연결(master 에도 없던 새 조판 기능, 한/글 사본 필요), 누름틀 1건은 빈 누름틀 안내 글 표시 차이, 미주 영역 API 는 해당 없음. 남은 것은 `rebase093/progress.md` 끝
  - 12-23 0시 반(사용자 승인 「푸시와 릴리스」, 「배포」, 덧말은 「여기서 마무리」): 스킬 릴리스 editor-58455f884cdd 와 푸시(009dd15, 미푸시 0), 협업 사이트를 그 판으로 다시 배포(두 주소 wasm md5 32926cc8). 엔진 r093 084fe60a(PDF 가져오기 빌드에서만 Helvetica 공개 AFM 폭, PDF 이름 시험 593/61. 스킬 차분은 60f9b930 그대로이고 기본 빌드 결과는 같음). **v0.9.3 바탕 올리기와 승인받은 새 기능 연결은 여기서 끝.** 덧말 그리기는 하지 않기로 함(다시 권하지 않음). 남은 격차 목록은 `rebase093/progress.md` 끝, 쪽수 격차 `gaps_newdocs.md`
  - 12-23 🔑 **/goal 완료로 닫음**(사용자 답 「모두 범위에서 뺌」): 위키 test_leave 미리 보기 단계, 쪽수 격차 7종, PDF 가져오기 시험 실패 61건은 범위 밖으로 기록만 함. 다시 권하지 않는다. 돌고 있는 빌드, 시험, 서버 없음
  - 12-23 낮(/simplify, 이어서 「고쳐라」): 엔진 r093 ca2f7ff6(PDF 가져오기 연결 정리, 동작 그대로, 스킬 차분은 60f9b930 그대로). 스킬 d9cd9f2(로컬, 미푸시 1): goto 표 칸 갈래가 커서 축 길이로 선택(창 없는 브라우저로 재현과 확인). 🔴 「각주 자리 수 네 곳」은 고치지 않음: 겹침 글자 뒤에서는 본문도 캐럿 조회(겹침 한 칸)와 글 넣기, 규칙 코어 run 자리(글 축)가 한 칸 어긋난다. 축 결정(원본처럼 한 칸 / 글 축 유지)이 먼저다. 근거는 rebase093/progress.md 끝
  - 12-23 오후(「너의 추천에 따르겠다」, 위 줄의 「고치지 않음」을 대신함): 엔진 r093 64c087df 로 겹침 글자 뒤 캐럿 밀림을 고침. 화면이 논리 축(겹침 한 칸)이라 규칙 코어가 run 시작 자리에 겹침 칸을 더하게 했고, 각주 누르기는 가까운 경계로(앞 판은 늘 한 글자 오른쪽). 판정: 통합 새 실패 0(중단 시험 둘을 빼고 묶음 022 따로 대조), 편집 13/13. 스킬 6e12d46(로컬, 미푸시 2)에 차분 반영, 화면 캐럿 확인. 사이트와 위키는 앞 엔진 그대로. 근거는 rebase093/progress.md 끝
  - 12-23 오후 늦게(사용자 「고쳐라」): 엔진 r093 3a06a1a3 로 머리말 글 누르기도 가까운 경계로 고침. 통합 새 실패 0, 편집 13/13. 스킬 32a2865(로컬, 미푸시 3)에 차분 반영. 푸시와 릴리스, 사이트와 위키 재배포는 승인 대기
  - 12-23 저녁(사용자 「두가지 모두 ok」): 스킬 릴리스 editor-0624d487f0bb 와 푸시(6b251f4, 미푸시 0), 협업 사이트와 위키를 엔진 3a06a1a3 으로 다시 배포(세 주소 wasm md5 f76f4bdd). 스킬, 협업 사이트, 위키의 엔진 판이 같다. 시험용 사본 ed93s, ed93k 삭제
  - 다음: it_h(줄 끝 고친 뒤) 결과 → 새 실패 묶음 D 저장, F 무효화 정책(담당 r093-libfix), E 조판과 그리기(master CLI `target-m39` 와 SVG 대조) → 원본 새 실패 분류 → master 에만 있던 시험 722 되살리기 → 편집 시험, wasm, 타이핑, 브라우저 → 사용자 확인 뒤 스킬 반영
