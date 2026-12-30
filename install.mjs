#!/usr/bin/env node
/**
 * 스킬 설치를 한 번에 끝낸다. 여러 번 돌려도 된다.
 *
 *   node install.mjs
 *
 * 파이썬 찾기(없으면 전용으로 받는다) → 파이썬 꾸러미(없을 때만 전용 가상 환경 ~/.cache/hwpx-skill/venv) → 에디터 받기 → 시험 문서 만들기.
 * 끝줄은 언제나 「설치 완료」 아니면 「설치 실패」와 다음에 할 일이다.
 */
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { CACHE, PYTHON_FILE, SELF, findPython, hasModules, hasWebView2, inSandbox, recordedPython } from './python.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REQUIRED = ['lxml', 'PIL', 'hwpx'];
const notes = [];

const step = (s) => console.log(`\n[${s}]`);
// Codex 같은 샌드박스는 작업 폴더 밖과 .agents, .codex 아래 쓰기를 막는다. 네트워크 탓으로 읽히지 않게 가른다
const DENIED = /EPERM|EACCES|PermissionError|WinError 5|Access is denied|액세스가 거부/;
const APPROVE = '샌드박스가 막은 것이다. 포기하지 말고 같은 명령을 권한 승인을 받아(escalated permissions) 샌드박스 밖에서 다시 실행한다';
const SANDBOX = inSandbox();
process.on('uncaughtException', (e) => fail(e.message, '오류를 https://github.com/imsebeom/hwpx/issues 에 올린다'));
function fail(what, next) {
  if (SANDBOX || DENIED.test(what)) next = APPROVE;
  console.log(`\n설치 실패: ${what}\n다음에 할 일: ${next}\n그다음 다시 실행: ${SELF} install`);
  process.exit(1);
}
const run = (cmd, args, opts = {}) => spawnSync(cmd, args, { cwd: HERE, encoding: 'utf8', windowsHide: true, env: { ...process.env, PYTHONUTF8: '1' }, ...opts });
const tail = (r) => ((r.stderr || '') + (r.stdout || '') + (r.error?.message || '')).trim().split('\n').slice(-6).join('\n');

/**
 * 앱 창이 쓰는 WebView2 런타임을 Microsoft 설치 파일로 넣는다(관리자 권한이 없으면 사용자용으로 깔린다).
 * 설치 파일은 늘 최신판으로 바뀌어 해시를 고정할 수 없으므로 Microsoft 서명을 확인한다. 실패해도 에디터는 브라우저로 열린다.
 */
async function installWebView2() {
  console.log('에디터 창에 필요한 WebView2 런타임을 설치한다');
  const work = fs.mkdtempSync(path.join(os.tmpdir(), 'hwpx-webview2-'));
  const exe = path.join(work, 'MicrosoftEdgeWebview2Setup.exe');
  try {
    const res = await fetch('https://go.microsoft.com/fwlink/p/?LinkId=2124703');
    if (!res.ok) return false;
    fs.writeFileSync(exe, Buffer.from(await res.arrayBuffer()));
    const sign = run('powershell', ['-NoProfile', '-Command', '$s = Get-AuthenticodeSignature -LiteralPath $env:HWPX_SETUP; "$($s.Status) $($s.SignerCertificate.Subject)"'], { env: { ...process.env, HWPX_SETUP: exe } });
    if (!/^Valid .*O=Microsoft Corporation/.test(sign.stdout?.trim() ?? '')) return false;
    run(exe, ['/silent', '/install'], { timeout: 300_000 });
    return hasWebView2();
  } catch { return false; } finally {
    try { fs.unlinkSync(exe); } catch { /* 받지 못했다 */ }
    try { fs.rmdirSync(work); } catch { /* 설치 파일이 아직 돌고 있다 */ }
  }
}

/**
 * 파이썬이 없는 PC 에 전용 파이썬을 받는다(관리자 권한 없이 사용자 폴더에 푼다).
 * uv 가 쓰는 python-build-standalone 배포본이고 SHA-256 은 그 릴리스에 적힌 값이다.
 */
async function downloadPython() {
  const dir = path.join(CACHE, 'python');
  const exe = path.join(dir, ...(process.platform === 'win32' ? ['python.exe'] : ['bin', 'python3']));
  if (fs.existsSync(exe)) return exe;
  const [tag, version] = ['20261215', '3.13.18'];
  const [triple, sha] = {
    'win32-x64': ['x86_64-pc-windows-msvc', '8eeb270d51cc9cd544cb6c314719f170b251859b61016ec7915494d016ef5932'],
    'win32-arm64': ['x86_64-pc-windows-msvc', '8eeb270d51cc9cd544cb6c314719f170b251859b61016ec7915494d016ef5932'],
    'darwin-arm64': ['aarch64-apple-darwin', 'd48c41b0e03bb060c3a87e18b00e4b1947671fb0286fa6c9066e1637f40c82c8'],
    'darwin-x64': ['x86_64-apple-darwin', 'f42a1c210e73a27dcbecb5bafc0ef6733b5d9f2606c73fc714ecef3e3428cfc0'],
    'linux-x64': ['x86_64-unknown-linux-gnu', 'ff74eb4cbfedf13968cb04545b4626bbcd1c05bf976f7dbaa625cb5143ef44b7'],
    'linux-arm64': ['aarch64-unknown-linux-gnu', '6ba18019c976442543df14609e3c8d32943a85dff417900cea3fc9290a61748d'],
  }[`${process.platform}-${process.arch}`] || [];
  if (!triple) fail(`파이썬 3.10 이상이 없다(${process.platform} ${process.arch} 은 받을 배포본이 없다)`, '파이썬 3.10 이상을 설치한다');
  console.log('쓸 수 있는 파이썬이 없어 전용 파이썬을 받는다(약 25MB)');
  const work = path.join(CACHE, `python.tmp${process.pid}`);
  const url = `https://github.com/astral-sh/python-build-standalone/releases/download/${tag}/cpython-${version}%2B${tag}-${triple}-install_only_stripped.tar.gz`;
  let buf;
  try {
    const res = await fetch(url);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    buf = Buffer.from(await res.arrayBuffer());
  } catch (e) { fail(`파이썬을 받지 못했다: ${e.cause?.message || e.message}`, 'github.com 에 접속되는지 확인한다'); }
  if (createHash('sha256').update(buf).digest('hex') !== sha) fail('받은 파이썬의 SHA-256 이 다르다', '인터넷 연결(학교, 회사 방화벽 포함)을 확인한다');
  fs.mkdirSync(work, { recursive: true });
  fs.writeFileSync(path.join(work, 'python.tgz'), buf);
  const tar = process.platform === 'win32' ? path.join(process.env.SystemRoot || 'C:\\Windows', 'System32', 'tar.exe') : 'tar';
  const r = run(tar, ['-xzf', 'python.tgz'], { cwd: work });   // 이름만 넘겨 한글 경로를 피한다
  if (r.status !== 0) fail(`파이썬을 풀지 못했다\n${tail(r)}`, `${work} 폴더를 지운다`);
  fs.renameSync(path.join(work, 'python'), dir);
  fs.unlinkSync(path.join(work, 'python.tgz'));
  fs.rmdirSync(work);
  return exe;
}

step('1/4 실행 환경');
if (Number(process.versions.node.split('.')[0]) < 22) fail(`Node.js ${process.versions.node} 은 오래됐다(22 이상 필요)`, process.platform === 'win32' ? `node 대신 powershell -ExecutionPolicy Bypass -File "${path.join(HERE, 'hwpx.ps1')}" install 을 실행한다` : `node 대신 sh "${path.join(HERE, 'hwpx.sh')}" install 을 실행한다`);
let py = recordedPython() || findPython() || await downloadPython();
console.log(`Node ${process.versions.node}, 파이썬 ${py}`);

step('2/4 파이썬 꾸러미');
if (hasModules(py, REQUIRED)) console.log('이미 설치돼 있다');
else {
  const venv = path.join(CACHE, 'venv');
  const venvPy = path.join(venv, ...(process.platform === 'win32' ? ['Scripts', 'python.exe'] : ['bin', 'python']));
  if (py !== venvPy) {
    const make = (exe) => run(exe, ['-m', 'venv', '--clear', venv]);
    let r = make(py);
    if (r.status !== 0 && !DENIED.test(tail(r))) r = make(await downloadPython());   // Ubuntu 의 기본 python3 은 venv 가 빠져 있다
    if (r.status !== 0) fail(`가상 환경을 만들지 못했다\n${tail(r)}`, `${venv} 폴더를 지운다`);
    py = venvPy;
  }
  const r = run(py, ['-m', 'pip', 'install', '--disable-pip-version-check', '-r', path.join(HERE, 'requirements.txt')]);
  if (r.status !== 0 || !hasModules(py, REQUIRED)) fail(`파이썬 꾸러미를 받지 못했다\n${tail(r)}`, '인터넷 연결(학교, 회사 방화벽 포함)을 확인한다');
  console.log(`설치했다: ${venv}`);
}
fs.mkdirSync(CACHE, { recursive: true });
fs.writeFileSync(PYTHON_FILE, py);
// 에디터 앱 창. 없어도 에디터는 브라우저로 열린다
if (!hasModules(py, ['webview']) && py.startsWith(CACHE)) run(py, ['-m', 'pip', 'install', '--disable-pip-version-check', 'pywebview']);
if (!hasModules(py, ['webview'])) notes.push('에디터는 앱 창 대신 브라우저로 열린다(pywebview 없음)');
else if (!hasWebView2() && !(await installWebView2())) notes.push('에디터는 앱 창 대신 브라우저로 열린다(WebView2 런타임을 설치하지 못했다)');

step('3/4 에디터');
const setup = run(process.execPath, [path.join(HERE, 'editor', 'setup.mjs')]);
if (setup.status === 0) console.log(setup.stdout.trim().split('\n').at(-1));
else {   // 에디터가 없어도 만들기, 읽기, 채우기는 된다
  const why = tail(setup);
  console.log(`받지 못했다: ${why.split('\n').at(-1)}`);
  notes.push(`에디터(edit 명령)는 아직 쓸 수 없다. ${SANDBOX || DENIED.test(why + setup.stdout) ? APPROVE : 'github.com 에 접속되는지 확인하고 다시 실행한다'}: ${SELF} install`);
}

step('4/4 시험 문서');
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'hwpx-install-'));
const md = path.join(dir, '설치 시험.md');
const doc = path.join(dir, '설치 시험.hwpx');
fs.writeFileSync(md, '# 설치 시험 — 한글 ①\n\n## 안내\n\n본문 ✅\n\n| 구분 | 내용 |\n|---|---|\n| 가 | 나 |\n');
const cli = path.join(HERE, 'hwpx.mjs');
const made = run(process.execPath, [cli, 'new', md, doc]);
const read = made.status === 0 ? run(process.execPath, [cli, 'read', doc]) : made;
// PDF 엔진은 처음 쓸 때 받으므로 여기서 받아 둔다
const pdf = made.status === 0 ? run(process.execPath, [cli, 'py', 'rhwp_convert.py', 'pdf', doc, path.join(dir, 'out.pdf')]) : made;
for (const f of fs.readdirSync(dir)) fs.unlinkSync(path.join(dir, f));
fs.rmdirSync(dir);
if (made.status !== 0 || !read.stdout?.includes('본문 ✅')) fail(`시험 문서를 만들지 못했다\n${tail(read)}`, '위 오류를 https://github.com/imsebeom/hwpx/issues 에 올린다');
if (pdf.status !== 0) notes.push(`PDF 미리보기는 아직 안 된다: ${tail(pdf).split('\n').at(-1)}`);
console.log('만들기, 읽기 정상');

const inSkills = /[\\/]\.(claude|codex|agents)[\\/]skills[\\/]/.test(HERE + path.sep);
if (!inSkills) notes.push('이 폴더는 스킬 폴더가 아니라 AI 가 자동으로 찾지 못한다. Claude Code 는 ~/.claude/skills/hwpx, Codex 는 ~/.codex/skills/hwpx 에 둔다');
for (const n of notes) console.log(`참고: ${n}`);
console.log(`\n설치 완료\n사용법: ${SELF} help`);
