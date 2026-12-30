#!/usr/bin/env node
/**
 * 스킬 실행 창구. 파이썬 경로, UTF-8, 후처리와 검증을 안에서 처리한다. 사용법은 help 참조.
 */
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { SELF, hasModules, pythonPath, recordedPython } from './python.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SCRIPTS = path.join(HERE, 'scripts');
const HELP = `사용법: ${SELF} <명령> …

  new <원고.md> [결과.hwpx]              마크다운으로 새 문서를 만든다(학습지, 안내문 등 기본 디자인)
      --template gonmun|report|minutes|proposal|government|base   공문, 보고서 등 서식으로 만들 때
  read <문서.hwpx|.hwp>                  표까지 글자로 읽는다
  check <문서.hwpx>                      파일이 온전한지 검사한다
  fill <양식.hwpx> [--table 번호]        1단계(표를 고르지 않으면 모든 표): 채울 자리를 표시한 템플릿, 미리보기, 값 파일을 만든다
  fill <템플릿.hwpx> --approve           2단계: 사용자가 미리보기를 보고 좋다고 한 뒤에만 실행한다
  fill <템플릿.hwpx> <값.json> [결과]     3단계: 값을 채운다
  edit <문서.hwpx|.hwp>                  에디터로 연다. 열린 뒤에는 edit run|changes|outline|save|stop …
                                         (명령 전체는 references/editor-mode.md)
  install                                필요한 것을 설치한다(처음 쓸 때 저절로 한다)
  py <스크립트.py> [인자…]               scripts/ 의 도구나 직접 쓴 빌드 스크립트를 실행한다

결과 이름을 주지 않으면 원본 옆에 만들고, 같은 이름이 있으면 _2, _3 을 붙인다(덮어쓰지 않는다).`;

const say = (s) => console.log(s);
class Stop extends Error {}
const die = (msg) => { throw new Stop(msg); };

const env = {
  ...process.env,
  PYTHONUTF8: '1',
  PYTHONPATH: [SCRIPTS, process.env.PYTHONPATH].filter(Boolean).join(path.delimiter),
};
function py(script, args, { quiet = false } = {}) {
  const r = spawnSync(pythonPath(), [path.join(SCRIPTS, script), ...args], { env, windowsHide: true, encoding: 'utf8', stdio: quiet ? 'pipe' : 'inherit' });
  if (r.error) die(`파이썬을 실행하지 못했다: ${r.error.message}`);
  return r;
}
/** 실패하면 오류 끝부분을 보여 주고 멈춘다. */
function must(script, args) {
  const r = py(script, args, { quiet: true });
  if (r.status !== 0) die(`${script} 실패\n${(r.stderr + r.stdout).trim().split('\n').slice(-12).join('\n')}`);
  return r.stdout;
}

function input(file, exts) {
  if (!file) die(`파일을 적는다.\n\n${HELP}`);
  if (!fs.existsSync(file)) die(`파일이 없다: ${path.resolve(file)}`);
  if (!exts.includes(path.extname(file).toLowerCase())) die(`${exts.join(', ')} 파일만 된다: ${file}`);
  return path.resolve(file);
}
/** 결과 경로. 이름을 주었는데 이미 있으면 멈추고, 주지 않았으면 빈 번호를 찾는다. */
function output(given, fallback) {
  if (given) {
    if (fs.existsSync(given)) die(`이미 있는 파일이다(덮어쓰지 않는다): ${path.resolve(given)}`);
    fs.mkdirSync(path.dirname(path.resolve(given)), { recursive: true });
    return path.resolve(given);
  }
  const { dir, name, ext } = path.parse(fallback);
  for (let n = 1; ; n++) {
    const p = path.join(dir, `${name}${n > 1 ? `_${n}` : ''}${ext}`);
    if (!fs.existsSync(p)) return p;
  }
}
/** 글 파일을 읽는다. Windows PowerShell 이 저장한 UTF-16, BOM, cp949 도 받는다. */
function readText(file) {
  const b = fs.readFileSync(file);
  if (b[0] === 0xff && b[1] === 0xfe) return new TextDecoder('utf-16le').decode(b);
  try { return new TextDecoder('utf-8', { fatal: true }).decode(b); } catch { return new TextDecoder('euc-kr').decode(b); }
}
function split(args, valued) {
  const files = [], flags = [];
  for (let i = 0; i < args.length; i++) {
    if (!args[i].startsWith('-')) files.push(args[i]);
    else if (args[i] === '-o' || args[i] === '--output') files.push(args[++i]);
    else { flags.push(args[i]); if (valued.includes(args[i])) flags.push(args[++i]); }
  }
  return { files, flags };
}

function cmdNew(args) {
  const { files, flags } = split(args, ['--template', '-t', '--title', '--creator', '--header', '--theme', '--accent', '--light', '--font']);
  const src = input(files[0], ['.md', '.txt']);
  const dst = output(files[1], src.replace(/\.[^.]+$/, '.hwpx'));
  const script = flags.includes('--template') || flags.includes('-t') ? 'md2hwpx.py' : 'md2hwpx_design.py';
  const text = readText(src);
  let md = src;
  if (!fs.readFileSync(src).equals(Buffer.from(text))) {
    md = output(null, `${src}.utf8.md`);   // 그림의 상대 경로가 유지되게 원고 옆에 둔다
    fs.writeFileSync(md, text);
  }
  try { must(script, [md, '-o', dst, ...flags]); } finally { if (md !== src) fs.unlinkSync(md); }
  must('validate.py', [dst]);
  say(`만들었다: ${dst}\n다음: ${SELF} edit "${dst}"   (사용자에게 에디터로 보여 준다)`);
}

function cmdRead(args) {
  const { files, flags } = split(args, ['--format', '-f']);
  let src = input(files[0], ['.hwpx', '.hwp']);
  let tmp = null;
  try {
    if (/\.hwp$/i.test(src)) {   // 원본 옆에 변환본을 남기지 않는다
      tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'hwpx-read-'));
      fs.copyFileSync(src, path.join(tmp, 'in.hwp'));
      must('hwp_to_hwpx_hancom.py', [path.join(tmp, 'in.hwp')]);
      src = path.join(tmp, 'in.hwpx');
    }
    process.stdout.write(must('text_extract.py', [src, '--include-tables', ...flags]));
  } finally {
    if (tmp) { for (const f of fs.readdirSync(tmp)) fs.unlinkSync(path.join(tmp, f)); fs.rmdirSync(tmp); }
  }
}

function cmdCheck(args) {
  const doc = input(args[0], ['.hwpx']);
  const a = py('validate.py', [doc]).status;
  const b = py('verify_hwpx.py', ['--result', doc]).status;
  if (a !== 0 || b !== 0) die('검사에서 문제가 나왔다(위 내용)');
  say('검사 통과');
}

function cmdFill(args) {
  const { files, flags } = split(args, ['--table']);
  const doc = input(files[0], ['.hwpx']);
  const gate = `${doc}.gate.json`;
  if (flags.includes('--approve')) {
    process.stdout.write(must('form_gate.py', ['approve', doc, '--note', '사용자 확인']));
    say(`다음: 값 파일을 채운 뒤 ${SELF} fill "${doc}" <값.json>`);
    return;
  }
  if (!files[1]) {
    if (fs.existsSync(gate)) die(`이미 템플릿이다. 사용자가 확인했으면 --approve, 승인했으면 값 파일을 준다: ${doc}`);
    const tpl = output(null, doc.replace(/\.hwpx$/i, '_템플릿.hwpx'));
    let made;
    try { made = must('form_gate.py', ['make', doc, tpl, ...(flags.includes('--table') ? [] : ['--table', 'all']), ...flags]); } catch (e) {
      if (fs.existsSync(tpl)) fs.unlinkSync(tpl);   // 자리를 하나도 못 찾은 템플릿은 남기지 않는다
      throw e;
    }
    const { placeholders } = JSON.parse(fs.readFileSync(`${tpl}.gate.json`, 'utf8'));
    const values = output(null, tpl.replace(/_템플릿(_\d+)?\.hwpx$/, '_값$1.json'));
    fs.writeFileSync(values, JSON.stringify(Object.fromEntries(placeholders.map((k) => [k, ''])), null, 2));
    say(made.split('\n').slice(0, 2).join('\n'));
    say(`값 파일: ${values}\n미리보기:\n${must('form_gate.py', ['preview', tpl]).trim()}`);
    say(`\n여기서 멈춘다. 미리보기를 사용자에게 보여 주고 채울 자리가 맞는지 묻는다.\n사용자가 좋다고 하면: ${SELF} fill "${tpl}" --approve`);
    return;
  }
  const valuesFile = input(files[1], ['.json']);
  let values;
  try { values = JSON.parse(readText(valuesFile)); } catch (e) { die(`값 파일이 올바른 JSON 이 아니다: ${e.message}`); }
  if (!fs.existsSync(gate)) die(`템플릿이 아니다. 먼저 실행: ${SELF} fill "${doc}"`);
  const { placeholders, approved } = JSON.parse(fs.readFileSync(gate, 'utf8'));
  if (!approved) die(`아직 사용자 확인 전이다. 미리보기를 사용자에게 보여 주고, 좋다고 하면 실행: ${SELF} fill "${doc}" --approve`);
  const unknown = Object.keys(values).filter((k) => !placeholders.includes(k));
  if (unknown.length) die(`템플릿에 없는 이름: ${unknown.join(', ')}\n쓸 수 있는 이름: ${placeholders.join(', ')}`);
  const missing = placeholders.filter((k) => !(k in values));
  if (missing.length) die(`값이 빠졌다(비울 칸은 "" 로 적는다): ${missing.join(', ')}`);
  const dst = output(files[2], doc.replace(/(_템플릿)?(_\d+)?\.hwpx$/i, '_완성.hwpx'));
  // zip_replace_all 은 값을 XML 에 그대로 넣는다
  const xml = (v) => String(v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\r?\n/g, '<hp:lineBreak/>');
  must('zip_replace_all.py', [doc, dst, '--auto-fix-ns', '--replace', ...Object.entries(values).map(([k, v]) => `${k}=${xml(v)}`)]);
  must('validate.py', [dst]);
  say(`채웠다: ${dst}\n다음: ${SELF} edit "${dst}"   (사용자에게 에디터로 보여 준다)`);
}

function cmdEdit(args) {
  const isFile = args[0] && /\.(hwpx|hwp|md)$/i.test(args[0]);
  if (isFile) input(args[0], ['.hwpx', '.hwp', '.md']);
  const r = spawnSync(process.execPath, [path.join(HERE, 'editor', 'cli.mjs'), ...(isFile ? ['start'] : []), ...args], { env, stdio: 'inherit' });
  process.exitCode = r.status ?? 1;
}

function cmdPy(args) {
  if (!args[0]) die(HELP);
  // 이름만 주면 scripts/ 의 도구가 먼저다(작업 폴더에 같은 이름의 파일이 있어도)
  const own = path.join(SCRIPTS, path.basename(args[0]));
  const script = fs.existsSync(own) && path.basename(args[0]) === args[0] ? own : path.resolve(args[0]);
  if (!fs.existsSync(script)) die(`스크립트가 없다: ${args[0]}`);
  const r = spawnSync(pythonPath(), [script, ...args.slice(1)], { env, stdio: 'inherit' });
  process.exitCode = r.status ?? 1;
}

function cmdInstall() {
  process.exitCode = spawnSync(process.execPath, [path.join(HERE, 'install.mjs')], { stdio: 'inherit' }).status ?? 1;
}

/**
 * 처음 쓸 때 스스로 설치한다. Codex 의 설치 스킬은 파일만 복사하고 끝나 install.mjs 를 돌리지 않는다.
 * 설치 출력은 stderr 로 보내 read 의 결과와 섞이지 않게 한다.
 */
function installIfNeeded(command) {
  const python = recordedPython() || hasModules(pythonPath(), ['lxml', 'PIL', 'hwpx']);
  const editor = command !== 'edit' || fs.existsSync(path.join(HERE, 'editor', 'studio-dist', 'index.html'));
  if (python && editor) return;
  process.stderr.write('처음 한 번 설치한다(1~2분). 끝나면 요청한 명령을 이어서 한다.\n');
  const r = spawnSync(process.execPath, [path.join(HERE, 'install.mjs')], { stdio: ['ignore', 2, 2] });
  if (r.status !== 0) die('설치하지 못해 명령을 실행하지 않았다(위의 「다음에 할 일」을 먼저 한다)');
  if (command === 'edit' && !fs.existsSync(path.join(HERE, 'editor', 'studio-dist', 'index.html'))) die('에디터를 받지 못했다(위의 「참고」를 본다)');
}

const [name, ...rest] = process.argv.slice(2);
const cmd = { install: cmdInstall, new: cmdNew, read: cmdRead, check: cmdCheck, fill: cmdFill, edit: cmdEdit, py: cmdPy }[name];
try {
  if (!cmd) {
    say(HELP);
    if (name && !/^(-h|--help|help)$/.test(name)) die(`모르는 명령: ${name}`);
  } else {
    if (name !== 'install') installIfNeeded(name);
    cmd(rest);
  }
} catch (e) {
  if (!(e instanceof Stop)) throw e;
  process.stderr.write(`실패: ${e.message}\n`);
  process.exitCode = 1;
}
