# 엔진 차분

`engine.patch` 는 rhwp v0.8.6(f1f9c6ae, `setup.mjs` 가 받는 태그) 대비 규칙 기반 조판 엔진의 차분이다. `setup.mjs` 가 받은 소스에 `git apply` 로 붙여 WASM 을 빌드한다.

- 만든 곳: 개발 저장소 `C:/dev/clean/tree` 커밋 7246c81(로컬). 범위 `src`, `crates`, `Cargo.toml`, `tests/oracle_page_count.rs`(Cargo.toml 이 가리키는 시험 파일)
- 만든 법: v0.8.6 clone 위에 그 커밋의 추적 파일을 덮고 `git add -A` 뒤 `git diff --cached --binary -- <범위>`
- sha1 7a4b018104661cd88a10923c40399053e5617133
- 검증(12-20): 이 차분을 새 clone 에 붙여 빌드한 `rhwp_bg.wasm` 이 tree 커밋을 통째로 덮어 빌드한 것과 바이트까지 같다. 그 편집기로 편집 시험 13/13, 브라우저 다섯 문서, 타이핑 키 중앙 51ms(판 158 177ms)
- 옛 방식(v0.8.6 에 찾기, 바꾸기 패치 418개와 규칙 코어 넷, `patches/*.rs`)은 이 차분에 모두 들어 있어 지웠다. 스튜디오(TypeScript) 패치는 그대로 `patches/*.ts`
- 엔진을 고치면 개발 저장소에서 차분을 다시 만들어 이 파일을 바꾼다. 소스가 이미 다른 차분으로 빌드돼 있으면 `node setup.mjs --clean --build`
