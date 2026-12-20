#!/usr/bin/env node
/**
 * rhwp-studio 를 claude 플러그인을 넣어 빌드하고 studio-dist/, sdk/ 를 만든다.
 * Rust(~/.cargo 의 cargo, wasm-pack)가 있으면 engine/engine.patch 를 붙여 WASM 을 직접 빌드하고, 없으면 같은 버전의
 * npm @rhwp/core prebuilt 를 쓴다(이때 머리말/꼬리말 쪽 번호는 cli save 의 보정이 살린다).
 * 에디터 앱 창(app.py)은 파이썬 pywebview 가 필요하다: pip install pywebview
 *
 *   node setup.mjs            (이미 받은 소스가 있으면 재사용)
 *   node setup.mjs --clean    (.build 를 지우고 처음부터)
 *   node setup.mjs --build    (미리 빌드한 묶음이 있어도 직접 빌드)
 * 원본 지문이 prebuilt.json 과 같으면 GitHub 릴리스의 미리 빌드한 묶음을 받아 쓴다(prebuilt.mjs, 올리기는 release.mjs).
 *
 * rhwp 버전을 올릴 때는 RHWP_VERSION 만 바꾸고 --clean 으로 다시 돌린다.
 */
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { installPrebuilt, sourceHash } from './prebuilt.mjs';

const RHWP_VERSION = '0.8.6';
const HERE = path.dirname(fileURLToPath(import.meta.url));
const BUILD = path.join(HERE, '.build');
const RHWP = path.join(BUILD, 'rhwp');
const STUDIO = path.join(RHWP, 'rhwp-studio');

function exec(file, args, opts) {
  console.log(`$ ${[file, ...args].join(' ')}`);
  const r = spawnSync(file, args, { ...opts, encoding: 'utf8', maxBuffer: 256 * 1024 * 1024 });
  process.stdout.write((r.stdout || '') + (r.stderr || ''));
  if (r.error) throw r.error;
  if (r.status !== 0) throw new Error(`실패(${r.status}): ${file} ${args.join(' ')}`);
}
const sh = (command, cwd) => exec(command, [], { cwd, shell: true });

// Node 24.11 의 fs.rmSync/cpSync(recursive)는 한글 경로에서 node 를 통째로 죽인다(0xC0000409,
// 종료 코드 127, 메시지 없음). 이 폴더 경로에 한글이 있으므로 한 단계씩 도는 구현을 쓴다.
/**
 * Rust 빌드 산출물(target)이 한도를 넘으면 cargo clean 으로 비운다. 옛 PC 에서 빌드를 거듭하며 50~80GB 가 쌓였다
 * (2026-10-25 사용자 지적). 증분 캐시와 디버그 정보는 C:/dev/cargo/config.toml 에서 끄지만, 판이 바뀔 때마다
 * 의존 꾸러미 산출물이 새로 쌓이는 것은 막지 못해 빌드 전에 잰다. 한도는 HWPX_TARGET_LIMIT_GB(기본 20)
 */
function guardTargetSize(env) {
  const limit = Number(process.env.HWPX_TARGET_LIMIT_GB || 20) * 1024 ** 3;
  const meta = spawnSync(path.join(cargoBin, 'cargo'), ['metadata', '--format-version', '1', '--no-deps'], { cwd: RHWP, env, encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
  const dir = meta.status === 0 ? JSON.parse(meta.stdout).target_directory : null;
  if (!dir || !fs.existsSync(dir)) return;
  let size = 0;
  const walk = (d) => {
    for (const e of fs.readdirSync(d, { withFileTypes: true })) {
      const p = path.join(d, e.name);
      if (e.isDirectory()) walk(p);
      else if (e.isFile()) size += fs.statSync(p).size;
    }
  };
  walk(dir);
  const gb = (size / 1024 ** 3).toFixed(1);
  if (size <= limit) {
    console.log(`Rust 빌드 산출물 ${dir}: ${gb}GB`);
    return;
  }
  console.log(`⚠ Rust 빌드 산출물 ${dir} 가 ${gb}GB 로 한도를 넘어 cargo clean 합니다(이번 빌드는 처음부터).`);
  exec(path.join(cargoBin, 'cargo'), ['clean'], { cwd: RHWP, env });
}

function rmrf(p) {
  if (!fs.existsSync(p)) return;
  if (fs.lstatSync(p).isDirectory()) {
    for (const f of fs.readdirSync(p)) rmrf(path.join(p, f));
    fs.rmdirSync(p);
  } else {
    try { fs.unlinkSync(p); } catch { fs.chmodSync(p, 0o666); fs.unlinkSync(p); }   // git pack 은 읽기 전용
  }
}
function copyDir(src, dst) {
  fs.mkdirSync(dst, { recursive: true });
  for (const f of fs.readdirSync(src)) {
    const s = path.join(src, f), d = path.join(dst, f);
    if (fs.statSync(s).isDirectory()) copyDir(s, d); else fs.copyFileSync(s, d);
  }
}

// 0. 미리 빌드한 에디터(prebuilt.json, GitHub 릴리스)를 받아서 풀고 끝낸다 — Rust 없는 PC 도
//    엔진 패치가 든 에디터를 쓰고, 빌드(rhwp 소스, npm, Rust 8분 이상)를 건너뛴다. --build 면 늘 빌드한다.
//    받지 못하면 빌드로 넘어가지 않고 멈춘다(공유받은 PC 가 모르는 새 10분 넘게 빌드하던 것, 2026-10-03)
if (!process.argv.includes('--build') && !process.argv.includes('--clean')) {
  if (await installPrebuilt()) {
    console.log(`\n완료: 미리 빌드한 에디터 → ${path.join(HERE, 'studio-dist')}`);
    process.exit(0);
  }
  console.error('\n실패: 미리 빌드한 에디터를 받지 못했다. 인터넷 연결을 확인하고 다시 돌린다.'
    + '\n  직접 빌드하려면 node setup.mjs --build (rhwp 소스와 npm 을 받고, Rust 가 있으면 10분 넘게 걸린다)');
  process.exit(1);
}

if (process.argv.includes('--clean')) rmrf(BUILD);
fs.mkdirSync(BUILD, { recursive: true });

// 1. 소스
if (!fs.existsSync(path.join(STUDIO, 'package.json'))) {
  sh(`git -c advice.detachedHead=false clone --depth 1 --branch v${RHWP_VERSION} https://github.com/edwardkim/rhwp.git rhwp`, BUILD);
}

// 2. WASM → ../pkg (studio 의 vite alias 가 여기를 본다)
//    Rust(cargo, wasm-pack)가 있으면 엔진 차분을 붙인 소스로 직접 빌드하고, 없으면 npm prebuilt(원본 엔진)를 쓴다.
//    prebuilt 에서는 머리말/꼬리말 쪽 번호가 저장 시 빠지지만 cli.mjs save 의 보정(hwpx-zip.mjs)이 살린다.
const pkgDir = path.join(RHWP, 'pkg');
const cargoBin = path.join(os.homedir(), '.cargo', 'bin');
const hasRust = ['cargo', 'wasm-pack'].every((b) => fs.existsSync(path.join(cargoBin, `${b}${process.platform === 'win32' ? '.exe' : ''}`)));
// 엔진은 v0.8.6 소스에 엔진 차분 하나(engine/engine.patch, 근거와 만든 법은 engine/README.md)를 붙여 빌드한다(2026-12-20, 규칙 기반 조판 엔진).
// 차분이 바뀌면 지문이 달라져 다시 빌드한다. 소스에 다른 차분이나 옛 찾기, 바꾸기 패치가 붙어 있으면 --clean 으로 처음부터.
const enginePatch = path.join(HERE, 'engine', 'engine.patch');
const engineMark = `engine-${createHash('sha256').update(fs.readFileSync(enginePatch)).digest('hex').slice(0, 16)}`;
const builtMark = path.join(pkgDir, '.claude-patched');
const builtIds = fs.existsSync(builtMark) ? fs.readFileSync(builtMark, 'utf8') : '';
const appliedMark = path.join(BUILD, '.claude-engine');
if (hasRust && !builtIds.includes(engineMark)) {
  const applied = fs.existsSync(appliedMark) ? fs.readFileSync(appliedMark, 'utf8').trim() : '';
  if (applied !== engineMark) {
    const dirty = (spawnSync('git', ['status', '--porcelain', '--', 'src', 'crates', 'Cargo.toml', 'tests'], { cwd: RHWP, encoding: 'utf8' }).stdout || '').trim();
    if (dirty) throw new Error('.build/rhwp 소스가 이미 고쳐져 있다(다른 엔진 차분이나 옛 패치) — node setup.mjs --clean --build');
    exec('git', ['apply', '--whitespace=nowarn', enginePatch], { cwd: RHWP });
    fs.writeFileSync(appliedMark, engineMark);
  }
  const env = { ...process.env, PATH: `${cargoBin}${path.delimiter}${process.env.PATH}` };
  guardTargetSize(env);
  exec(path.join(cargoBin, 'wasm-pack'),['build', '--target', 'web', '--release', '--locked', '--out-dir', 'pkg'], { cwd: RHWP, env });
  fs.writeFileSync(builtMark, `rhwp ${RHWP_VERSION} + ${engineMark}\n`);
} else if (!hasRust && !fs.existsSync(path.join(pkgDir, 'rhwp_bg.wasm'))) {
  fs.mkdirSync(pkgDir, { recursive: true });
  sh(`npm pack @rhwp/core@${RHWP_VERSION} --silent`, BUILD);
  sh(`tar -xzf rhwp-core-${RHWP_VERSION}.tgz`, BUILD);
  for (const f of fs.readdirSync(path.join(BUILD, 'package'))) {
    if (f.startsWith('rhwp')) fs.copyFileSync(path.join(BUILD, 'package', f), path.join(pkgDir, f));
  }
  rmrf(path.join(BUILD, 'package'));
  rmrf(path.join(BUILD, `rhwp-core-${RHWP_VERSION}.tgz`));
}

// 3. claude 플러그인 복사와 allowlist 등록
for (const f of ['claude-plugin.ts', 'hancom-keys.ts', 'edit-log.ts', 'k-commands.ts', 'log-panel.ts', 'memo-panel.ts', 'color-palette.ts', 'para-preview.ts', 'dialog-enter.ts', 'cell-block-erase.ts', 'cell-clipboard.ts', 'picture-crop.ts', 'context-menu.ts', 'move-drop.ts', 'system-fonts.ts', 'selection-count.ts', 'export-worker.ts']) fs.copyFileSync(path.join(HERE, 'plugin', f), path.join(STUDIO, 'src', 'plugin', f));
// 편집 도구 라이브러리(lib/SOURCE.md)도 같은 자리로. 플러그인이 './doc-tools.js' 로 부른다.
for (const f of ['doc-tools.js', 'doc-rules.js', 'collab-ops.js', 'run-ops.js']) {
  fs.copyFileSync(path.join(HERE, 'plugin', 'lib', f), path.join(STUDIO, 'src', 'plugin', f));
}
const mainTs = path.join(STUDIO, 'src', 'main.ts');
let main = fs.readFileSync(mainTs, 'utf8');
// 커서 조회, 위치 이동에 inputHandler 가 필요한데 PluginHost 에는 없어서 클로저로 넘긴다.
const REGISTER = "  if (id === 'claude') {\n    return (await import('@/plugin/claude-plugin')).createClaudePlugin(() => inputHandler) as StudioPlugin;\n  }\n";
main = main.replace(/  if \(id === 'claude'\) \{\n.*\n  \}\n/, '');   // 옛 등록(claudePlugin 상수)을 걷어 낸다
if (!main.includes(REGISTER)) {
  const anchor = "  if (import.meta.env.DEV && id === 'dev-probe') {";
  if (!main.includes(anchor)) throw new Error('main.ts 에서 플러그인 allowlist 자리를 못 찾았다 — rhwp 버전이 바뀌었는지 확인');
  main = main.replace(anchor, REGISTER + anchor);
}
fs.writeFileSync(mainTs, main);

// 스튜디오 소스 패치(patches/*.ts). 캐럿 축 연결은 wasm-bridge.ts 끝에 덧붙인다 — 엔진 패치 caret-axis-* 와 짝
for (const p of [{ id: 'caret-axis-bridge', file: 'src/core/wasm-bridge.ts', done: '[claude-hwpx caret-axis] 캐럿 축 연결.' }]) {
  const f = path.join(STUDIO, p.file);
  const block = fs.readFileSync(path.join(HERE, 'patches', `${p.id}.ts`), 'utf8').replace(/\r\n/g, '\n');
  let src = fs.readFileSync(f, 'utf8');
  const at = src.indexOf(p.done);
  if (at >= 0) src = src.slice(0, src.lastIndexOf('\n', src.lastIndexOf('\n', at) - 1) + 1);   // 옛 판을 걷고 새로 붙인다
  fs.writeFileSync(f, src.replace(/\n*$/, '\n') + block);
}
// Backspace, Delete 로 지울 한 칸이 글자처럼 취급 개체면 선택 삭제 명령으로(개체까지 지우고 되돌리기에서 개체도 돌아온다).
// 한 글자 삭제 명령은 되돌리기용으로 글자만 저장한다 — 연결층의 isCaretControlSlot 과 짝
{
  const f = path.join(STUDIO, 'src', 'engine', 'input-handler-text.ts');
  let src = fs.readFileSync(f, 'utf8');
  if (!src.includes('isCaretControlSlot')) {
    const edits = [
      ['  DeleteTextCommand,\n  MergeParagraphCommand,', '  DeleteTextCommand,\n  DeleteSelectionCommand,\n  MergeParagraphCommand,'],
      ["command: new DeleteTextCommand(deletePos, 1, 'backward') });",
        "command: this.wasm.isCaretControlSlot?.(deletePos) ? new DeleteSelectionCommand(deletePos, pos) : new DeleteTextCommand(deletePos, 1, 'backward') }); // [claude-hwpx caret-axis]"],
      ["command: new DeleteTextCommand(pos, 1, 'forward') });",
        "command: this.wasm.isCaretControlSlot?.(pos) ? new DeleteSelectionCommand(pos, { ...pos, charOffset: pos.charOffset + 1 }) : new DeleteTextCommand(pos, 1, 'forward') }); // [claude-hwpx caret-axis]"],
    ];
    const eol = (s) => (src.includes('\r\n') ? s.replace(/\r?\n/g, '\r\n') : s);
    for (const [find, replace] of edits) {
      if (!src.includes(eol(find))) throw new Error(`input-handler-text.ts 에서 패치 자리를 못 찾았다: ${find.slice(0, 40)}`);
      src = src.split(eol(find)).join(eol(replace));
    }
    fs.writeFileSync(f, src);
  }
}

// 여러 줄에 걸친 병합 칸이 있는 셀 블록을 Shift+방향키로 경계 이동하면 병합 칸 옆 둘째 줄부터 이웃이 안 줄어 표가 뒤틀리던 것
// (patches/boundary-resize-merged.ts). 스튜디오 소스를 찾아 바꾼다
{
  const f = path.join(STUDIO, 'src', 'engine', 'table-resize-updates.ts');
  let src = fs.readFileSync(f, 'utf8');
  if (!src.includes('[claude-hwpx boundary-merged]')) {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', 'boundary-resize-merged.ts'), 'utf8').replace(/\r\n/g, '\n')
      .replace(/^\/\/ ==== find ====\n/, '').split('\n// ==== replace ====\n');
    const eol = (s) => (src.includes('\r\n') ? s.replace(/\r?\n/g, '\r\n') : s);
    if (src.split(eol(find)).length !== 2) throw new Error('table-resize-updates.ts 에서 패치 자리(boundary-merged)를 하나로 못 찾았다');
    fs.writeFileSync(f, src.replace(eol(find), eol(replace)));
  }
}

// 표 끌기 되돌리기가 거리를 반대로 끄는 방식이라 제자리로 오지 않던 것, 글자처럼 취급 표 끌기의 남은 거리 넘기기(patches/table-move-undo.ts)
{
  const f = path.join(STUDIO, 'src', 'engine', 'input-handler-table.ts');
  let src = fs.readFileSync(f, 'utf8');
  if (!src.includes('[claude-hwpx table-move-undo]')) {
    const eol = (s) => (src.includes('\r\n') ? s.replace(/\r?\n/g, '\r\n') : s);
    const blocks = fs.readFileSync(path.join(HERE, 'patches', 'table-move-undo.ts'), 'utf8').replace(/\r\n/g, '\n')
      .replace(/^\/\/ ==== find ====\n/, '').split('\n// ==== next ====\n');
    for (const b of blocks) {
      const [find, replace] = b.split('\n// ==== replace ====\n');
      if (src.split(eol(find)).length !== 2) throw new Error('input-handler-table.ts 에서 패치 자리(table-move-undo)를 하나로 못 찾았다');
      src = src.replace(eol(find), eol(replace));
    }
    fs.writeFileSync(f, src);
  }
}

// 표, 그림 끌어 옮기기: 끄는 동안 푸른 선만, 놓을 때 문단 자리로 옮긴다(patches/move-drop-*.ts, plugin/move-drop.ts, 엔진 move-control-para)
for (const [file, patch] of [['input-handler-table.ts', 'move-drop-table.ts'], ['input-handler-picture.ts', 'move-drop-picture.ts'], ['input-handler-mouse.ts', 'move-drop-mouse.ts']]) {
  const f = path.join(STUDIO, 'src', 'engine', file);
  let src = fs.readFileSync(f, 'utf8');
  if (src.includes('[claude-hwpx move-drop-line]')) continue;
  const eol = (t) => (src.includes('\r\n') ? t.replace(/\r?\n/g, '\r\n') : t);
  const blocks = fs.readFileSync(path.join(HERE, 'patches', patch), 'utf8').replace(/\r\n/g, '\n')
    .replace(/^\/\/ ==== find ====\n/, '').split('\n// ==== next ====\n');
  for (const b of blocks) {
    const [find, replace] = b.split('\n// ==== replace ====\n');
    if (src.split(eol(find)).length !== 2) throw new Error(`${file} 에서 패치 자리(${patch})를 하나로 못 찾았다`);
    src = src.replace(eol(find), () => eol(replace.replace(/\n$/, '')));
  }
  fs.writeFileSync(f, src);
}

// 표 속 표를 끌면 바깥 표가 옮겨지던 것(patches/move-drop-nested.ts, 엔진 move-control-cell). 위 move-drop-* 뒤에 넣는다.
// 「table」 조각은 input-handler-table.ts, 「mouse」 조각은 input-handler-mouse.ts(「all」 은 같은 줄을 모두 바꾼다)
{
  const text = fs.readFileSync(path.join(HERE, 'patches', 'move-drop-nested.ts'), 'utf8').replace(/\r\n/g, '\n');
  const [, tablePart, mousePart] = text.split(/\n\/\/ ==== (?:table|mouse) ====\n/);
  for (const [file, part] of [['input-handler-table.ts', tablePart], ['input-handler-mouse.ts', mousePart]]) {
    const f = path.join(STUDIO, 'src', 'engine', file);
    let src = fs.readFileSync(f, 'utf8');
    if (src.includes('[claude-hwpx move-drop-nested]') || src.includes('claudeSelectedTableBBox')) continue;
    const eol = (t) => (src.includes('\r\n') ? t.replace(/\r?\n/g, '\r\n') : t);
    for (const b of part.replace(/^\/\/ ==== find ====\n/, '').split(/\n\/\/ ==== (?:next|all) ====\n/)) {
      const all = part.includes(`// ==== all ====\n${b.split('\n// ==== replace ====\n')[0]}`);
      const [find, replace] = b.split('\n// ==== replace ====\n');
      const n = src.split(eol(find)).length - 1;
      if (all ? n < 1 : n !== 1) throw new Error(`${file} 에서 패치 자리(move-drop-nested)를 못 찾았다(${n})`);
      src = all ? src.split(eol(find)).join(eol(replace.replace(/\n$/, ''))) : src.replace(eol(find), () => eol(replace.replace(/\n$/, '')));
    }
    fs.writeFileSync(f, src);
  }
}

// Ctrl+방향키 칸/줄 전체 조절에 최소 크기 검사가 없어 줄일 수 없는 크기에서 칸마다 따로 멈추며 어긋나던 것(patches/column-resize-min.ts)
{
  const f = path.join(STUDIO, 'src', 'engine', 'table-resize-updates.ts');
  let src = fs.readFileSync(f, 'utf8');
  if (!src.includes('[claude-hwpx column-resize-min]')) {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', 'column-resize-min.ts'), 'utf8').replace(/\r\n/g, '\n')
      .replace(/^\/\/ ==== find ====\n/, '').split('\n// ==== replace ====\n');
    const eol = (s) => (src.includes('\r\n') ? s.replace(/\r?\n/g, '\r\n') : s);
    if (src.split(eol(find)).length !== 2) throw new Error('table-resize-updates.ts 에서 패치 자리(column-resize-min)를 하나로 못 찾았다');
    fs.writeFileSync(f, src.replace(eol(find), eol(replace)));
  }
}

// Ctrl+위/아래는 고른 행을 그려진 높이에서 한 단계 바꾸고 표 높이도 함께 보낸다(patches/row-resize-rendered.ts, 엔진 row-resize-th-*)
{
  const f = path.join(STUDIO, 'src', 'engine', 'input-handler-table.ts');
  let src = fs.readFileSync(f, 'utf8');
  if (!src.includes('[claude-hwpx row-resize-rendered]')) {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', 'row-resize-rendered.ts'), 'utf8').replace(/\r\n/g, '\n')
      .replace(/^\/\/ ==== find ====\n/, '').split('\n// ==== replace ====\n');
    const eol = (s) => (src.includes('\r\n') ? s.replace(/\r?\n/g, '\r\n') : s);
    if (src.split(eol(find)).length !== 2) throw new Error('input-handler-table.ts 에서 패치 자리(row-resize-rendered)를 하나로 못 찾았다');
    fs.writeFileSync(f, src.replace(eol(find), eol(replace)));
  }
}

// 그림 속성의 「본문과의 배치」 단추를 아이콘 대신 글자로(patches/wrap-text-labels.ts), 「본문 위치」 고르기(wrap-text-flow.ts),
// 오른쪽/아래 정렬 개체를 끄는 방향대로 옮기기(wrap-move-sign.ts),
// 상태 표시줄 한 쪽, 두 쪽, 자동 보기(page-view-cmd.ts 명령, page-view-buttons.ts 단추, 스타일은 아래 page-view-buttons.css),
// 표 첫 칸, 마지막 칸에서 좌우 화살표로 표 바로 앞뒤로 나가고 들어오기와 표 앞뒤 캐럿 그리기(table-arrow-edge.ts)
for (const [id, rel] of [['wrap-text-labels', 'ui/picture-props-dialog.ts'], ['wrap-text-flow', 'ui/picture-props-dialog.ts'], ['wrap-move-sign', 'engine/input-handler-picture.ts'],
  ['page-view-cmd', 'command/commands/view.ts'], ['page-view-buttons', 'main.ts'], ['table-arrow-edge', 'engine/cursor.ts'],
  // 본문에서 끌다 표를 만나면 칸 안으로 들어가지 않고 표를 글자 하나처럼 통째로 넣고 뺀다(사용자 보고 2026-10-18)
  ['drag-skip-table', 'engine/input-handler.ts'],
  // 에디터 서버가 읽은 설치 글꼴을 로컬 글꼴로(host-fonts), 처음 고르는 글꼴은 폭 표를 받아 등록한 뒤 적용(font-metrics-on-pick)
  ['host-fonts', 'core/local-fonts.ts'], ['font-metrics-on-pick', 'ui/toolbar.ts'],
  // 여러 칸 테두리를 바깥 네 변, 안쪽 가로, 안쪽 세로 여섯 부분으로 나눠 바꾼 부분만 적용(「아래」만 바꿔도 안쪽 선까지 바뀌던 문제)
  ['cell-border-parts', 'ui/cell-border-bg-dialog.ts'], ['cell-border-parts-cmd', 'engine/command.ts'],
  // 문자표 「넣기」 뒤 대화상자를 닫는다(사용자 요청 2026-10-18)
  ['symbols-insert-close', 'ui/symbols-dialog.ts'],
  // 찾아 바꾸기가 각주, 미주 안 글도 찾고 바꾼다(엔진 footnote-search-* 와 짝, 사용자 보고 2026-10-18)
  ['footnote-search-bridge', 'core/wasm-bridge.ts'], ['footnote-search-find', 'ui/find-dialog.ts'],
  // 각주 편집 중 Ctrl+C, X, V 와 Shift+방향키 고르기(사용자 보고 2026-10-18)
  ['footnote-clipboard', 'engine/input-handler-keyboard.ts'],
  // 각주 편집 중 고른 범위 위 타자와 조합 시작이 각주 범위를 지운다(Ctrl+A, 위아래 방향키, Backspace 범위는 footnote-clipboard)
  ['footnote-edit-handler', 'engine/input-handler.ts'], ['footnote-edit-text', 'engine/input-handler-text.ts'],
  // 표 칸 안 각주도 각주 영역을 눌러 편집한다(엔진 fn-cell-target-* 와 짝). 편집 중 다른 각주를 누르면 그 각주로 옮겨 탄다
  ['fn-cell-target-bridge', 'core/wasm-bridge.ts'], ['fn-cell-target-mouse', 'engine/input-handler-mouse.ts'],
  // 각주 첫 문단의 커서가 번호 앞(0, 1)으로 가지 않게 한다(Home, 왼쪽 키, 누르기, Ctrl+A, Backspace)
  ['fn-number-floor-cursor', 'engine/cursor.ts'], ['fn-number-floor-keyboard', 'engine/input-handler-keyboard.ts'],
  // 각주 편집 중 글자 모양(Ctrl+B, 툴바)을 고른 범위에 입히고, 툴바 표시와 토글 방향을 각주 글에서 읽는다(엔진 fn-char-format-* 와 짝)
  ['fn-char-format-bridge', 'core/wasm-bridge.ts'], ['fn-char-format-handler', 'engine/input-handler.ts'],
  ['fn-char-format-keyboard', 'engine/input-handler-keyboard.ts'],
  // 인쇄 미리보기 새 창이 막히거나 못 쓰면 화면 안에서 바로 브라우저 인쇄 창을 연다(2026-10-21 로컬 에디터 팝업 차단, 미리보기에서 멈춤)
  ['print-fallback', 'command/commands/file.ts'],
  // 묶음 안 글상자에서 글을 친 뒤 커서가 제자리에 멈추던 것: 글상자 커서의 칸 번호(묶음 자식 경로)를 0 으로 덮지 않는다(엔진 group-textbox)
  ['group-textbox-cursor', 'engine/cursor.ts']]) {
  const f = path.join(STUDIO, 'src', ...rel.split('/'));
  let src = fs.readFileSync(f, 'utf8');
  if (src.includes(`[claude-hwpx ${id}]`)) continue;
  const eol = (s) => (src.includes('\r\n') ? s.replace(/\r?\n/g, '\r\n') : s);
  const blocks = fs.readFileSync(path.join(HERE, 'patches', `${id}.ts`), 'utf8').replace(/\r\n/g, '\n')
    .replace(/^\/\/ ==== find ====\n/, '').split('\n// ==== next ====\n');
  for (const b of blocks) {
    const [find, replace] = b.split('\n// ==== replace ====\n');
    if (src.split(eol(find)).length !== 2) throw new Error(`${rel} 에서 패치 자리(${id})를 하나로 못 찾았다`);
    src = src.replace(eol(find), () => eol(replace.replace(/\n$/, '')));
  }
  fs.writeFileSync(f, src);
}
// 여러 쪽 보기에서 개체 선택 상자, 칸 선택, 표 크기 조절선이 화면 가운데로 가던 것(사용자 보고 2026-10-03).
// 세 렌더러가 쪽 왼쪽을 한 쪽 보기 식 (창 너비 − 쪽 너비) / 2 로 셈했다 — 캐럿처럼 쪽 배치 좌표(getPageLeftResolved)를 쓴다
for (const [rel, count] of [['engine/table-object-renderer.ts', 5], ['engine/cell-selection-renderer.ts', 2], ['engine/table-resize-renderer.ts', 2]]) {
  const f = path.join(STUDIO, 'src', ...rel.split('/'));
  const src = fs.readFileSync(f, 'utf8');
  if (src.includes('[claude-hwpx grid-page-left]')) continue;
  const re = /const (\w+) = this\.virtualScroll\.getPageWidth\(([\w.]+)\);\r?\n\s*const (\w+) = \(contentWidth - \1\) \/ 2;/g;
  const n = (src.match(re) || []).length;
  if (n !== count) throw new Error(`${rel} 에서 패치 자리(grid-page-left)가 ${count}개가 아니라 ${n}개다`);
  fs.writeFileSync(f, src.replace(re, 'const $3 = this.virtualScroll.getPageLeftResolved($2, contentWidth); // [claude-hwpx grid-page-left]'));
}
{
  const f = path.join(STUDIO, 'src', 'styles', 'status-bar.css');
  const src = fs.readFileSync(f, 'utf8');
  if (!src.includes('[claude-hwpx page-view-buttons]')) {
    fs.writeFileSync(f, src.replace(/\n*$/, '\n') + fs.readFileSync(path.join(HERE, 'patches', 'page-view-buttons.css'), 'utf8').replace(/\r\n/g, '\n'));
  }
}

// 워커를 ES 모듈로 묶는다(내보내기 워커가 wasm 글루를 import 한다. 기본 iife 는 코드 분할을 못 한다)
{
  const f = path.join(STUDIO, 'vite.config.ts');
  const src = fs.readFileSync(f, 'utf8');
  if (!src.includes('[claude-hwpx export-worker-vite]')) {
    const out = src.replace(/export default defineConfig\(\{\r?\n/, (m) => `${m}  worker: { format: 'es' }, // [claude-hwpx export-worker-vite]\n`);
    if (out === src) throw new Error('vite.config.ts 패치 자리를 못 찾았다');
    fs.writeFileSync(f, out);
  }
}

// 표 속 표를 마우스로 고르거나 크기를 바꿀 수 없던 것(patches/nested-table-*.ts, 엔진 nested-table-*.rs).
// 상류 devel #7214, #7442 를 v0.8.6 에 옮긴 것: 칸 경로를 캐시, 테두리 클릭, 끌기, 키보드 조절까지 싣는다
for (const [id, rel, tail] of [['nested-table-cache', 'engine/table-bbox-cache.ts'], ['nested-table-cursor', 'engine/cursor.ts'],
  ['nested-table-handler', 'engine/input-handler.ts'], ['nested-table-mouse', 'engine/input-handler-mouse.ts'],
  // 칸 안 그림: 그림 넣기와 파일 끌어 놓기를 칸 문단 안 글자처럼 취급으로, 글자처럼 취급 칸 그림 끌어 옮기기(cell-pic-*.ts)
  // 복구본과 latest.hwpx 를 워커에서 내보낸다(plugin/export-worker.ts, 주 스레드 멈춤 약 1초 → 약 30ms)
  ['export-worker-bridge', 'core/wasm-bridge.ts'], ['export-worker-autosave', 'recovery/autosave-manager.ts'], ['export-worker-main', 'main.ts'], ['recovery-hwpx-format', 'recovery/recovery-format.ts'], ['nested-line-caret', 'engine/cursor.ts'], ['pic-esc-stay', 'engine/cursor.ts'], ['char-dialog-caret', 'command/commands/format.ts'], ['save-progress', 'command/commands/file.ts'],
  ['cell-pic-place', 'engine/input-handler-table.ts'], ['cell-pic-drop', 'engine/input-handler.ts'], ['cell-pic-paste', 'engine/input-handler-keyboard.ts'],
  ['cell-pic-move', 'engine/input-handler-picture.ts', 'cell-pic-move-fn'], ['cell-pic-move-start', 'engine/input-handler-mouse.ts']]) {
  const f = path.join(STUDIO, 'src', ...rel.split('/'));
  let src = fs.readFileSync(f, 'utf8');
  if (src.includes(`[claude-hwpx ${id}]`)) continue;
  const eol = (s) => (src.includes('\r\n') ? s.replace(/\r?\n/g, '\r\n') : s);
  const blocks = fs.readFileSync(path.join(HERE, 'patches', `${id}.ts`), 'utf8').replace(/\r\n/g, '\n')
    .replace(/^\/\/ ==== find ====\n/, '').split('\n// ==== next ====\n');
  for (const b of blocks) {
    const [find, replace] = b.split('\n// ==== replace ====\n');
    if (src.split(eol(find)).length !== 2) throw new Error(`${rel} 에서 패치 자리(${id})를 하나로 못 찾았다`);
    src = src.replace(eol(find), () => eol(replace.replace(/\n$/, '')));
  }
  // 세 번째 항목이 있으면 그 파일(함수 모음)을 끝에 붙인다
  if (tail) src = src.replace(/\n*$/, '\n') + fs.readFileSync(path.join(HERE, 'patches', `${tail}.ts`), 'utf8').replace(/\r\n/g, '\n');
  fs.writeFileSync(f, src);
}
{
  // 연결층: caret-axis-bridge 가 제 표식 뒤를 잘라 다시 붙이므로 그 뒤에 매번 확인해 붙인다
  const f = path.join(STUDIO, 'src', 'core', 'wasm-bridge.ts');
  const src = fs.readFileSync(f, 'utf8');
  if (!src.includes('[claude-hwpx nested-table-bridge]')) {
    fs.writeFileSync(f, src.replace(/\n*$/, '\n') + fs.readFileSync(path.join(HERE, 'patches', 'nested-table-bridge.ts'), 'utf8').replace(/\r\n/g, '\n'));
  }
}
{
  // 크기 조절(끌기, Ctrl/Alt+방향키)의 평면 호출을 경로 대응 함수(patches/nested-table-table.ts)로 바꾼다
  const f = path.join(STUDIO, 'src', 'engine', 'input-handler-table.ts');
  let src = fs.readFileSync(f, 'utf8');
  if (!src.includes('[claude-hwpx nested-table-table]')) {
    const edits = [
      [/\b((?:this\.)?wasm)\.getCellProperties\(\s*((?:state\.)?tableRef|ctx)\.sec,\s*\2\.ppi,\s*\2\.ci,\s*/g, 'claudeCellProps($1, $2, ', 9],
      [/\bthis\.wasm\.getTableCellBboxes\(ctx\.sec, ctx\.ppi, ctx\.ci\)/g, 'claudeTableBboxes(this.wasm, ctx)', 2],
      [/\bwasm\.resizeTableCells\(ctx\.sec, ctx\.ppi, ctx\.ci, updates\)/g, 'claudeResizeCells(wasm, ctx, updates)', 2],
      [/\bwasm\.resizeTableCells\(\s*state\.tableRef\.sec,\s*state\.tableRef\.ppi,\s*state\.tableRef\.ci,\s*updates,?\s*\)/g, 'claudeResizeCells(wasm, state.tableRef, updates)', 1],
      [/(function selectTableObjectFromResize\(this: any, tableRef: \{ sec: number; ppi: number; ci: number)( \}\): void \{[\s\S]*?this\.cursor\.enterTableObjectSelectionDirect\(tableRef\.sec, tableRef\.ppi, tableRef\.ci)\)/g,
        '$1; path?: any[]$2, claudeNestedPath(tableRef))', 1],
    ];
    for (const [re, to, n] of edits) {
      const count = (src.match(re) ?? []).length;
      if (count !== n) throw new Error(`input-handler-table.ts 에서 nested-table-table 자리 수가 다르다(${re}: ${count}, 기대 ${n})`);
      src = src.replace(re, to);
    }
    fs.writeFileSync(f, src.replace(/\n*$/, '\n') + fs.readFileSync(path.join(HERE, 'patches', 'nested-table-table.ts'), 'utf8').replace(/\r\n/g, '\n'));
  }
}
// 칸 여러 열(행)을 고르고 끝 테두리를 끌면 고른 열(행)이 크기 비율대로 함께 바뀐다(patches/cell-drag-proportional.ts).
// 위 nested-table-table 의 claudeCellProps, claudeNestedPath 를 쓰므로 그 뒤에 넣는다
{
  const f = path.join(STUDIO, 'src', 'engine', 'input-handler-table.ts');
  let src = fs.readFileSync(f, 'utf8');
  if (!src.includes('[claude-hwpx cell-drag-proportional]')) {
    const eol = (s) => (src.includes('\r\n') ? s.replace(/\r?\n/g, '\r\n') : s);
    const blocks = fs.readFileSync(path.join(HERE, 'patches', 'cell-drag-proportional.ts'), 'utf8').replace(/\r\n/g, '\n')
      .replace(/^\/\/ ==== find ====\n/, '').split('\n// ==== next ====\n');
    for (const b of blocks) {
      const [find, replace] = b.split('\n// ==== replace ====\n');
      if (src.split(eol(find)).length !== 2) throw new Error('input-handler-table.ts 에서 패치 자리(cell-drag-proportional)를 하나로 못 찾았다');
      src = src.replace(eol(find), () => eol(replace.replace(/\n$/, '')));
    }
    fs.writeFileSync(f, src);
  }
}

// 스튜디오 웹 글꼴: public/fonts 는 저장소에서 assets/fonts 로 가는 링크인데 Windows 체크아웃에서는 그 경로가 든 글 파일로 남아
// vite 가 그대로 복사해 화면의 웹 글꼴이 모두 404 였다(2026-12-03 확인). 글 파일이면 실제 폴더로 바꾼다
{
  const pubFonts = path.join(STUDIO, 'public', 'fonts');
  const assetFonts = path.join(RHWP, 'assets', 'fonts');
  if (fs.existsSync(pubFonts) && !fs.lstatSync(pubFonts).isDirectory() && fs.existsSync(assetFonts)) {
    fs.unlinkSync(pubFonts);
    fs.mkdirSync(pubFonts);
    for (const f of fs.readdirSync(assetFonts)) if (/\.woff2?$/.test(f)) fs.copyFileSync(path.join(assetFonts, f), path.join(pubFonts, f));
  }
}

// 4. 빌드
if (!fs.existsSync(path.join(STUDIO, 'node_modules'))) sh('npm ci --no-audit --no-fund', STUDIO);
const nodeBin = (rel, ...args) => exec(process.execPath, [path.join(STUDIO, 'node_modules', rel), ...args], { cwd: STUDIO });
nodeBin('typescript/bin/tsc');
// vite 가 outDir 를 비울 때도 같은 크래시가 난다. 미리 지워 둔다.
rmrf(path.join(STUDIO, 'dist'));
nodeBin('vite/bin/vite.js', 'build', '--base=/studio/');

// 5. 산출물 배치
const dist = path.join(HERE, 'studio-dist');
rmrf(dist);
copyDir(path.join(STUDIO, 'dist'), dist);
// 서비스 워커는 옛 빌드를 캐시해 재빌드가 안 보이게 만든다. 로컬 브리지에는 필요 없다.
for (const f of fs.readdirSync(dist)) if (/^(sw|workbox-.*|registerSW)\.js$/.test(f)) fs.writeFileSync(path.join(dist, f), '');
// 서버가 Node 에서 같은 WASM 을 돌리도록(rhwp_layout.mjs, 한글이 없을 때 표 높이 보정) 짝이 맞는 JS 와 WASM 을 둔다.
// studio-dist/rhwp.js 는 번들과 짝이 다르다 — 쓰면 "function import requires a callable" 로 초기화가 실패한다.
fs.mkdirSync(path.join(dist, 'node'), { recursive: true });
for (const f of ['rhwp.js', 'rhwp_bg.wasm']) fs.copyFileSync(path.join(pkgDir, f), path.join(dist, 'node', f));

const sdk = path.join(HERE, 'sdk');
fs.mkdirSync(sdk, { recursive: true });
for (const f of ['index.js', 'transport.js', 'document-agent-contract.js']) {
  fs.copyFileSync(path.join(RHWP, 'npm', 'editor', f), path.join(sdk, f));
}
// 엔진 패치를 넣어 빌드했을 때만 원본 지문을 남긴다(release.mjs 가 이것을 보고 올린다. npm 원본 WASM 묶음은 올리지 않는다)
if (hasRust) fs.writeFileSync(path.join(dist, '.source-hash'), sourceHash());
console.log(`\n완료: rhwp ${RHWP_VERSION} + claude 플러그인 → ${dist}`);
