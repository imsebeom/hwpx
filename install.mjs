#!/usr/bin/env node
/**
 * 스킬 설치를 한 번에 끝낸다. 여러 번 돌려도 된다.
 *
 *   node install.mjs
 *
 * 파이썬 찾기 → 파이썬 꾸러미(없을 때만 전용 가상 환경 ~/.cache/hwpx-skill/venv) → 에디터 받기 → 시험 문서 만들기.
 * 끝줄은 언제나 「설치 완료」 아니면 「설치 실패」와 다음에 할 일이다.
 */
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { CACHE, PYTHON_FILE, findPython, hasModules, recordedPython } from './python.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REQUIRED = ['lxml', 'PIL', 'hwpx'];
const notes = [];

const step = (s) => console.log(`\n[${s}]`);
// Codex 같은 샌드박스는 작업 폴더 밖과 .agents, .codex 아래 쓰기를 막는다. 네트워크 탓으로 읽히지 않게 가른다
const DENIED = /EPERM|EACCES|PermissionError|WinError 5|Access is denied|액세스가 거부/;
const APPROVE = '샌드박스가 쓰기를 막았다. 사용자에게 권한 승인을 받아 샌드박스 밖에서 실행한다';
process.on('uncaughtException', (e) => fail(e.message, '오류를 https://github.com/imsebeom/hwpx/issues 에 올린다'));
function fail(what, next) {
  if (DENIED.test(what)) next = APPROVE;
  console.log(`\n설치 실패: ${what}\n다음에 할 일: ${next}\n그다음 다시 실행: node "${path.join(HERE, 'install.mjs')}"`);
  process.exit(1);
}
const run = (cmd, args, opts = {}) => spawnSync(cmd, args, { cwd: HERE, encoding: 'utf8', windowsHide: true, env: { ...process.env, PYTHONUTF8: '1' }, ...opts });
const tail = (r) => ((r.stderr || '') + (r.stdout || '') + (r.error?.message || '')).trim().split('\n').slice(-6).join('\n');

step('1/4 실행 환경');
if (Number(process.versions.node.split('.')[0]) < 22) fail(`Node.js ${process.versions.node} 은 오래됐다(22 이상 필요)`, 'https://nodejs.org 에서 LTS 판을 설치하고 터미널을 새로 연다');
let py = recordedPython() || findPython();
if (!py) {
  fail('파이썬 3.10 이상이 없다', {
    win32: '사용자에게 확인받고 winget install -e --id Python.Python.3.13 을 실행한 뒤 터미널을 새로 연다',
    darwin: '사용자에게 확인받고 brew install python 을 실행한다',
  }[process.platform] || '배포판의 꾸러미 관리자로 python3 과 python3-venv 를 설치한다');
}
console.log(`Node ${process.versions.node}, 파이썬 ${py}`);

step('2/4 파이썬 꾸러미');
if (hasModules(py, REQUIRED)) console.log('이미 설치돼 있다');
else {
  const venv = path.join(CACHE, 'venv');
  const venvPy = path.join(venv, ...(process.platform === 'win32' ? ['Scripts', 'python.exe'] : ['bin', 'python']));
  if (py !== venvPy) {
    const r = run(py, ['-m', 'venv', venv]);
    if (r.status !== 0) fail(`가상 환경을 만들지 못했다\n${tail(r)}`, process.platform === 'linux' ? 'python3-venv 꾸러미를 설치한다' : `${venv} 폴더를 지운다`);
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

step('3/4 에디터');
const setup = run(process.execPath, [path.join(HERE, 'editor', 'setup.mjs')]);
if (setup.status === 0) console.log(setup.stdout.trim().split('\n').at(-1));
else {   // 에디터가 없어도 만들기, 읽기, 채우기는 된다
  const why = tail(setup);
  console.log(`받지 못했다: ${why.split('\n').at(-1)}`);
  notes.push(`에디터(edit 명령)는 아직 쓸 수 없다. ${DENIED.test(why + setup.stdout) ? APPROVE : 'github.com 에 접속되는지 확인하고 다시 실행한다'}: node "${path.join(HERE, 'install.mjs')}"`);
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
console.log(`\n설치 완료\n사용법: node "${cli}" help`);
