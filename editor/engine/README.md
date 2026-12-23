# 엔진 차분

`engine.patch` 는 rhwp v0.9.3(d29161a, `setup.mjs` 가 받는 태그) 대비 규칙 기반 조판 엔진의 차분이다. `setup.mjs` 가 받은 소스에 `git apply` 로 붙여 WASM 을 빌드한다.

- 만든 곳: 개발 저장소 `C:/dev/clean/tree` 의 가지 `r093` 커밋 3a06a1a3(로컬). 범위 `src`, `crates`, `Cargo.toml`, `Cargo.lock`, `build.rs`
- 만든 법: 그 저장소의 원본 스냅샷 가지와 비교해 `git diff --binary up-v0.9.3 r093 -- <범위>`. 955 파일, 줄 끝은 모두 LF
- sha1 8fb71e3dc5dde3b29d6fa4ad270b9c7478459a2d
- 조판(줄 나눔, 쪽 나눔, 표, 각주, 글자 폭)은 v0.8.6 때와 같은 규칙 코어이고, 그리기와 편집 명령, 저장, 파일 읽기 바탕은 원본 v0.9.3 이다. 원본 조판 파일은 차분이 지운다
- `setup.mjs` 는 소스를 줄 끝 변환 없이 받고(`core.autocrlf=false`) 차분도 같은 설정으로 붙인다. 켜 두면 차분이 만드는 글 파일이 CRLF 로 풀려 빌드에 끼워 넣는 하이픈 사전의 바이트가 달라진다
- 차분을 붙인 뒤 `Cargo.toml` 의 생성 시험 구획(`# BEGIN RHWP GENERATED TEST TARGETS` ~ `# END …`)을 걷는다. 그 구획이 가리키는 `tests/generated` 파일은 원본 도구가 따로 만드는 것이라 없으면 cargo 가 멈춘다
- 검증(12-22): 이 차분을 새 clone 에 붙인 소스가 개발 트리와 `src`, `crates`, `Cargo.lock`, `build.rs` 바이트까지 같다. WASM 바이트는 빌드 폴더 경로와 환경 변수에 따라 달라져(경로 문자열이 박힌다) 비교하지 않는다. 조판 대조 628문서가 v0.8.6 바탕 엔진(7246c81)과 같고, 편집 시험 13/13, 브라우저 아홉 문서 쪽수가 한/글과 같다
- 엔진을 고치면 개발 저장소에서 차분을 다시 만들어 이 파일을 바꾼다. 소스가 이미 다른 차분으로 빌드돼 있으면 `node setup.mjs --clean --build`
- 스튜디오(TypeScript) 패치는 `patches/*.ts`. v0.9.3 이 제 코드로 가진 것(표 속 표 다섯, 자동 저장 비동기 내보내기)과 원본이 없앤 기능에 걸린 것(칸 경계 이동)은 뺐다
