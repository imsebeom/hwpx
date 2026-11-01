#!/usr/bin/env node
/**
 * rhwp-studio 를 claude 플러그인을 넣어 빌드하고 studio-dist/, sdk/ 를 만든다.
 * Rust(~/.cargo 의 cargo, wasm-pack)가 있으면 patches/ 를 적용해 WASM 을 직접 빌드하고, 없으면 같은 버전의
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
//    Rust(cargo, wasm-pack)가 있으면 패치한 소스로 직접 빌드하고, 없으면 npm prebuilt 를 쓴다.
//    prebuilt 에서는 머리말/꼬리말 쪽 번호가 저장 시 빠지지만 cli.mjs save 의 보정(hwpx-zip.mjs)이 살린다.
const pkgDir = path.join(RHWP, 'pkg');
const cargoBin = path.join(os.homedir(), '.cargo', 'bin');
const hasRust = ['cargo', 'wasm-pack'].every((b) => fs.existsSync(path.join(cargoBin, `${b}${process.platform === 'win32' ? '.exe' : ''}`)));
// 패치 두 형태: anchor 앞에 insert 끼우기, 또는 find 를 replace 로 바꾸기(이미 replace 가 들어 있으면 건너뜀).
// ⚠ 이미 적용한 patches/*.rs 를 고치면 다시 적용되지 않는다(소스의 표식만 보고 건너뛰고, pkg/.claude-patched 가 이름만 보고 WASM 빌드도 건너뛴다).
//    고친 뒤에는 .build/rhwp 소스에서 그 패치 덩어리(표식 줄부터 anchor 앞까지)를 걷어 내고 .build/rhwp/pkg/.claude-patched 를 지운 다음 --build.
//    2026-10-21 memo-new 에서 두 번 옛 코드로 빌드됐다. 내용 대조로 막으려 했으나 뒤 패치가 앞 패치 자리를 다시 고쳐 오탐이 나서 접었다.
const RUST_PATCHES = [
  {
    id: 'hwpx-hf-autonum',
    file: 'src/serializer/hwpx/section.rs',
    anchor: '            c if (c as u32) < 0x20 => { /* 기타 제어문자 무시 */ }',
    insert: fs.readFileSync(path.join(HERE, 'patches', 'hwpx-hf-autonum.rs'), 'utf8'),
    done: '[claude-hwpx 패치]',
  },
  // rhwp#7419 — 줄 배치 없는 글자처럼 취급 표가 적힌 높이로 눌려 아래 표와 겹치는 것(patches/tac-no-ls-*.rs, devel 판은 개발 폴더 fix7419_devel.patch)
  ...['tac-no-ls-shrink', 'tac-no-ls-nested'].map((id) => {
    // git 이 체크아웃하며 CRLF 로 바꿔도 나눌 수 있게 LF 로 맞춘다(소스 쪽 줄바꿈은 아래에서 다시 맞춘다)
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', `${id}.rs`), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id, file: 'src/renderer/height_measurer.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace, done: `[claude-hwpx ${id}]` };
  }),
  // 새로 만든 표 캡션의 글자 위치표가 글자 수와 어긋나 번호가 두 빈칸 뒤로 가고 끝에 글을 넣으면 패닉 나던 것(patches/table-caption-default.rs)
  ...['table-caption-default'].map((id) => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', `${id}.rs`), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id, file: 'src/document_core/commands/table_ops.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace, done: `[claude-hwpx ${id}]` };
  }),
  // 문단 모양 대화상자에서 아무것도 안 바꾸고 설정을 눌러도 문단에 네 변 실선 상자가 생기던 것(patches/para-bf-base-*.rs)
  {
    id: 'para-bf-base',
    file: 'src/document_core/commands/formatting.rs',
    anchor: '    pub fn apply_para_format_native(',
    insert: fs.readFileSync(path.join(HERE, 'patches', 'para-bf-base-helper.rs'), 'utf8').replace(/\r\n/g, '\n'),
    done: '[claude-hwpx para-bf-base]',
  },
  ...['para-bf-base-body', 'para-bf-base-cell'].map((id) => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', `${id}.rs`), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id, file: 'src/document_core/commands/formatting.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace, done: `[claude-hwpx ${id}]` };
  }),
  // 표 오른쪽 끝(아래 끝)까지 셀을 합치면 없던 오른쪽(아래) 선이 생기던 것(patches/merge-edge-*.rs)
  ...[['merge-edge', '    pub fn merge_table_cells_native(', 'merge-edge-helper'],
    ['merge-edge-after', '        let reflow_cell: Option<(usize, usize)> = {', 'merge-edge-after']].map(([id, anchor, f]) => ({
    id, file: 'src/document_core/commands/table_ops.rs', anchor,
    insert: fs.readFileSync(path.join(HERE, 'patches', `${f}.rs`), 'utf8').replace(/\r\n/g, '\n'),
    done: `[claude-hwpx ${id}]`,
  })),
  // Ctrl+K,H/R/C — 표시 글을 감싼 필드(하이퍼링크, 상호 참조, 문서 요약) 넣기(patches/field-ex-*.rs)
  ...[['field-ex', 'src/document_core/queries/field_query.rs', 'fn insert_click_here_field_in_para(', 'field-ex-helper'],
    ['field-ex-method', 'src/document_core/queries/field_query.rs', '    /// getFieldList: 모든 필드를 JSON 배열로 반환', 'field-ex-method'],
    ['field-ex-wasm', 'src/wasm_api.rs', '    /// 현재 본문 위치에 ClickHere 누름틀 필드를 삽입한다.', 'field-ex-wasm'],
    // 오른쪽 클릭 「새 메모」 — 고른 글에 한/글 형식 메모를 건다(patches/memo-new-*.rs)
    ['memo-new', 'src/document_core/queries/field_query.rs', '    /// getFieldList: 모든 필드를 JSON 배열로 반환', 'memo-new-method'],
    ['memo-new-wasm', 'src/wasm_api.rs', '    /// 현재 본문 위치에 ClickHere 누름틀 필드를 삽입한다.', 'memo-new-wasm'],
    // 메모 지우기, 본문 고치기(patches/memo-crud-*.rs). 걸린 글은 남기고 표식과 본문만 다룬다
    ['memo-crud', 'src/document_core/queries/field_query.rs', '    /// getFieldList: 모든 필드를 JSON 배열로 반환', 'memo-crud-method'],
    ['memo-crud-wasm', 'src/wasm_api.rs', '    /// 현재 본문 위치에 ClickHere 누름틀 필드를 삽입한다.', 'memo-crud-wasm'],
    // 메모 본문 서식(patches/memo-rich-*.rs)
    ['memo-rich', 'src/document_core/queries/field_query.rs', '    /// getFieldList: 모든 필드를 JSON 배열로 반환', 'memo-rich-method'],
    ['memo-rich-wasm', 'src/wasm_api.rs', '    /// 현재 본문 위치에 ClickHere 누름틀 필드를 삽입한다.', 'memo-rich-wasm']].map(([id, file, anchor, f]) => ({
    id, file, anchor,
    insert: fs.readFileSync(path.join(HERE, 'patches', `${f}.rs`), 'utf8').replace(/\r\n/g, '\n'),
    done: `[claude-hwpx ${id}]`,
  })),
  // 빈 머리말/꼬리말이 다시 열고 저장하면 문단 없는 subList 가 되어 한/글이 죽던 것(patches/hf-empty-para.rs)
  (() => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', 'hf-empty-para.rs'), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id: 'hf-empty-para', file: 'src/serializer/hwpx/section.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace, done: '[claude-hwpx hf-empty-para]' };
  })(),
  // 하이퍼링크, 날짜 필드 끝에 친 글이 필드 안으로 빨려 들던 것(patches/field-closed-edges.rs)
  (() => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', 'field-closed-edges.rs'), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id: 'field-closed-edges', file: 'src/model/paragraph.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace, done: '[claude-hwpx field-closed-edges]' };
  })(),
  (() => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', 'merge-edge-before.rs'), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id: 'merge-edge-before', file: 'src/document_core/commands/table_ops.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace, done: '[claude-hwpx merge-edge-before]' };
  })(),
  // 글자처럼 취급 개체(표, 그림, 수식) 뒤에서 입력, 삭제, 복사, 선택 음영이 한 칸씩 어긋나고 개체가 선택에 안 들던 것
  // (patches/caret-axis-*.rs). 캐럿 축 ↔ 글자, 나누기 축 변환, 캐럿 축 삭제, 복사, 음영. 스튜디오 쪽은 STUDIO_PATCHES
  ...[['caret-axis-helpers', 'src/document_core/helpers.rs', '/// ShapeObject에서 TextBox를 추출하는 헬퍼', 'fn caret_axis_items('],
    ['caret-axis-clip', 'src/document_core/commands/clipboard.rs', 'fn collect_max_clipboard_field_id(', 'fn remove_control_from_para('],
    ['caret-axis-copy', 'src/document_core/commands/clipboard.rs', '    /// 컨트롤 객체(표, 이미지, 도형)를 내부 클립보드에 복사한다.', 'fn copy_caret_paragraphs('],
    ['caret-axis-delete', 'src/document_core/commands/text_editing.rs', '    /// 표 셀에 대한 가변 참조를 얻는다.', 'fn delete_range_caret_native('],
    ['caret-axis-selbox-fn', 'src/document_core/queries/cursor_nav.rs', '/// 전체 중첩 경로가 같은 셀 컨테이너의 현재 문단을 가리키는지 확인한다.', 'fn caret_axis_find_control_box('],
    ['caret-axis-wasm', 'src/wasm_api.rs', '    /// 논리적 오프셋 → 텍스트 오프셋 변환.', 'js_name = convertCaretOffset']].map(([id, file, anchor, done]) => ({
    id, file, anchor, done,
    insert: fs.readFileSync(path.join(HERE, 'patches', `${id}.rs`), 'utf8').replace(/\r\n/g, '\n'),
  })),
  ...[['caret-axis-linestart', 'src/document_core/queries/cursor_nav.rs', 'utf16_pos_to_caret_idx(para, ls.text_start)'],
    ['caret-axis-selbox', 'src/document_core/queries/cursor_nav.rs', 'let mut hit_any = false;'],
    ['caret-axis-selsplit', 'src/document_core/queries/cursor_nav.rs', 'let mut hit_piece = false;'],
    ['caret-axis-insert', 'src/model/paragraph.rs', 'let after_inline = INSERT_AFTER_INLINE_CONTROLS'],
    ['caret-axis-paste-body', 'src/document_core/commands/clipboard.rs', '[claude-hwpx caret-axis paste-body]'],
    ['caret-axis-paste-cell', 'src/document_core/commands/clipboard.rs', '[claude-hwpx caret-axis paste-cell]'],
    ['caret-axis-html-body', 'src/document_core/commands/html_import.rs', '[claude-hwpx caret-axis html-body]'],
    ['caret-axis-html-cell', 'src/document_core/commands/html_import.rs', '[claude-hwpx caret-axis html-cell]']].map(([id, file, done]) => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', `${id}.rs`), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id, file, find: find.replace(/^\/\/ ==== find ====\n/, ''), replace, done };
  }),
  { id: 'caret-axis-insert-flag', file: 'src/model/paragraph.rs', anchor: '\nimpl Paragraph {\n', done: 'static INSERT_AFTER_INLINE_CONTROLS',
    insert: fs.readFileSync(path.join(HERE, 'patches', 'caret-axis-insert-flag.rs'), 'utf8').replace(/\r\n/g, '\n') },
  // 표 칸 문단에 글을 넣어도 줄 수가 그대로면 입력 전 줄 경계가 복원되어 한 줄에 몰리던 것(patches/cell-reflow-starts.rs)
  (() => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', 'cell-reflow-starts.rs'), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id: 'cell-reflow-starts', file: 'src/document_core/commands/text_editing.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace, done: '[claude-hwpx cell-reflow-starts]' };
  })(),
  // 칸 편집으로 글자처럼 취급 표가 커져도 쪽 나누기가 옛 줄 높이만 써서 쪽 끝 줄이 본문 밖으로 나가던 것(patches/tac-host-sync-*.rs)
  { id: 'tac-host-sync-measure', file: 'src/renderer/height_measurer.rs', anchor: '    /// 재귀적 높이 제한',
    insert: fs.readFileSync(path.join(HERE, 'patches', 'tac-host-sync-measure.rs'), 'utf8').replace(/\r\n/g, '\n'), done: '[claude-hwpx tac-host-sync] 편집한 표 하나' },
  { id: 'tac-host-sync-fn', file: 'src/document_core/commands/text_editing.rs', anchor: '    fn reflow_cell_paragraph_after_text_edit(',
    insert: fs.readFileSync(path.join(HERE, 'patches', 'tac-host-sync-fn.rs'), 'utf8').replace(/\r\n/g, '\n'), done: '글 없는 문단에 줄마다 표 하나' },
  (() => {
    // 입력과 삭제 두 경로에 같은 자리가 있어 모두 바꾼다(all)
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', 'tac-host-sync-call.rs'), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id: 'tac-host-sync-call', file: 'src/document_core/commands/text_editing.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace, all: true, done: '[claude-hwpx tac-host-sync] 표 높이가 바뀌었으면' };
  })(),
  // 칸 안 글자처럼 취급 표의 그림 크기를 바꾸면(자르기 등) 표 높이를 적힌 칸 높이 합으로 다시 세어 다른 칸이 눌리던 것(patches/cell-pic-delta-*.rs)
  { id: 'cell-pic-delta-before', file: 'src/document_core/commands/object_ops/table.rs', anchor: '        let caption_changed = {',
    insert: fs.readFileSync(path.join(HERE, 'patches', 'cell-pic-delta-before.rs'), 'utf8').replace(/\r\n/g, '\n'), done: '[claude-hwpx cell-pic-delta] 바꾸기 전' },
  (() => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', 'cell-pic-delta-after.rs'), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id: 'cell-pic-delta-after', file: 'src/document_core/commands/object_ops/table.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace, done: 'let mut claude_restored' };
  })(),
  // 글자처럼 취급 표를 끌면 남은 거리를 세로 위치에 적어 표가 다른 문단과 겹치던 것(patches/tac-table-move.rs)
  (() => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', 'tac-table-move.rs'), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id: 'tac-table-move', file: 'src/document_core/commands/table_ops.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace, done: '[claude-hwpx tac-table-move]' };
  })(),
  (() => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', 'tac-table-move-ret.rs'), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id: 'tac-table-move-ret', file: 'src/document_core/commands/table_ops.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace, done: '[claude-hwpx tac-table-move-ret]' };
  })(),
  // 표 칸 문단 안에 글자처럼 취급 그림 넣기(엔진은 칸 위에 뜬 그림으로만 넣었다, patches/cell-pic-inline-*.rs)
  ...['cell-pic-inline-a', 'cell-pic-inline-b', 'cell-pic-inline-c'].map((id) => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', `${id}.rs`), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id, file: 'src/document_core/commands/object_ops/picture.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace,
      done: id === 'cell-pic-inline-a' ? '[claude-hwpx cell-pic-inline] 표 칸' : `[claude-hwpx ${id}]` };
  }),
  // 표 칸 문단의 글자처럼 취급 그림 옆 캐럿이 첫 그림 가운데에 서던 것(patches/cell-inline-caret-*.rs)
  { id: 'cell-inline-caret-fn', file: 'src/document_core/queries/cursor_rect.rs', anchor: '    pub fn get_cursor_rect_in_cell_native(',
    insert: fs.readFileSync(path.join(HERE, 'patches', 'cell-inline-caret-fn.rs'), 'utf8').replace(/\r\n/g, '\n'), done: '[claude-hwpx cell-inline-caret] 표 칸' },
  ...['cell-inline-caret-call', 'cell-inline-caret-path'].map((id) => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', `${id}.rs`), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id, file: 'src/document_core/queries/cursor_rect.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace, done: `[claude-hwpx ${id}]` };
  }),
  (() => {
    // 칸 문단 나누기와 합치기 두 곳(all)
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', 'tac-host-sync-split.rs'), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id: 'tac-host-sync-split', file: 'src/document_core/commands/text_editing.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace, all: true, done: '[claude-hwpx tac-host-sync-split]' };
  })(),
  // 쪽 나누기 시작에 편집한(dirty) 글자처럼 취급 표를 모두 맞춘다 — 편집 경로마다 부르면 빠지는 곳이 생겼다(patches/tac-host-sync-paginate.rs, -deferred.rs)
  ...['tac-host-sync-paginate', 'tac-host-sync-deferred'].map((id) => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', `${id}.rs`), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id, file: 'src/document_core/queries/rendering.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace, done: `[claude-hwpx ${id}]` };
  }),
  // 바꾸기로 칸 글이 바뀌어도 표에 dirty 가 안 켜져 표가 늘지 않던 것(patches/replace-cell-dirty.rs)
  (() => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', 'replace-cell-dirty.rs'), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id: 'replace-cell-dirty', file: 'src/document_core/queries/search_query.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace, done: '[claude-hwpx replace-cell-dirty]' };
  })(),
  // 편집 뒤 표 높이는 처음 쪽을 나눌 때 잰 어긋남(rhwp 측정 − 한글이 적은 높이)을 뺀다 — 칸 안 표 등을 한글보다 크게 재어
  // 칸을 한 번만 고쳐도 표가 한글보다 9~32px 커지던 것(patches/tac-sync-offset-*.rs, 계산은 tac-host-sync-fn.rs)
  ...[['tac-sync-offset-field', 'src/model/table.rs', 'tac-sync-offset-field', 'pub claude_measure_offset'],
    ['tac-sync-offset-sweep', 'src/diagnostics/ir_field_sweep.rs', 'tac-sync-offset-sweep', 'claude_measure_offset: _,'],
    ['tac-sync-offset-init-a', 'src/document_core/commands/object_ops/table.rs', 'tac-sync-offset-init', 'claude_measure_offset: None'],
    ['tac-sync-offset-init-b', 'src/document_core/html_table_import.rs', 'tac-sync-offset-init', 'claude_measure_offset: None'],
    ['tac-sync-offset-init-c', 'src/scaffold/builder.rs', 'tac-sync-offset-init8', 'claude_measure_offset: None']].map(([id, file, f, done]) => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', `${f}.rs`), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id, file, find: find.replace(/^\/\/ ==== find ====\n/, ''), replace: replace.replace(/\n$/, ''), all: true, done };
  }),
  // 표 옆 글을 고쳐 줄을 다시 나누면 글자처럼 취급 표 줄에서 바깥 여백이 빠지던 것(patches/tac-line-outer.rs)
  // 표, 그림 끌어 옮기기를 놓을 때 개체를 그 문단 자리로 옮긴다(patches/move-control-para*.rs, 스튜디오 move-drop-line.ts)
  { id: 'move-control-para', file: 'src/document_core/commands/clipboard.rs', anchor: '    /// 컨트롤 객체(표, 이미지, 도형)를 내부 클립보드에 복사한다.\n    pub fn copy_control_native(',
    insert: fs.readFileSync(path.join(HERE, 'patches', 'move-control-para.rs'), 'utf8').replace(/\r\n/g, '\n'), done: '[claude-hwpx move-control-para] 본문 개체' },
  // move-control-para.rs 안에 들어 있는 수정(떠 있는 그림, 도형 문단의 줄 높이). 이름을 목록에 두어 이 수정 전에 빌드한 WASM 을 다시 빌드하게 한다
  // 편집 줄 표시 비트(1 << 30, wrap-save-mark)는 저장 판단용이라 그림 띠 시험의 줄 비교에서 뺀다(여러 곳을 한꺼번에)
  ...[32, 16].map((n) => {
    const pad = ' '.repeat(n);
    return {
      id: `wrap-save-mark-tests-${n}`, file: 'src/document_core/commands/text_editing.rs', all: true,
      find: `${pad}line.segment_width,\n${pad}line.tag,\n`,
      // 표식 이름을 wrap-save-mark 와 다르게 둔다 — 같으면 이 조각이 먼저 들어가 본 패치(wrap-save-mark)가 건너뛰어졌다
      replace: `${pad}line.segment_width,\n${pad}line.tag & !(1 << 30), // [claude-hwpx wrap-save-mark-tests] 표시 비트는 비교에서 뺀다\n`,
      // 줄머리 줄바꿈까지 넣는다 — 짧은 들여쓰기 판이 긴 판의 부분 글이 되어 건너뛰지 않게
      done: `\n${pad}line.tag & !(1 << 30), // [claude-hwpx wrap-save-mark-tests]`,
    };
  }),
  { id: 'move-float-line', file: 'src/document_core/commands/clipboard.rs', find: '[claude-hwpx move-float-line]', replace: '', done: '[claude-hwpx move-float-line]' },
  { id: 'move-band', file: 'src/document_core/commands/clipboard.rs', find: '[claude-hwpx move-band]', replace: '', done: '[claude-hwpx move-band]' },
  { id: 'move-release-band', file: 'src/document_core/commands/clipboard.rs', find: '[claude-hwpx move-release-band]', replace: '', done: '[claude-hwpx move-release-band]' },
  { id: 'move-control-para-wasm', file: 'src/wasm_api.rs', anchor: '    /// [claude-hwpx caret-axis] 켜 두는 동안',
    insert: fs.readFileSync(path.join(HERE, 'patches', 'move-control-para-wasm.rs'), 'utf8').replace(/\r\n/g, '\n'), done: 'js_name = moveControlToParagraph' },
  // 칸 안 두 그림 사이에 친 글이 둘째 그림 뒤로 가던 것(patches/insert-after-count-pos.rs, 나머지는 caret-axis-insert*, -helpers, -wasm, -bridge 안)
  (() => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', 'insert-after-count-pos.rs'), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id: 'insert-after-count-pos', file: 'src/model/paragraph.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace: replace.replace(/\n$/, ''), done: '[claude-hwpx insert-after-count-pos]' };
  })(),
  // 그림만 있는 칸 문단을 누르면 캐럿이 첫 그림 안쪽에 서던 것(patches/cell-pic-hit-*.rs, 캐럿 좌표는 cell-inline-caret-fn)
  { id: 'cell-pic-hit-fn', file: 'src/document_core/queries/cursor_rect.rs', anchor: '    /// 페이지 좌표에서 문서 위치 찾기 (네이티브)\n    pub fn hit_test_native(',
    insert: fs.readFileSync(path.join(HERE, 'patches', 'cell-pic-hit-fn.rs'), 'utf8').replace(/\r\n/g, '\n'), done: '[claude-hwpx cell-pic-hit] 글 없이' },
  ...[['cell-pic-hit-call', '[claude-hwpx cell-pic-hit] 그림만 있는'], ['cell-pic-hit-cell', '[claude-hwpx cell-pic-hit-cell]']].map(([id, done]) => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', `${id}.rs`), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id, file: 'src/document_core/queries/cursor_rect.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace: replace.replace(/\n$/, ''), done };
  }),
  // 글자처럼 취급 표의 행 높이를 저장 줄 배치 사다리로 정한다(patches/tac-row-ladder.rs)
  (() => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', 'tac-row-ladder.rs'), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id: 'tac-row-ladder', file: 'src/renderer/height_measurer.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace: replace.replace(/\n$/, ''), done: '[claude-hwpx tac-row-ladder]' };
  })(),
  ...['tac-line-outer', 'tac-line-outer-size'].map((id) => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', `${id}.rs`), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id, file: 'src/renderer/composer/line_breaking.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace: replace.replace(/\n$/, ''), done: `[claude-hwpx ${id}]` };
  }),
  // 칸 크기 조절에 표 높이를 함께 받는다 — Ctrl+위/아래로 고른 행만 키워도 모든 행이 비례로 커지던 것(patches/row-resize-th-*.rs, 스튜디오 row-resize-rendered.ts)
  ...['row-resize-th-parse', 'row-resize-th-apply'].map((id) => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', `${id}.rs`), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id, file: 'src/document_core/commands/table_ops.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace, done: id === 'row-resize-th-parse' ? 'let claude_table_height' : 'if claude_table_height.is_some()' };
  }),
  // 가운데 정렬 문단을 첫 글자부터 고르면 선택 음영이 줄 왼쪽 여백부터 칠해지던 것(patches/sel-left-at-glyph.rs)
  (() => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', 'sel-left-at-glyph.rs'), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id: 'sel-left-at-glyph', file: 'src/document_core/queries/cursor_nav.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace, done: '[claude-hwpx sel-left-at-glyph]' };
  })(),
  // 글머리표, 문단 번호가 있는 문단의 선택 음영이 글머리표 자리로 밀리던 것(patches/sel-skip-marker.rs, 본문과 칸 두 곳)
  (() => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', 'sel-skip-marker.rs'), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id: 'sel-skip-marker', file: 'src/document_core/queries/cursor_nav.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace: replace.replace(/\n$/, ''), all: true, done: '[claude-hwpx sel-skip-marker]' };
  })(),
  // 쪽을 넘는 칸에서 문단 끝 글자처럼 취급 그림이 칸 왼쪽에 한 번 더 그려지던 것(patches/cell-pic-split-dup.rs)
  (() => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', 'cell-pic-split-dup.rs'), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id: 'cell-pic-split-dup', file: 'src/renderer/layout/table_partial.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace: replace.replace(/\n$/, ''), done: '[claude-hwpx cell-pic-split-dup]' };
  })(),
  // 표 속 표: 테두리 위 hitTest 가 바깥 칸을 돌려주던 것, 칸 경로로 크기 조절과 칸 속성 조회(patches/nested-table-*.rs, 스튜디오 nested-table-*.ts)
  { id: 'nested-table-wasm', file: 'src/wasm_api.rs', anchor: '    /// 여러 셀의 width/height를 한 번에 조절한다 (배치).\n',
    insert: fs.readFileSync(path.join(HERE, 'patches', 'nested-table-wasm.rs'), 'utf8').replace(/\r\n/g, '\n'), done: '[claude-hwpx nested-table-wasm]' },
  // 글자처럼 취급하지 않는 그림의 본문 배치 — 편집 뒤에도 글이 그림을 비키게(patches/wrap-*.rs).
  // 파일 하나에 조각 여럿(// ==== next ====). 이미 들어간 조각은 바꾼 글이 소스에 있는지로 안다
  ...[
    ['wrap-band-fragment', 'src/renderer/height_measurer.rs'],
    ['wrap-side-policy', 'src/renderer/layout_frame.rs'],
    ['wrap-exclusion', 'src/renderer/float_placement.rs'],
    ['wrap-exclusion-tests', 'src/renderer/float_placement.rs'],
    ['wrap-page-exclusion', 'src/renderer/float_placement.rs'],
    ['wrap-page-band', 'src/renderer/composer/line_breaking.rs'],
    ['wrap-band-lead', 'src/document_core/commands/text_editing.rs'],
    ['wrap-page-edit', 'src/document_core/commands/text_editing.rs'],
    ['wrap-local-edit', 'src/document_core/commands/text_editing.rs'],
    ['wrap-para-offset', 'src/renderer/layout.rs'],
    ['wrap-behind-advance', 'src/renderer/layout.rs'],
    ['wrap-band-host-ladder', 'src/renderer/layout.rs'],
    ['wrap-band-owner-pub', 'src/document_core/commands/text_editing.rs'],
    ['wrap-band-page-end', 'src/renderer/composer/line_breaking.rs'],
    ['wrap-split-follower', 'src/renderer/layout/paragraph_layout.rs'],
    ['wrap-margin-box', 'src/renderer/float_placement.rs'],
    ['wrap-props-release', 'src/document_core/commands/object_ops/picture.rs'],
    ['wrap-tab-empty-host', 'src/renderer/composer/line_breaking.rs'],
    ['wrap-band-backward', 'src/renderer/composer/line_breaking.rs'],
    ['wrap-band-backward-edit', 'src/document_core/commands/text_editing.rs'],
    ['wrap-save-band', 'src/serializer/hwpx/section.rs'],
    ['wrap-save-mark', 'src/document_core/commands/text_editing.rs'],
    ['wrap-text-flow-props', 'src/document_core/commands/object_ops/picture.rs'],
    ['nested-table-hit', 'src/document_core/queries/cursor_rect.rs'],
    ['nested-table-path', 'src/document_core/commands/table_ops.rs'],
    // 표 속 표 칸에 글자처럼 취급 그림 넣기의 줄 배치, 칸 안 그림 끌어 옮기기용 캐럿 칸 찾기(플러그인 installCellPicMove)
    ['cell-pic-nested', 'src/document_core/commands/object_ops/picture.rs'],
    ['cell-pic-caret', 'src/document_core/helpers.rs'],
    ['cell-pic-caret-wasm', 'src/wasm_api.rs'],
    // 표 속 표의 내용이 바뀌면 그 표 높이와 담은 줄 높이를 맞춘다(바깥 표만 맞춰 안쪽 표가 눌리고 칸 밖으로 나갔다)
    ['tac-nested-sync', 'src/document_core/commands/text_editing.rs'],
    // 문단 끝 글자처럼 취급 개체를 마지막 줄(안 들어가면 새 줄)에, 칸 붙여넣기 뒤 칸 안 뒤 문단 세로 위치
    ['tac-end-line', 'src/renderer/composer/line_breaking.rs'],
    ['cell-paste-vpos', 'src/document_core/commands/clipboard.rs'],
    // 낡은 저장 리셋(쪽 맨 위 vpos=0) — 편집으로 흐름이 밀리면 풀고, 반도 안 찬 쪽에서는 따르지 않는다
    ['stale-reset-edit', 'src/renderer/composer/line_breaking.rs'],
    ['stale-reset-fill', 'src/renderer/typeset.rs'],
    // 칸 안 각주가 든 글자처럼 취급 표의 쪽 맞춤에 그 각주 높이를 뺀다(쪽 맨 아래 표와 각주가 겹쳤다)
    ['tac-table-footnote', 'src/renderer/typeset.rs'],
    // 저장 스텝이 표 줄 전체 높이와 같으면 표 줄 높이를 줄이지 않는다(쪽 나누기와 화면이 2.2px 씩 어긋나 쪽 끝 줄이 넘쳤다)
    ['tac-cap-ladder', 'src/renderer/typeset.rs'],
    // 글자처럼 취급 표 비례 축소의 행별 하한을 줄을 쌓아 잰다(낡은 vertpos 에 빈 줄이 눌렸다)
    ['cell-floor-stack', 'src/renderer/height_measurer.rs'],
    // 칸을 위아래로 나눈 새 빈 칸이 원본 그림 줄 높이를 물려받던 것
    ['split-empty-stale', 'src/document_core/commands/table_ops.rs'],
    // 화면 배치가 빈 문단 뒤 줄 간격을 이중으로 셈해 저장 위치로 8px 씩 밀던 것
    ['lazy-base-empty-bridge', 'src/renderer/height_cursor.rs'],
    // 칸 안 글머리표 문단의 캐럿이 글머리표 위에 그려져 실제 위치와 두 글자까지 어긋나던 것(1단 칸, 표 속 표 칸)
    ['cell-caret-skip-marker', 'src/document_core/queries/cursor_rect.rs'],
    // 줄 배치 없는 칸: 표 안 표의 그림 문단 높이 0(그래프 잘림), RowBreak 표 보강 줄이 한 줄 문단의 끝 글자를 다음 줄로 밀던 것
    ['cell-load-inline', 'src/document_core/commands/document.rs'],
    // 줄 나눔을 한/글과 같게: 글자 폭 4 HWPUNIT 단위(장평 100% 반올림, 아니면 버림, 띄어쓰기는 반 칸 버림, 자간은 글자 폭의 %),
    // 허용치 0. 2026-10-05 한/글 폭 사다리 190여 건 실측(가정통신문 칸 글 「평가 시기」가 한/글에서만 두 줄이라 쪽이 밀렸다)
    ['hancom-quantum-measure', 'src/renderer/layout/text_measurement.rs'],
    ['hancom-quantum-export', 'src/renderer/layout.rs'],
    ['hancom-quantum-break', 'src/renderer/composer/line_breaking.rs'],
    ['hancom-quantum-test', 'src/renderer/composer/tests.rs'],
    // 글자 단위 줄 나눔에서도 줄 머리 금칙 문자를 앞 글자와 묶는다(한/글은 「다.」를 함께 내린다)
    ['char-kinsoku', 'src/renderer/composer/line_breaking.rs'],
    // 글머리표 문단은 표식 자리(글머리 칸 + 본문과의 거리)만큼 좁은 폭에서 줄을 채운다(종전에는 표식이 없는 것처럼 채웠다)
    ['bullet-advance', 'src/renderer/composer/line_breaking.rs'],
    // 줄 간격을 4 HWPUNIT 단위로, 「줄 간격에 영향」이 켜진 글자처럼 취급 개체 줄은 줄 간격 % 를 개체 높이에(머리 표 아래가 좁아 뒤가 당겨졌다)
    ['line-spacing-quantum', 'src/renderer/composer/line_breaking.rs'],
    // 한컴산뜻돋움, 한컴 고딕, 나눔스퀘어의 글자 폭(글꼴 파일 hmtx 에서 뽑음 — 개발 폴더 test/linebreak/gen_font_patch.py 가 만든다)
    ['font-metrics-extra', 'src/renderer/font_metrics_overlays.rs'],
    // 최소 공백: 쪼개지는 낱말은 공백을 줄여 마저 담고, 이미 줄여 채운 줄에는 새 낱말을 당겨 오지 않는다
    ['condense-pull', 'src/renderer/composer/line_breaking.rs'],
    // 메모 보기: 메모 목록 API(본문, 작성자, 일시, 걸린 글 범위 — 문단을 넘는 메모 포함), python-hwpx 메모 묶음 읽기,
    // 저장할 때 메모 필드 zorder(한/글은 이 값이 메모 번호와 다르면 메모의 끝 표식을 버린다)
    ['memo-list', 'src/document_core/queries/field_query.rs'],
    ['memo-list-wasm', 'src/wasm_api.rs'],
    ['memogroup-read', 'src/parser/hwpx/section.rs'],
    ['memo-zorder', 'src/serializer/hwpx/field.rs'],
    // 폭 표가 빌드에 없는 글꼴: 서버가 설치된 글꼴 파일에서 읽은 폭 표(font-metrics.mjs)를 실행 중에 등록해 쓴다(한/글과 같은 방식)
    ['font-metrics-runtime', 'src/renderer/font_metrics_data.rs'],
    ['font-metrics-runtime-wasm', 'src/wasm_api.rs'],
    // 번호(문단, 컨트롤)로 표를 찾는 조회는 최외곽 표만: 표 속 표는 칸 안 문단 번호를 써서 본문 표와 번호가 겹치면
    // 다른 쪽에 선택 상자가 하나 더 그려지고 그 안의 그림이 눌리지 않았다(문항카드 3쪽 표와 2쪽 그래프 상자)
    ['nested-table-skip-bbox', 'src/document_core/commands/table_ops.rs'],
    ['nested-table-skip-cells', 'src/document_core/commands/object_ops/table.rs'],
    ['nested-table-skip-cursor', 'src/document_core/queries/cursor_rect.rs'],
    // 표 속 표 칸의 그림 크기를 바꾸면 줄을 다시 나누고 안쪽 표 높이를 다시 잰다. 바깥 표가 글자처럼 취급이 아니어도
    // 그 안의 표 속 표를 편집 뒤 맞춤 대상에 넣는다(그림을 줄이거나 글을 지워도 상자가 안 줄었다)
    ['cell-pic-resize-nested', 'src/document_core/commands/object_ops/table.rs'],
    ['nested-sync-nontac', 'src/document_core/commands/text_editing.rs'],
  ].flatMap(([id, file]) => {
    const blocks = fs.readFileSync(path.join(HERE, 'patches', `${id}.rs`), 'utf8').replace(/\r\n/g, '\n')
      .replace(/^\/\/ ==== find ====\n/, '').split('\n// ==== next ====\n').map((b) => b.split('\n// ==== replace ====\n'));
    // 뒤 패치가 앞 패치의 코드를 고쳐 쓰기도 해서 「바꾼 글이 소스에 있는가」로는 이미 넣었는지 알 수 없다(다시 넣다가 멈추거나
    // 두 번 넣었다). 첫 조각의 표식([claude-hwpx …])이 소스에 있으면 그 파일의 조각을 모두 넣은 것으로 본다
    // 조각들은 한 묶음(blocks)으로 넣는다 — 조각마다 판단하면 첫 조각이 표식을 넣은 뒤 나머지 조각을 건너뛰었다
    const marker = (blocks[0][1].match(/\[claude-hwpx [\w-]+\]/) ?? [])[0];
    const parts = blocks.map(([find, replace]) => ({ find, replace: replace.replace(/\n$/, '') }));
    return [{ id, file, blocks: parts, done: marker ?? parts[0].replace }];
  }),
  // 한/글 줄 기록이 없는 문단은 글자처럼 취급 표의 여러 문단 칸에서도 칸 마지막 줄 간격을 빼고 잰다
  // (행마다 줄 간격 하나씩 커서 표가 한/글보다 길었다. patches/cell-trailing-ls-synth.rs, 두 곳)
  (() => {
    const [find, replace] = fs.readFileSync(path.join(HERE, 'patches', 'cell-trailing-ls-synth.rs'), 'utf8').replace(/\r\n/g, '\n').split('\n// ==== replace ====\n');
    return { id: 'cell-trailing-ls-synth', file: 'src/renderer/height_measurer.rs', find: find.replace(/^\/\/ ==== find ====\n/, ''), replace: replace.replace(/\n$/, ''), all: true, done: '[claude-hwpx cell-trailing-ls-synth]' };
  })(),
  // 삽화 삽입 스크립트 산출물(한국문화 12, 14단원)이 한/글과 다르게 그려지던 것(2026-10-06). 위 패치를 모두 넣은 소스 기준으로
  // 만든 조각이라 맨 끝에 넣는다
  ...[
    // 스스로 닫힌 빈 문단 <hp:p/> 를 버리던 것, 글자 모양 없는 빈 문단과 개체만 있는 줄을 12px 로 재던 것
    ['empty-para', 'src/parser/hwpx/section.rs'],
    ['empty-para-charpr', 'src/renderer/composer/line_breaking.rs'],
    ['control-line-charpr', 'src/renderer/composer/line_breaking.rs'],
    // 칸 내용을 바꿔 줄 배치가 없는 표의 낡은 선언 높이를 최소 높이로 쓰던 것, 빈 앵커 문단의 위아래 배치 표 높이에 빈 줄을 더하던 것
    ['stale-declared-grow', 'src/renderer/height_measurer.rs'],
    ['stale-declared-grow-layout', 'src/renderer/layout/table_layout.rs'],
    ['empty-host-nested-tab', 'src/renderer/height_measurer.rs'],
    // 같은 칸 속 표를 그리는 쪽: 칸 선언이 여백뿐인 줄 배치 없는 칸의 행을 줄인 여백으로 재던 것, 가운데 정렬 칸이 그 표 높이를 빼고 재던 것
    ['no-ls-row-pad', 'src/renderer/layout/table_layout.rs'],
    ['empty-host-nested-tab-valign', 'src/renderer/layout/table_layout.rs'],
    // 열 때 줄 배치를 합성한 문단을 어울림 그림 옆 띠로 짜고, 띠 안 글자처럼 취급 표를 띠 왼쪽에 두기
    ['load-picture-band', 'src/renderer/composer/line_breaking.rs'],
    ['load-picture-band-export', 'src/renderer/composer.rs'],
    ['load-picture-band-load', 'src/document_core/commands/document.rs'],
    ['tac-table-band', 'src/renderer/layout.rs'],
    // 한/글이 저장한 판: 글 없는 어울림 그림 문단 뒤 문단도 빈 문단이면 저장 사다리를 묻지 않아 그림 문단 줄이 빠지던 것
    ['square-band-ladder', 'src/renderer/layout.rs'],
    // CORE 실적표가 한/글 9쪽인데 13쪽이던 것(2026-10-06): HWPX 표의 안쪽 여백 네 방향 0 을 미지정으로 보고 칸 여백을 세로에 쓰던 것,
    // 칸 안 빈 문단의 위아래 배치 그림 높이에 빈 줄을 더하던 것(한/글은 max)
    ['table-zero-pad', 'src/model/table.rs'],
    ['table-zero-pad-measure', 'src/renderer/height_measurer.rs'],
    ['table-zero-pad-layout', 'src/renderer/layout/table_layout.rs'],
    ['table-zero-pad-float', 'src/renderer/float_placement.rs'],
    ['empty-host-object-max', 'src/renderer/height_measurer.rs'],
    ['empty-host-object-max-layout', 'src/renderer/layout/table_layout.rs'],
    ['empty-host-object-max-partial', 'src/renderer/layout/table_partial.rs'],
    // HTML 붙이기가 태그 사이 소스 줄바꿈을 글자로 넣던 것(칸 블록 붙이기, 웹 페이지 붙이기)
    ['html-paste-whitespace', 'src/document_core/commands/html_import.rs'],
    // HTML 붙이기 칸 경로판이 붙인 문단을 다시 나누지 않던 것(긴 글이 한 줄에 눌림), 칸 블록 복사가 칸마다 쓰는 내부 클립보드 보관함
    ['html-paste-path-reflow', 'src/document_core/commands/html_import.rs'],
    ['clipboard-stash', 'src/wasm_api.rs'],
    // 표 속 표 끌어 옮기기를 같은 칸 안 문단 자리로(스튜디오 move-drop-nested 와 짝)
    ['move-control-cell', 'src/document_core/commands/clipboard.rs'],
    ['move-control-cell-wasm', 'src/wasm_api.rs'],
    ['cell-tac-object-preceding', 'src/renderer/layout/table_layout.rs'],
    // 쪽에 걸친 칸에서 글이 있는 문단의 글자처럼 취급 표를 글 줄 다음이 아니라 표가 든 줄에(표 앞에 글자를 치면 표 높이만큼 빈 자리)
    ['cell-tac-table-line', 'src/renderer/layout/table_partial.rs'],
    // 줄 배치 없는 문단의 글자처럼 취급 + 글 뒤로/글 앞으로 표가 높이를 차지하지 않아 다음 문단이 표 위에 겹치던 것
    ['tac-overlay-flow', 'src/renderer/layout.rs'],
    // 쪽 본문보다 큰 글자처럼 취급 표(flowWithText=0)를 블록 표로 보아 쪽을 나누고, 한 문단에 여럿이면 순서까지 뒤집던 것
    ['oversized-tac-table', 'src/renderer/typeset.rs'],
    // 줄 배치 없는 빈 문단의 위아래 배치 표가 세로 오프셋만큼 내려 그려지는데 흐름은 표 높이만 전진해 다음 문단이 표 아래를 덮던 것
    ['empty-float-offset-flow', 'src/renderer/layout.rs'],
    ['empty-float-offset-flow-typeset', 'src/renderer/typeset.rs'],
    // 같은 문단의 표가 바깥 위 여백 없이 그려져 그만큼 높던 것
    ['empty-float-outer-top', 'src/renderer/layout.rs'],
    // 다음도 빈 문단 표일 때 표-표 줄 간격을 또 더해 다음 표가 밀리던 것
    ['empty-float-offset-gap', 'src/renderer/layout.rs'],
    // 「한 줄로 입력」 칸 문단을 문서를 열 때 칸 폭으로 나누던 것, 긴 한글 어절을 글자 단위로 나눌 때 글자 폭을 어림하던 것
    ['cell-squeeze-one-line', 'src/document_core/commands/document.rs'],
    ['hangul-word-char-widths', 'src/renderer/composer/line_breaking.rs'],
    // 줄 배치 없는 문단의 글자처럼 취급 표 뒤에 줄 간격을 절반만 더하던 것
    ['tac-synthetic-full-spacing', 'src/renderer/layout.rs'],
    ['partial-float-outer-top', 'src/renderer/layout/table_partial.rs'],
    // 쪽에 걸쳐 잘린 행의 높이에 줄인 칸 여백을 쓰던 것(내용이 선언을 넘으면 원래 여백)
    ['cut-row-pad', 'src/renderer/layout/table_layout.rs'],
    // 단보다 넓은 단 기준 가운데 표를 단 왼쪽에 붙이던 것(한/글은 단 가운데, 양쪽으로 넘침)
    ['wide-table-column-center', 'src/renderer/layout/table_layout.rs'],
    ['wide-table-column-center-float', 'src/renderer/float_placement.rs'],
    // 병합 칸이 다음 쪽으로 이어지는 조각의 마지막 행을 본문 끝까지 늘리지 않던 것
    ['rspan-fragment-fill', 'src/renderer/layout/table_partial.rs'],
    // 세로 가운데 정렬 칸이 줄 배치 없는 문단의 칸 안 글자처럼 취급 표가 자란 몫을 빼고 재 내용을 내려 그리던 것
    ['cell-tac-nested-valign', 'src/renderer/layout/table_layout.rs'],
    // 칸 안의 표를 지울 경로 메서드가 없던 것(deleteCellPictureControlByPath 가 표도 받고, 지운 뒤 바깥 표 높이를 다시 잰다)
    ['cell-table-delete', 'src/document_core/commands/object_ops/table.rs'],
    // 줄 배치를 새로 짤 때 빈칸을 늘 반각으로 재던 것. 「글꼴에 어울리는 빈칸」(useFontSpace)이 켜진 글자 모양은 글꼴 고유 폭이다
    // (한/글 2024 실측 2026-10-17, test/conformance/lab 의 e1 실험: 글꼴 5종 × 설정 2 × 장평과 자간 2)
    ['use-font-space-mod', 'src/renderer/mod.rs'],
    ['use-font-space-style-resolver', 'src/renderer/style_resolver.rs'],
    ['use-font-space-text-measurement', 'src/renderer/layout/text_measurement.rs'],
    ['use-font-space-composer', 'src/renderer/composer.rs'],
    // upstream 시험이 옛 캡션 글(「표」+빈칸 둘)을 기대하던 것을 한/글과 같은 캡션(table-caption-default)에 맞춘다
    ['table-caption-default-tests', 'src/wasm_api/tests.rs'],
    // 실행 중 등록한 글꼴 파일 폭 표를 내장 표보다 먼저 본다(한/글 = 글꼴 파일 폭, test/conformance/lab e2, e5)
    ['font-file-first-font-metrics-data', 'src/renderer/font_metrics_data.rs'],
    // 한컴 내장 글꼴(휴먼명조)의 기호 폭을 한/글 2024 실측값으로(`·`, `…`, 따옴표 전각, `—` 0.879em, lab e5)
    ['hft-symbol-widths-text-measurement', 'src/renderer/layout/text_measurement.rs'],
    // 빈칸, 문장 부호, 기호를 앞 글자 범주가 아니라 한/글처럼 고정 범주(라틴, 기호)의 글꼴로 잰다(lab e7, e8)
    ['lang-category-style-resolver', 'src/renderer/style_resolver.rs'],
    ['lang-category-composer', 'src/renderer/composer.rs'],
    ['lang-category-text-editing', 'src/document_core/commands/text_editing.rs'],
    ['lang-category-tests', 'src/renderer/composer/tests.rs'],
    // 문서를 열 때 줄 배치 없는 칸 문단을 다시 짜며 문단 여백을 빼지 않던 것(편집 경로와 같게, 한/글도 뺀다)
    ['cell-para-margin-document', 'src/document_core/commands/document.rs'],
    // 대체 글꼴로 바뀌는 한컴 글꼴도 한/글에서 잰 폭 표(editor/hft-metrics.json)가 있으면 원래 이름으로 잰다
    ['hft-source-name-font-metrics-data', 'src/renderer/font_metrics_data.rs'],
    ['hft-source-name-style-resolver', 'src/renderer/style_resolver.rs'],
    // 줄 기록 하나뿐인 칸 문단에 합성 줄을 덧붙여 칸을 한 줄 늘리던 것
    ['no-synth-cell-line-document', 'src/document_core/commands/document.rs'],
    // 표 하나만 든 빈 문단의 높이는 선언한 표 높이(+세로 오프셋, 바깥 여백)로 잡는다
    ['empty-host-block-typeset', 'src/renderer/typeset.rs'],
    // 진하게도 보통 글자 폭으로 잰다(한/글 PDF 실측)
    ['bold-regular-width-text-measurement', 'src/renderer/layout/text_measurement.rs'],
    // 비율 줄 간격은 줄 높이를 4 단위로 내린 뒤 곱해 반올림한다(line-spacing-quantum 결과 위에 겹친다)
    ['spacing-quantum-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    // 쪽 끝 마지막 줄은 남은 높이가 줄 높이를 넘기만 하면 넣는다(4px 안전 여유 제거)
    ['page-end-fit-typeset', 'src/renderer/typeset.rs'],
    // 제목 외톨이 보정은 한/글이 저장한 줄 위치가 있을 때만 쓴다(합성 줄 vpos 로 오판하지 않게)
    ['heading-orphan-stored-typeset', 'src/renderer/typeset.rs'],
    // 「!」 는 글꼴과 상관없이 글자 크기의 절반 폭(한/글 PDF 실측, 글꼴 6종)
    ['exclam-half-text-measurement', 'src/renderer/layout/text_measurement.rs'],
    // 문단 모양 「한 줄로 입력」(lineWrap=SQUEEZE)을 읽고 되쓰며, 그 문단은 한 줄로 조판한다
    ['para-line-wrap-style', 'src/model/style.rs'],
    ['para-line-wrap-doc-info', 'src/parser/doc_info.rs'],
    ['para-line-wrap-tests', 'src/serializer/doc_info/tests.rs'],
    ['para-line-wrap-parser-header', 'src/parser/hwpx/header.rs'],
    ['para-line-wrap-serializer-header', 'src/serializer/hwpx/header.rs'],
    ['para-line-wrap-style-resolver', 'src/renderer/style_resolver.rs'],
    ['para-line-wrap-document', 'src/document_core/commands/document.rs'],
    // 줄 끝 빈칸 묶음은 시작 위치가 줄 폭 이하인 빈칸까지만 앞줄에, 나머지는 다음 줄 앞에(한/글 실측 e19)
    ['space-no-overflow-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    // 글자 단위 문단은 라틴, 숫자 바로 뒤 한글 앞에서도 꺾는다(「생성형 AI」 / 「를」, 정답본 97곳)
    ['latin-hangul-break-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    // 블록처럼 다루는 글자처럼 취급 표의 쪽 맞춤은 선언 높이 + 바깥 여백 위아래(한/글 줄 높이)로 본다
    ['tac-outer-margin-fit-typeset', 'src/renderer/typeset.rs'],
    // 글자처럼 취급 표 줄 높이에 위, 아래 캡션(높이 + 간격)을 넣고, 줄 배치 없는 캡션은 열 때 조판, 한 줄 표 문단은 쪽 끝에서 줄 높이만
    ['tac-caption-line-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    ['tac-caption-line-document', 'src/document_core/commands/document.rs'],
    ['tac-caption-line-typeset', 'src/renderer/typeset.rs'],
    // 실행 중 등록한 폭 표(글꼴 파일, 한/글 실측)의 폭은 문장 부호 덮어쓰기와 ㆍ 대체 없이 그대로 쓴다(lab e20)
    ['runtime-no-overlay-text-measurement', 'src/renderer/layout/text_measurement.rs'],
    // 등록 표가 있는 글꼴은 한양중고딕, 한양신명조 빈칸 예외(0.55em, 0.40em)를 쓰지 않는다(한/글 2024 는 0.5em, lab e24)
    ['runtime-no-space-overlay-text-measurement', 'src/renderer/layout/text_measurement.rs'],
    // 글 줄 뒤 어울림 표의 흐름 전진은 오프셋 + 바깥 여백 + 선언 높이(문단 줄 간격이 아니라)로 본다(d160)
    ['para-float-text-host-typeset', 'src/renderer/typeset.rs'],
    // 고정폭 빈칸 0.25em, 묶음 빈칸 0.5em(한/글 2024 실측, 글꼴과 설정 무관, lab e26)
    ['fixed-spaces-text-measurement', 'src/renderer/layout/text_measurement.rs'],
    // 번호 문단은 「번호 글의 실제 폭 + 본문과의 거리 + 너비 보정」을 줄 나눔에서 뺀다. 자동 내어쓰기가 꺼져 있으면 첫 줄만(lab e29)
    ['number-head-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    // 표만 담은 빈 문단(위아래 배치)은 오프셋과 바깥 여백이 0 이어도 선언 표 높이만 흐름에 더한다(문단 아래 간격 없음)
    ['empty-host-no-after-typeset', 'src/renderer/typeset.rs'],
    // 줄 배치를 다시 만든 문단의 vpos 사슬에 한/글처럼 문단 위아래 간격을 넣는다(표만 담은 문단의 아래 간격 제외)
    ['synth-vpos-spacing-document', 'src/document_core/commands/document.rs'],
    // 「표 나눔」(HWPX TABLE, 엔진 CellBreak) 표는 쪽 첫 행이 아니면 행을 칸 안에서 자르지 않고 통째로 다음 쪽에 넘긴다(REA hwpx_lab, 정답본 10/12)
    ['table-whole-rows-typeset', 'src/renderer/typeset.rs'],
    // 줄 시작은 앞 줄 마지막 글자 바로 다음(줄 경계의 조판 부호를 새 줄에 둔다, d309)
    ['break-ctrl-start-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    // 글머리표 글자 모양 크기가 0 이면 문단 글자 크기로 자리를 잡는다(lab e31)
    ['bullet-zero-size-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    // 글자 단위 문단에서 「•」 뒤 한글 앞도 꺾는 자리(lab e33)
    ['bullet-dot-word-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    // 쪽을 넘는 표에서 자르는 행에서 시작하는 병합 칸도 높이로 잘라 그린다(쪽 아래로 넘쳐 그리고 다음 쪽에 처음부터 다시 그리던 문제, d243)
    ['rowspan-cut-row-table-partial', 'src/renderer/layout/table_partial.rs'],
    // HWP5 에서 온 HWPX 라도 본문 문단 전체에 줄 배치가 없으면(스킬이 캐시를 지운 저장본) 열 때 줄 배치를 다시 만든다(선택 음영이 첫 줄에만 칠해지던 문제)
    ['hwp5-origin-stripped-document', 'src/document_core/commands/document.rs'],
    // 줄 배치 없는 문단의 글자처럼 취급 수식은 스크립트로 잰 크기가 적힌 높이보다 크면 그 크기로(빌더 수식이 칸에서 잘리던 문제)
    // 엔진이 만든 줄의 vpos 로 누적 높이를 되맞추지 않는다(에디터 편집 뒤 쪽이 어긋나던 문제, tests/edit_consistency.mjs)
    ['synth-no-snap-typeset', 'src/renderer/typeset.rs'],
    // 편집으로 구역 본문 줄을 모두 새로 만든 뒤(쪽 설정) 문서 열기처럼 vpos 사슬을 잇는다(문단마다 0 이던 문제, tests/edit_consistency.mjs)
    ['edit-vpos-chain-formatting', 'src/document_core/commands/formatting.rs'],
    // 문단 서식 바꾸기에서 번호, 글머리표 머리와 탭 설정이 바뀌어도 줄을 다시 나눈다(set_list 뒤 번호 폭이 빠지던 문제)
    ['head-reflow-gate-formatting', 'src/document_core/commands/formatting.rs'],
    // c:title 요소가 없어도 이름 있는 계열이 하나면 그 이름을 차트 제목으로(빌더 차트, 한/글 PDF 실측)
    ['chart-auto-title-renderer', 'crates/rhwp-ooxml-chart/src/renderer.rs'],
    // 빈칸 묶음 가운데서 꺾으면 앞줄에 빈칸을 적어도 둘(e35, 정답본 약 150곳). space-no-overflow 뒤에 둔다
    ['space-run-keep2-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    // 동그라미 글자 겹치기도 줄 나눔에서 「◯」 폭(장평 반영, 자간 빼고)만큼 차지(d113 한/글 PDF 실측, 정답본 18곳)
    ['char-overlap-width-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    // 순수 HWPX 에서 쪽 나눔 앞 빈 문단이 안 들어가면 다음 쪽으로(정답본 11곳 중 9곳, d078). 흡수는 HWP5 출처에만
    ['empty-before-break-typeset', 'src/renderer/typeset.rs'],
    // 1단 구역에서 여러 쪽에 걸쳐 나뉜 표 바로 다음 문단의 단 나누기는 무시(e37, d058)
    ['colbreak-after-split-table-typeset', 'src/renderer/typeset.rs'],
    ['word-compat-lineheight-font-metrics-data', 'src/renderer/font_metrics_data.rs'],
    ['word-compat-lineheight-style-resolver', 'src/renderer/style_resolver.rs'],
    ['word-compat-lineheight-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    ['ctrl-line-max-charpr-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    ['tac-cap-synth-typeset', 'src/renderer/typeset.rs'],
    ['empty-host-float-pic-typeset', 'src/renderer/typeset.rs'],
    ['unbounded-float-table-typeset', 'src/renderer/typeset.rs'],
    ['tail-overfill-spacing-table-layout', 'src/renderer/layout/table_layout.rs'],
    ['nested-cell-flow-pic-height-measurer', 'src/renderer/height_measurer.rs'],
    ['ws-multi-tac-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    ['percent-below-100-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    ['percent-below-100-style-resolver', 'src/renderer/style_resolver.rs'],
    ['row-visible-fit-typeset', 'src/renderer/typeset.rs'],
    ['narrow-margin-ignore-style-resolver', 'src/renderer/style_resolver.rs'],
    ['narrow-margin-ignore-layout-frame', 'src/renderer/layout_frame.rs'],
    ['narrow-margin-ignore-document', 'src/document_core/commands/document.rs'],
    ['narrow-margin-ignore-text-editing', 'src/document_core/commands/text_editing.rs'],
    ['narrow-margin-ignore-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    ['narrow-margin-ignore-paragraph-layout', 'src/renderer/layout/paragraph_layout.rs'],
    ['square-empty-host-line-typeset', 'src/renderer/typeset.rs'],
    ['square-empty-host-line-paragraph-layout', 'src/renderer/layout/paragraph_layout.rs'],
    ['tac-multi-fit-tail-typeset', 'src/renderer/typeset.rs'],
    ['cell-cut-trailing-spacing-table-layout', 'src/renderer/layout/table_layout.rs'],
    ['cell-split-outer-bottom-typeset', 'src/renderer/typeset.rs'],
    ['cut-pad-unscaled-table-layout', 'src/renderer/layout/table_layout.rs'],
    ['cut-row-pad-stored-table-layout', 'src/renderer/layout/table_layout.rs'],
    ['test-1949-bounds-tests', 'src/wasm_api/tests.rs'],
    ['terminal-squeeze-rest-typeset', 'src/renderer/typeset.rs'],
    // 줄 배치 없는 각주 문단도 불러올 때 줄을 만든다(각주 높이를 문단당 400 HU 로 세어 표가 각주와 겹치던 문제, 사용자 보고 2026-10-18)
    ['footnote-reflow-document', 'src/document_core/commands/document.rs'],
    // 들어가지 않는 표 칸 각주는 다음 쪽으로 넘기고, 각주 안전 여유 40px 는 HWPX 에서 뺀다(한/글 실측, 가이드북 2장, d327)
    ['footnote-carry-typeset', 'src/renderer/typeset.rs'],
    // 찾아 바꾸기가 각주, 미주 안 글도 찾고 바꾼다(스튜디오 footnote-search-* 와 짝)
    ['footnote-search-search-query', 'src/document_core/queries/search_query.rs'],
    ['footnote-search-wasm-api', 'src/wasm_api.rs'],
    // 선택 음영과 줄 시작에서 각주, 미주를 캐럿 칸으로 세지 않는다(사용자 보고 2026-10-19: 4장 칸 안 끌어 고르기 밀림,
    // 3장 본문 각주 뒤 조각이 줄 처음부터 그려짐. 종전 sel-footnote-slot 대체)
    ['sel-note-text-axis-helpers', 'src/document_core/helpers.rs'],
    ['sel-note-text-axis-cursor-nav', 'src/document_core/queries/cursor_nav.rs'],
    // 본문 캐럿 그리기의 각주 표지 자리도 같은 축으로(표지 바로 뒤 캐럿이 「,」 앞에 그려지던 문제), 선택은 표지 앞 자리에서 표지부터 칠함
    ['note-caret-axis-helpers', 'src/document_core/helpers.rs'],
    ['note-caret-axis-cursor-rect', 'src/document_core/queries/cursor_rect.rs'],
    ['note-caret-axis-cursor-nav', 'src/document_core/queries/cursor_nav.rs'],
    // 붙여넣기와 범위 지우기 뒤 각주, 미주 번호를 문서 순서대로 다시 매긴다(잘라 붙인 각주가 옛 번호를 가져가던 문제, 사용자 보고 2026-10-19)
    ['note-renumber-footnote-ops', 'src/document_core/commands/footnote_ops.rs'],
    ['note-renumber-clipboard', 'src/document_core/commands/clipboard.rs'],
    ['note-renumber-text-editing', 'src/document_core/commands/text_editing.rs'],
    // 표 칸 안 각주, 미주를 각주 편집 함수로 다룬다(칸 위치 등록 + 가짜 컨트롤 번호, 사용자 보고 2026-10-19 「위쪽 각주가 안 눌림」)
    ['fn-cell-target-mod', 'src/document_core/mod.rs'],
    ['fn-cell-target-document', 'src/document_core/commands/document.rs'],
    ['fn-cell-target-footnote-ops', 'src/document_core/commands/footnote_ops.rs'],
    ['fn-cell-target-cursor-rect', 'src/document_core/queries/cursor_rect.rs'],
    ['fn-cell-target-wasm-api', 'src/wasm_api.rs'],
    // 새 각주를 「각주」 스타일(9pt)로 만들고 표 칸 안에도 넣는다(insertFootnoteInCell, 사용자 요청 2026-10-19)
    ['fn-insert-note', 'src/document_core/commands/object_ops/note.rs'],
    ['fn-insert-wasm-api', 'src/wasm_api.rs'],
    // 각주, 미주 글에 글자 모양을 적용하고 읽는다(스튜디오 fn-char-format-* 와 짝, 각주 편집 중 Ctrl+B 무반응)
    ['fn-char-format-footnote-ops', 'src/document_core/commands/footnote_ops.rs'],
    ['fn-char-format-wasm-api', 'src/wasm_api.rs'],
    // HWP5 구역 끝 메모 목록(MEMO_LIST)의 본문을 메모 필드에 붙인다(hwp 를 hwpx 로 바꾸면 메모 본문이 사라지던 문제, 사용자 보고 2026-10-19)
    ['memo-list-body-text', 'src/parser/body_text.rs'],
    ['memo-list-section', 'src/serializer/hwpx/section.rs'],
    // 글머리표 문단 가로 배치를 한/글 실측대로(표식 자리 규칙, 이어지는 줄은 자동 내어쓰기일 때만 민다. lab exp/make_bulletindent.py 8종)
    ['bullet-place-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    ['bullet-place-composer', 'src/renderer/composer.rs'],
    ['bullet-place-paragraph-layout', 'src/renderer/layout/paragraph_layout.rs'],
    // 옆에 글 자리가 없는 어울림 개체 무리(도형 포함)는 열 때 자리 차지처럼 다루고 저장 때 되돌린다(d268 차트 둘, lab exp/make_squarepair.py)
    ['square-block-mod', 'src/document_core/mod.rs'],
    ['square-block-document', 'src/document_core/commands/document.rs'],
    // 어울림 도형(차트, OLE)도 띠로 비켜 다음 문단이 빈 자리로 흐른다(도형과 그림 여럿을 제외 영역으로, 띠 안 위아래 간격을 셈. lab exp/make_squarepair.py)
    ['shape-band-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    ['shape-band-document', 'src/document_core/commands/document.rs'],
    // 쪽 끝 맞춤 판정에 문단 위 간격을 센다(빈 문단 제외, 정답본 15/15. lab exp/harvest_fit_sb.py)
    ['fit-sb-typeset', 'src/renderer/typeset.rs'],
    // 글자처럼 취급 표가 여럿 든 문단에서 마지막이 아닌 표 뒤에 줄 간격을 두 번 더하지 않는다(d159 p134 +6px)
    ['tac-multi-trail-typeset', 'src/renderer/typeset.rs'],
    // 한 줄짜리 글자처럼 취급 개체 문단의 「시작이 본문 안이면 담는다」 판정에 위 간격을 센다(d268 둘째 구역 p200, 한/글 새 조판)
    ['atomic-top-sb-typeset', 'src/renderer/typeset.rs'],
    // 글 없는 문단의 자리 차지 표 바로 뒤 문단은 위 간격을 표 아래에 묻는다(정답본 19/19, d268 23쪽)
    ['tbl-next-sb-typeset', 'src/renderer/typeset.rs'],
    // 그리기 위치(한/글 PDF 기준선 대조 lab exp/rendery.py): 엔진이 만든 줄의 쪽 머리 위 간격, 쪽 vpos 기준점에서 쪽 머리 위 간격 빼기,
    // 문단 기준 표의 바깥 위 여백, 저장 줄 배치는 표와 개체 뒤에도 기준점 유지
    ['pagetop-sb-synth-paragraph-layout', 'src/renderer/layout/paragraph_layout.rs'],
    ['page-base-sb-layout', 'src/renderer/layout.rs'],
    ['para-tbl-omtop-table-layout', 'src/renderer/layout/table_layout.rs'],
    ['keep-stored-base-layout', 'src/renderer/layout.rs'],
    // 쪽에 걸친 문단 기준 표의 바깥 위 여백(HWPX 저장본, 오프셋 0 첫 조각 포함, d072), 쪽 머리 글자처럼 취급 표의 위 간격(d218, page-base-sb 뒤)
    ['partial-omtop-hwpx-table-partial', 'src/renderer/layout/table_partial.rs'],
    ['tac-top-sb-layout', 'src/renderer/layout.rs'],
    ['test-1949-omtop-tests', 'src/wasm_api/tests.rs'],
    // 하이픈 묶음도 글꼴 폭으로(한/글 사본 실험 6종). 0.3em 상한은 폭 표가 0.7em 넘는 글꼴만(Task #352)
    ['dash-natural-text-measurement', 'src/renderer/layout/text_measurement.rs'],
    // 엔진이 만든 줄도 도형 항목 뒤 쪽 기준점 유지(d334), HWPX 개체 줄은 쪽 끝에 넘쳐 담지 않음(새 조판 14/14),
    // HWPX 빈 앵커 자리 차지 표는 다음 항목이 표여도 위 간격을 쓰지 않음(새 조판 24/24)
    ['keep-synth-shape-layout', 'src/renderer/layout.rs'],
    ['atomic-hwpx-off-typeset', 'src/renderer/typeset.rs'],
    ['empty-anchor-sb-hwpx-typeset', 'src/renderer/typeset.rs'],
    // 앞 문단이 글 없이 글자처럼 취급 개체만 든 줄이면 엔진이 만든 줄도 vpos 로 앞으로 맞춘다(그리기, d333, d334)
    ['synth-fwd-tacobj-height-cursor', 'src/renderer/height_cursor.rs'],
    // 표만 담은 자리 차지 표 호스트 뒤 문단의 위 간격 묻음을 합성 vpos 와 그리기 되돌림에도(d189, tbl-next-sb 와 짝)
    ['synth-vpos-absorb-document', 'src/document_core/commands/document.rs'],
    ['float-host-backward-height-cursor', 'src/renderer/height_cursor.rs'],
    // 줄 배치 없는 HWPX 셀 단위 나눔 표는 행 안 자르기에서 완결 줄 하나면 남긴다(25px 고아 가드 면제, d189)
    ['cell-unit-keep-hwpx-typeset', 'src/renderer/typeset.rs'],
    // 한 문단의 뒤쪽 공동 앵커 표가 남은 자리에 안 들어가면 미루고 뒤 글이 지금 쪽을 채운다(d322, 한/글 사본 실험)
    ['defer-coanchored-fresh-typeset', 'src/renderer/typeset.rs'],
    ['multi-float-host-line-mod', 'src/renderer/mod.rs'],
    ['multi-float-host-line-typeset', 'src/renderer/typeset.rs'],
    ['multi-float-host-line-layout', 'src/renderer/layout.rs'],
    ['full-square-empty-mod', 'src/renderer/mod.rs'],
    ['full-square-empty-typeset', 'src/renderer/typeset.rs'],
    ['full-square-empty-layout', 'src/renderer/layout.rs'],
    ['visible-host-omtop-once-layout', 'src/renderer/layout.rs'],
    ['host-sa-vpos-height-cursor', 'src/renderer/height_cursor.rs'],
    ['cell-tacshape-line-paragraph-layout', 'src/renderer/layout/paragraph_layout.rs'],
    ['cell-tacshape-line-table-layout', 'src/renderer/layout/table_layout.rs'],
    ['cont-omtop-before-typeset', 'src/renderer/typeset.rs'],
    ['no-anchor-line-back-typeset', 'src/renderer/typeset.rs'],
    ['cut-first-tail-table-layout', 'src/renderer/layout/table_layout.rs'],
    ['host-title-offset-layout', 'src/renderer/layout.rs'],
    ['min-line-margin-style-resolver', 'src/renderer/style_resolver.rs'],
    ['synth-single-row-keep-composer', 'src/renderer/composer.rs'],
    ['unbounded-float-paint-table-layout', 'src/renderer/layout/table_layout.rs'],
    // 엔진이 만든 줄의 첫 vpos 0 은 저장 쪽 경계로 읽지 않는다(format_text 뒤 문단이 다음 쪽으로 넘어가던 문제)
    ['synth-no-reset-typeset', 'src/renderer/typeset.rs'],
    // 표 속성(캡션 등)을 바꾸면 표 높이를 다시 잰다(캡션 높이가 빠지던 문제)
    ['table-props-dirty-table-ops', 'src/document_core/commands/table_ops.rs'],
    // 문단 수가 바뀐 구역은 표 측정 캐시를 버린다(표 넣기 뒤 뒤쪽 표들이 다른 표 높이를 받던 문제)
    ['measure-cache-shift-rendering', 'src/document_core/queries/rendering.rs'],
    // 쪽 영역 제한 + 나누지 않음 빈 문단 표가 남은 자리에 안 들어가면 미루고 뒤 글이 지금 쪽을 채운다(한/글 실측, defer-coanchored-fresh 뒤에 와야 한다)
    ['restrict-float-defer-typeset', 'src/renderer/typeset.rs'],
    ['restrict-float-defer-layout', 'src/renderer/layout.rs'],
    // 쪽에 vpos 기준이 없을 때(이어지는 표로 시작한 쪽) 문단 간격을 줄여 세지 않는다(조판이 그리기보다 짧게 세어 뒤 표가 본문 아래로 넘치던 문제)
    ['no-base-trim-typeset', 'src/renderer/typeset.rs'],
    // 그림 자르기 값을 원본 크기(orgSz)와 imgDim 사이 비율로 바꿔 읽고 쓴다(두 단위가 다른 그림을 자르면 크게 확대돼 보이던 문제)
    ['crop-dim-scale', 'src/document_core/commands/object_ops/picture.rs'],
    // 셀 영역 배경과 대각선은 끝 칸의 병합 범위 끝까지, 끝 주소가 가려진 칸이면 셀 영역을 쓰지 않는다(한/글 사본 실험)
    ['cellzone-span-table-layout', 'src/renderer/layout/table_layout.rs'],
    // 가운뎃점 바로 뒤가 라틴, 숫자면 가운뎃점 앞뒤로 꺾지 않는다(새 정답본 307곳 모두)
    ['dot-latin-glue-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    // 어절 단위 한글 낱말은 한자, ・ 에서 끊지 않고, 글자 단위에서 ・ 는 줄 머리 금칙(한/글 사본 실험)
    ['word-cjk-glue-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    // 글자 단위 문단은 닫는 부호, 빗금, 쉼표, 붙임표 바로 뒤 한글 앞에서도 꺾는다(latin-hangul-break, bullet-dot-word 뒤에 와야 한다)
    ['close-hangul-break-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    // 문단 끝 빈칸 묶음도 처음 두 칸 뒤로는 시작 위치가 줄 폭을 넘으면 다음 줄로(한/글 사본 실험 ts, t2)
    ['trailing-space-wrap-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    // 전각 빈칸(U+3000)은 빈칸처럼 뒤에서 꺾고 줄 끝에 매단다(새 정답본 d266, d214)
    ['ideographic-space-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    // 하이픈 점 ‧ 도 줄 머리 금칙(새 정답본 한글 뒤 70곳 중 0)
    ['hyphen-point-kinsoku-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    // HWPX 표를 읽을 때 칸 폭을 표 열 격자에 맞춘다(열 폭은 단일 열 칸 최빈값, 마지막 열은 표 폭 - 나머지, 한/글 새 정답본 d007, d046, d200)
    ['table-grid-width-section', 'src/parser/hwpx/section.rs'],
    // 묶음 개체 안 글상자도 편집한다: 글상자 셀 경로 칸 번호에 묶음 자식 경로를 싣고, 글상자를 찾을 때 그 자식에서 찾는다(사용자 보고 워크시트 hwp)
    ['group-textbox-helpers', 'src/document_core/helpers.rs'],
    ['group-textbox-text-editing', 'src/document_core/commands/text_editing.rs'],
    ['group-textbox-clipboard', 'src/document_core/commands/clipboard.rs'],
    ['group-textbox-render-tree', 'src/renderer/render_tree.rs'],
    ['group-textbox-shape-layout', 'src/renderer/layout/shape_layout.rs'],
    ['group-textbox-table', 'src/document_core/commands/object_ops/table.rs'],
    ['group-textbox-cursor-rect', 'src/document_core/queries/cursor_rect.rs'],
    ['group-textbox-cursor-nav', 'src/document_core/queries/cursor_nav.rs'],
    ['group-textbox-doc-tree-nav', 'src/document_core/queries/doc_tree_nav.rs'],
    ['group-textbox-rendering', 'src/document_core/queries/rendering.rs'],
    ['ungroup-matrix-shape', 'src/document_core/commands/object_ops/shape.rs'],
    ['transparent-shape-shape-layout', 'src/renderer/layout/shape_layout.rs'],
    ['paren-dot-break-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    ['symbol-break-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    ['hft-bold-extra-text-measurement', 'src/renderer/layout/text_measurement.rs'],
    // 각주 겹침(가이드북 파트2 합본): 빈 문단 위아래 배치 표 전진에 캡션, 열 때 각주 번호를 순서대로, 쪽에 걸친 표 칸 각주는 표가 끝나는 쪽에,
    // 본문 문단 맞춤에 문단 안 각주, 줄 나누기에서 각주 안전 여유 빼지 않기(근거 lab README, exp/make_cellnote_split.py 13/13)
    ['empty-host-caption-typeset', 'src/renderer/typeset.rs'],
    ['note-renumber-load-document', 'src/document_core/commands/document.rs'],
    ['cellnote-split-end-typeset', 'src/renderer/typeset.rs'],
    ['body-note-fit-typeset', 'src/renderer/typeset.rs'],
    ['split-note-margin-typeset', 'src/renderer/typeset.rs'],
    // AI 편집 순서 시험(tests/edit_sequence.mjs)에서 나온 조판 어긋남: 글자처럼 취급을 바꾼 표의 줄 높이
    ['tac-toggle-reflow-table-ops', 'src/document_core/commands/table_ops.rs'],
    // 칸 편집 뒤 글자처럼 취급이 아닌 표는 적힌 높이를 바닥으로 쓰지 않고, 캡션 있는 글자처럼 취급 표는 높이와 줄을 맞춘다
    ['table-height-sync-text-editing', 'src/document_core/commands/text_editing.rs'],
    ['edited-nontac-stale-height-measurer', 'src/renderer/height_measurer.rs'],
    // insertParagraph 새 문단도 Enter 처럼 앞 문단 줄 배치 치수와 표식을 물려받는다
    ['empty-like-seg-paragraph', 'src/model/paragraph.rs'],
    // 쪽 설정으로 본문 폭이 바뀌면 각주, 미주 글도 다시 접는다
    ['reflow-notes-formatting', 'src/document_core/commands/formatting.rs'],
    // 빈 문단에 0..0 글자 서식을 주면 그 문단의 글자 모양을 바꾼다(format_text 가 빈 칸에도 크기를 입힌다)
    ['empty-para-char-shape-paragraph', 'src/model/paragraph.rs'],
    // 지운 열에 걸친 병합 칸 글을 새 폭으로 다시 접는다
    ['delcol-reflow-table-ops', 'src/document_core/commands/table_ops.rs'],
    // 글자 서식으로 다시 접은 본문 문단의 세로 위치를 앞뒤에 잇는다
    ['charfmt-vpos-chain-formatting', 'src/document_core/commands/formatting.rs'],
    // 문단 모양(줄 간격, 위아래 간격)을 바꾼 본문 문단과 그 되돌리기도 세로 위치를 뒤 문단까지 잇는다
    ['parafmt-vpos-chain-formatting', 'src/document_core/commands/formatting.rs'],
    // 상태 표시줄의 고른 글자 수(플러그인 selection-count): 범위 안 표, 글상자, 캡션 글까지 센다
    ['sel-char-count-wasm', 'src/wasm_api.rs'],
    // 「셀 단위로 나눔」 표 칸 안의 「셀 단위로 나눔」 1×1 중첩 표는 한 쪽보다 작아도 쪽 끝에서 나눈다(한국문화 1단원 사본 실험,
    // 조각은 자식 칸 CellUnit 으로 재고 legacy 조각 보정은 끈다. 줄 배치 없는 빈 문단은 접지 않고, 낡은 저장 vpos 는 쓰지 않는다)
    ['cell-nested-split-table-layout', 'src/renderer/layout/table_layout.rs'],
    // 한국문화 1단원 1쪽: 줄 배치 없는 문단의 글자처럼 취급 표 여럿은 표마다 바깥 여백 위아래를 두고 쌓고,
    // 칸 문단에 줄 배치가 빠진 글자처럼 취급 표는 선언 높이로 줄이지 않으며, 마지막 줄 높이에 문단 끝 빈 run 크기를 넣는다
    ['tac-multi-om-layout', 'src/renderer/layout.rs'],
    ['tac-stale-grow-height-measurer', 'src/renderer/height_measurer.rs'],
    ['end-run-height-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    // 결과보고서(학년별 수업 표 16개): 글자처럼 취급 표는 여러 행도, 쪽보다 커도 나누지 않고 낡은 선언 높이로 남은 자리에 넣지 않는다,
    // 글 + 글 앞으로 1행 표(「활동결과물」 꼬리표)뿐인 소제목은 글 문단으로, 통째로 넘어간 문단의 저장 줄 위치를 새 쪽 기준점으로
    ['tac-no-split-typeset', 'src/renderer/typeset.rs'],
    ['overlay-text-host-typeset', 'src/renderer/typeset.rs'],
    ['push-para-base-typeset', 'src/renderer/typeset.rs'],
    // 학년별 수업 표: 한/글은 열 때 글자처럼 취급 표 높이를 행 내용으로 다시 잰다(낡은 선언 높이로 누르지 않음)
    ['tac-no-shrink-hwpx-height-measurer', 'src/renderer/height_measurer.rs'],
    ['tac-no-shrink-hwpx-table-layout', 'src/renderer/layout/table_layout.rs'],
    ['span-ladder-trust-height-measurer', 'src/renderer/height_measurer.rs'],
    ['tac-flow-no-trim-typeset', 'src/renderer/typeset.rs'],
    ['tac-stored-line-keep-paragraph-layout', 'src/renderer/layout/paragraph_layout.rs'],
    ['ladder-pic-bottom-height-measurer', 'src/renderer/height_measurer.rs'],
    // 열 때 글자처럼 취급 표 높이 다시 재기(한/글처럼 적힌 값을 그대로 믿지 않음)와 그것을 정답본에서 맞추는 측정 고침
    ['ladder-stack-frag-height-measurer', 'src/renderer/height_measurer.rs'],
    ['zero-span-row-height-measurer', 'src/renderer/height_measurer.rs'],
    ['span-solve-zero-height-measurer', 'src/renderer/height_measurer.rs'],
    ['cellspacing-edge-table-layout', 'src/renderer/layout/table_layout.rs'],
    ['cellspacing-edge-height-measurer', 'src/renderer/height_measurer.rs'],
    ['span-topdown-height-measurer', 'src/renderer/height_measurer.rs'],
    ['tac-restate-on-open-document', 'src/document_core/commands/document.rs'],
    ['nolineseg-table-restate-document', 'src/document_core/commands/document.rs'],
    // 회귀 모음 한/글 대조로 찾은 것: 어울림 그림 칸 바닥, 다시 재기 뒤 쪽 리셋 지키기, 더미 줄 배치 칸 선언 키우기
    ['ladder-square-pic-height-measurer', 'src/renderer/height_measurer.rs'],
    ['restate-keep-reset-document', 'src/document_core/commands/document.rs'],
    ['dummy-cell-grow-table-layout', 'src/renderer/layout/table_layout.rs'],
    ['offset-float-om-layout', 'src/renderer/layout.rs'],
    ['cell-missing-line-gap-document', 'src/document_core/commands/document.rs'],
    ['rowbreak-frame-fit-typeset', 'src/renderer/typeset.rs'],
    ['restate-short-line-document', 'src/document_core/commands/document.rs'],
    ['nolineseg-tac-line-document', 'src/document_core/commands/document.rs'],
    ['cell-square-right-paragraph-layout', 'src/renderer/layout/paragraph_layout.rs'],
    // 문단 합치기가 필드 끝 표식을 세지 않아 저장 줄 시작이 표식 안을 가리켜 한/글이 문서를 잘랐다(patches/merge-field-end-*.rs)
    ['merge-field-end-paragraph', 'src/model/paragraph.rs'],
    ['merge-field-end-section', 'src/serializer/hwpx/section.rs'],
    // 에디터가 hwpx 에서 내보낸 hwp 도 hwpx 조판 규칙으로, 칸 안 메모 본문도 hwp 에(patches/hwpx-lineage-layout-*.rs)
    ['hwpx-lineage-layout-document', 'src/model/document.rs'],
    ['hwpx-lineage-layout-body-text', 'src/serializer/body_text.rs'],
    // 표 속 표 칸 그림 옆 캐럿과 클릭 판정(patches/nested-pic-caret-*.rs)
    ['nested-pic-caret-cursor-rect', 'src/document_core/queries/cursor_rect.rs'],
    // hwp 구역 끝 메모 목록을 품는 빈 문단을 본문으로 읽지 않는다
    ['memo-tail-root', 'src/parser/body_text.rs'],
    // 줄을 다시 나눌 때 글머리, 내어쓰기 비트를 한/글 규칙대로(patches/line-head-flags-*.rs)
    ['line-head-flags-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    ['line-head-flags-composer', 'src/renderer/composer.rs'],
    ['line-head-flags-document', 'src/document_core/commands/document.rs'],
    // 저장 세로 위치가 앞 문단 끝보다 벌어진 낡은 값을 열 때 닫는다(patches/stale-vpos-gap-*.rs)
    ['stale-vpos-gap-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    ['stale-vpos-gap-composer', 'src/renderer/composer.rs'],
    ['stale-vpos-gap-document', 'src/document_core/commands/document.rs'],
    // 정답본 쪽수(patches/block-host-reset-*.rs, carry-fit-*.rs)
    ['block-host-reset-typeset', 'src/renderer/typeset.rs'],
    ['carry-fit-typeset', 'src/renderer/typeset.rs'],
    ['carry-fit-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    // 쪽 번호 뒤 표(강의일지), 칸 어울림 그림 띠(c70), 저장된 칸 안 나눔(d129)
    ['pagenum-tac-break-typeset', 'src/renderer/typeset.rs'],
    ['cell-picture-band-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    ['cell-picture-band-composer', 'src/renderer/composer.rs'],
    ['cell-picture-band-document', 'src/document_core/commands/document.rs'],
    ['hard-break-keep-typeset', 'src/renderer/typeset.rs'],
    ['reset-no-rewind-table-layout', 'src/renderer/layout/table_layout.rs'],
    ['reset-unit-keep-typeset', 'src/renderer/typeset.rs'],
    ['first-cut-fit-typeset', 'src/renderer/typeset.rs'],
    ['zero-split-signal-typeset', 'src/renderer/typeset.rs'],
    ['shape-then-table-layout', 'src/renderer/layout.rs'],
    ['reset-strict-table-layout', 'src/renderer/layout/table_layout.rs'],
    ['absorb-page-half-table-layout', 'src/renderer/layout/table_layout.rs'],
    ['textheight-line-section', 'src/parser/hwpx/section.rs'],
    ['no-colpr-margin-section', 'src/parser/hwpx/section.rs'],
    ['tac-seg-index-layout', 'src/renderer/layout.rs'],
    ['tac-seg-index-paragraph-layout', 'src/renderer/layout/paragraph_layout.rs'],
    ['float-tail-spacing-typeset', 'src/renderer/typeset.rs'],
    ['float-tail-spacing-layout', 'src/renderer/layout.rs'],
    ['float-tail-spacing-table-partial', 'src/renderer/layout/table_partial.rs'],
    ['float-tail-spacing-table-layout', 'src/renderer/layout/table_layout.rs'],
    ['neg-offset-om-table-partial', 'src/renderer/layout/table_partial.rs'],
    ['rule-flow-renderer-mod', 'src/renderer/mod.rs'],
    ['rule-flow-model-table', 'src/model/table.rs'],
    ['rule-flow-model-paragraph', 'src/model/paragraph.rs'],
    ['rule-flow-diagnostics-ir-field-sweep', 'src/diagnostics/ir_field_sweep.rs'],
    ['rule-flow-document-core-commands-object-ops-table', 'src/document_core/commands/object_ops/table.rs'],
    ['rule-flow-document-core-html-table-import', 'src/document_core/html_table_import.rs'],
    ['rule-flow-scaffold-builder', 'src/scaffold/builder.rs'],
    ['rule-flow-document-core-queries-rendering', 'src/document_core/queries/rendering.rs'],
    ['rule-flow-renderer-layout', 'src/renderer/layout.rs'],
    ['rule-flow-renderer-layout-table-layout', 'src/renderer/layout/table_layout.rs'],
    ['rule-flow-renderer-height-measurer', 'src/renderer/height_measurer.rs'],
    ['rule-split-model-paragraph', 'src/model/paragraph.rs'],
    ['rule-split-diagnostics-ir-field-sweep', 'src/diagnostics/ir_field_sweep.rs'],
    ['rule-split-document-core-queries-rendering', 'src/document_core/queries/rendering.rs'],
    ['rule-split-renderer-typeset', 'src/renderer/typeset.rs'],
    ['rule-split-renderer-layout-table-partial', 'src/renderer/layout/table_partial.rs'],
    ['rule-lines-model-paragraph', 'src/model/paragraph.rs'],
    ['rule-lines-diagnostics-ir-field-sweep', 'src/diagnostics/ir_field_sweep.rs'],
    ['rule-lines-document-core-queries-rendering', 'src/document_core/queries/rendering.rs'],
    ['rule-pages-document-core-queries-rendering', 'src/document_core/queries/rendering.rs'],
    ['rule-saved-model-paragraph', 'src/model/paragraph.rs'],
    ['rule-saved-diagnostics-ir-field-sweep', 'src/diagnostics/ir_field_sweep.rs'],
    ['rule-saved-parser-hwpx-section', 'src/parser/hwpx/section.rs'],
    ['rule-lead-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    ['rule-break-text-measurement', 'src/renderer/layout/text_measurement.rs'],
    ['rule-break-layout', 'src/renderer/layout.rs'],
    ['rule-break-line-breaking', 'src/renderer/composer/line_breaking.rs'],
    ['rule-break-composer', 'src/renderer/composer.rs'],
    ['rule-break-rendering', 'src/document_core/queries/rendering.rs'],
    ['rule-break-style-resolver', 'src/renderer/style_resolver.rs'],
    ['rule-break-model-document', 'src/model/document.rs'],
    ['rule-break-raw-provenance', 'src/model/raw_provenance.rs'],
    ['rule-break-document', 'src/document_core/commands/document.rs'],
    ['rule-break-tests', 'src/wasm_api/tests.rs'],
    ['rule-break-paragraph', 'src/model/paragraph.rs'],
    ['rule-break-ir-sweep', 'src/diagnostics/ir_field_sweep.rs'],
    ['rule-break-parser', 'src/parser/hwpx/section.rs'],
    ['rule-track-delete', 'src/parser/hwpx/section.rs'],
    ['rule-track-delete-reset', 'src/parser/hwpx/section.rs'],
    ['rule-text-layout', 'src/renderer/layout.rs'],
    ['rule-text-entry', 'src/renderer/layout/paragraph_layout.rs'],
    ['rule-table-x', 'src/renderer/layout/table_layout.rs'],
    ['rule-table-model', 'src/model/table.rs'],
    ['rule-table-frag', 'src/model/paragraph.rs'],
    ['rule-table-object-ops', 'src/document_core/commands/object_ops/table.rs'],
    ['rule-table-html-import', 'src/document_core/html_table_import.rs'],
    ['rule-table-scaffold', 'src/scaffold/builder.rs'],
    ['rule-table-sweep', 'src/diagnostics/ir_field_sweep.rs'],
    ['rule-table-mod', 'src/renderer/layout.rs'],
    ['rule-table-full', 'src/renderer/layout/table_layout.rs'],
    ['rule-table-edit', 'src/document_core/commands/text_editing.rs'],
    ['rule-table-norm', 'src/document_core/queries/rendering.rs'],
    ['rule-table-pages', 'src/document_core/queries/rendering.rs'],
    ['rule-table-typeset-pub', 'src/renderer/typeset.rs'],
    ['rule-table-valign', 'src/renderer/style_resolver.rs'],
    ['rule-table-job', 'src/document_core/mod.rs'],
    ['rule-table-deferred2', 'src/document_core/queries/rendering.rs'],
    ['rule-table-tests', 'src/wasm_api/tests.rs'],
    ['rule-table-partial', 'src/renderer/layout/table_partial.rs'],
    ['rule-text-no-tail-patch', 'src/document_core/queries/rendering.rs'],
    ['rule-text-no-tail-patch-test', 'src/wasm_api/tests.rs'],
    ['rule-master-flow', 'src/renderer/layout.rs'],
    ['rule-form-builder', 'src/paint/builder.rs'],
    ['rule-form-canvaskit_policy', 'src/renderer/canvaskit_policy.rs'],
    ['rule-form-renderer', 'src/renderer/skia/renderer.rs'],
    ['rule-form-scenes', 'src/render_backend/scenes.rs'],
    ['rule-form-render-tree', 'src/renderer/render_tree.rs'],
    ['rule-form-paragraph-layout', 'src/renderer/layout/paragraph_layout.rs'],
    ['rule-form-shape-layout', 'src/renderer/layout/shape_layout.rs'],
    ['rule-form-svg', 'src/renderer/svg.rs'],
    ['rule-form-web-canvas', 'src/renderer/web_canvas.rs'],
  ].flatMap(([id, file]) => {
    const blocks = fs.readFileSync(path.join(HERE, 'patches', `${id}.rs`), 'utf8').replace(/\r\n/g, '\n')
      .replace(/^\/\/ ==== find ====\n/, '').split('\n// ==== next ====\n').map((b) => b.split('\n// ==== replace ====\n'));
    const marker = (blocks[0][1].match(/\[claude-hwpx [\w-]+\]/) ?? [])[0];
    const parts = blocks.map(([find, replace]) => ({ find, replace: replace.replace(/\n$/, '') }));
    return [{ id, file, blocks: parts, done: marker ?? parts[0].replace }];
  }),
];
const builtMark = path.join(pkgDir, '.claude-patched');
const builtIds = fs.existsSync(builtMark) ? fs.readFileSync(builtMark, 'utf8') : '';
// 규칙 코어는 패치 번호가 없으니 내용 해시로 다시 빌드할지 정한다
const ruleCoreMark = `rule-core-${createHash('sha256').update(fs.readFileSync(path.join(HERE, 'patches', 'rule_flow_core.rs.txt'))).update(fs.readFileSync(path.join(HERE, 'patches', 'rule_break_core.rs.txt'))).update(fs.readFileSync(path.join(HERE, 'patches', 'rule_text_core.rs.txt'))).update(fs.readFileSync(path.join(HERE, 'patches', 'rule_table_core.rs.txt'))).digest('hex').slice(0, 16)}`;
if (hasRust && (RUST_PATCHES.some((p) => !builtIds.includes(p.id)) || !builtIds.includes(ruleCoreMark))) {
  fs.copyFileSync(path.join(HERE, 'patches', 'rule_break_core.rs.txt'), path.join(RHWP, 'src/renderer/composer/rule_break.rs'));
  fs.copyFileSync(path.join(HERE, 'patches', 'rule_text_core.rs.txt'), path.join(RHWP, 'src/renderer/layout/rule_text.rs'));
  fs.copyFileSync(path.join(HERE, 'patches', 'rule_table_core.rs.txt'), path.join(RHWP, 'src/renderer/layout/rule_table.rs'));
  fs.copyFileSync(path.join(HERE, 'patches', 'rule_flow_core.rs.txt'), path.join(RHWP, 'src/renderer/rule_flow.rs'));   // 규칙 코어
  for (const p of RUST_PATCHES) {
    const f = path.join(RHWP, p.file);
    let src = fs.readFileSync(f, 'utf8');
    // 이미 빌드한 소스는 표지로 본다. 처음 적용할 때는 표지가 다른 패치 주석에 있을 수 있어 첫 조각 전체로 본다
    const plain = src.replace(/\r\n/g, '\n');
    if (builtIds.includes(p.id)) continue;
    if (!p.blocks ? plain.includes(p.done) : plain.includes(p.blocks[0].replace)) continue;
    const eol = (s) => (src.includes('\r\n') ? s.replace(/\r?\n/g, '\r\n') : s);   // 태그 판 소스는 CRLF 다
    if (p.blocks) {
      for (const [i, b] of p.blocks.entries()) {
        // 찾을 글 앞에 「// ==== all ====」 이 있으면 나오는 곳을 모두 바꾼다
        const all = b.find.startsWith('// ==== all ====\n');
        const find = all ? b.find.slice('// ==== all ====\n'.length) : b.find;
        const count = src.split(eol(find)).length - 1;
        if (all ? count < 1 : count !== 1) throw new Error(`${p.file} 에서 패치 자리(${p.id} 조각 ${i + 1})를 하나로 못 찾았다 — rhwp 버전이 바뀌었거나 옛 패치가 남았다면 --clean`);
        src = all ? src.split(eol(find)).join(eol(b.replace)) : src.replace(eol(find), () => eol(b.replace));
      }
      fs.writeFileSync(f, src);
      continue;
    }
    const at = eol(p.anchor ?? p.find);
    if (!src.includes(at)) throw new Error(`${p.file} 에서 패치 자리(${p.id})를 못 찾았다 — rhwp 버전이 바뀌었는지 확인`);
    src = p.anchor ? src.replace(at, eol(p.insert) + at) : p.all ? src.split(at).join(eol(p.replace)) : src.replace(at, eol(p.replace));
    fs.writeFileSync(f, src);
  }
  const env = { ...process.env, PATH: `${cargoBin}${path.delimiter}${process.env.PATH}` };
  guardTargetSize(env);
  exec(path.join(cargoBin, 'wasm-pack'),['build', '--target', 'web', '--release', '--locked', '--out-dir', 'pkg'], { cwd: RHWP, env });
  fs.writeFileSync(builtMark, `rhwp ${RHWP_VERSION} + ${ruleCoreMark} + ${RUST_PATCHES.map((p) => p.id).join(', ')}\n`);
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
