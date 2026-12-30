#!/usr/bin/env node
/**
 * hwpx 에디터 브리지 서버. 의존성 없음(Node 18+).
 *
 *   터미널 Claude ──(cli.mjs, HTTP)──▶ 이 서버 ◀──(long-poll)── 브라우저 호스트 페이지 ─▶ rhwp-studio iframe
 *
 * - /studio/  : setup.mjs 가 빌드한 rhwp-studio (claude 플러그인 포함)
 * - /sdk/     : @rhwp/editor SDK
 * - /         : 호스트 페이지(host/)
 * - /api/cmd  : CLI 가 명령을 넣고 브라우저의 결과를 기다린다
 * - /api/poll, /api/result : 브라우저가 명령을 받아 가고 결과를 돌려준다
 * - /api/snapshot : 브라우저가 문서가 바뀔 때마다 hwpx 와 본문 텍스트를 올린다
 *
 * 작업 공간(STATE_DIR): latest.hwpx(항상 최신), changes.jsonl(수정 내역), session.json
 */
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { fileURLToPath } from 'node:url';
import { readZip, stripDummyLinesegs, fixHfFields } from './hwpx-zip.mjs';
import { rhwpLayout, engineModule, engineId } from './rhwp_layout.mjs';
import { docFontMetrics, fontMetricsForNames, systemFontFamilies } from './font-metrics.mjs';
import { makeProxy, restoreImages, PROXY_MIN_BYTES } from './image-proxy.mjs';
import { formatLog, formatOp, coalesceOps } from './log-format.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const PORT = Number(process.env.HWPX_EDITOR_PORT || 7780);
export const STATE_DIR = process.env.HWPX_EDITOR_STATE || path.join(os.homedir(), '.claude', 'cache', 'hwpx-editor');
fs.mkdirSync(STATE_DIR, { recursive: true });

const STATIC = [
  ['/studio/', path.join(HERE, 'studio-dist')],
  ['/sdk/', path.join(HERE, 'sdk')],
  ['/', path.join(HERE, 'host')],
];
const MIME = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8', '.json': 'application/json', '.wasm': 'application/wasm', '.svg': 'image/svg+xml',
  '.png': 'image/png', '.ico': 'image/x-icon', '.woff2': 'font/woff2', '.woff': 'font/woff', '.ttf': 'font/ttf',
  '.webmanifest': 'application/manifest+json', '.hwp': 'application/octet-stream', '.hwpx': 'application/octet-stream',
};

// ── 명령 큐 ───────────────────────────────────────────────
let nextId = 1;
const queue = [];              // 브라우저가 아직 안 가져간 명령
const waiting = new Map();     // id → { resolve, timer }  (CLI 가 결과를 기다리는 중)
let pollers = [];              // 대기 중인 브라우저 long-poll 응답
let lastPollAt = 0;
let lastPageAt = 0;   // 화면의 host.js 가 돌기 시작한 때(첫 요청 /api/session). 빈 창인지 cli 가 가른다
// 서버가 뜰 때마다 새 번호. 옛 서버에서 문서를 연 브라우저 탭이 같은 포트의 새 서버에 다시 붙어 명령을 나눠 받지 못하게 한다(2026-10-30)
const SERVER_SID = `${process.pid}-${Date.now()}`;
let lastAppPollAt = 0;   // 앱 창(app.py, ?client=app)이 마지막으로 명령을 받으러 온 때

function dispatch() {
  while (queue.length && pollers.length) {
    const res = pollers.shift();
    sendJson(res, 200, queue.shift());
  }
}

function enqueue(cmd, timeoutMs) {
  const id = nextId++;
  return new Promise((resolve) => {
    const timer = setTimeout(() => {
      waiting.delete(id);
      const i = queue.findIndex((c) => c.id === id);
      if (i >= 0) queue.splice(i, 1);
      resolve({ ok: false, error: `브라우저 응답 없음(${timeoutMs}ms). 에디터 탭이 열려 있는지 확인` });
    }, timeoutMs);
    waiting.set(id, { resolve, timer });
    queue.push({ id, ...cmd });
    dispatch();
  });
}

// ── 스냅샷과 수정 내역 ──────────────────────────────────
const LATEST = path.join(STATE_DIR, 'latest.hwpx');
const LATEST_TXT = path.join(STATE_DIR, 'latest.txt');
const LATEST_MODEL = path.join(STATE_DIR, 'latest.model.json');
const CHANGES = path.join(STATE_DIR, 'changes.jsonl');
const OPS = path.join(STATE_DIR, 'ops.jsonl');   // 실시간 편집 기록(plugin/edit-log.ts). 편집 하나가 한 줄
const SESSION = path.join(STATE_DIR, 'session.json');

/**
 * 작업 기록(editor-log.jsonl). changes.jsonl 은 start 때마다 비우는 「읽지 않은 편집」 큐이고,
 * 이것은 비우지 않고 쌓는 기록이다 — 세션 시작, 문서 열기(줄 배치 경로), 편집, 저장(화면 저장 포함), 종료, 오류.
 */
const LOG = path.join(STATE_DIR, 'editor-log.jsonl');
/** 값을 JSON 글로 바꿔 n 자로 자른다. */
function clip(v, n) {
  if (v == null) return undefined;
  const s = typeof v === 'string' ? v : JSON.stringify(v);
  return s.length > n ? `${s.slice(0, n)}…(${s.length}자)` : s;
}

/** run 배치를 한 op 한 줄로 줄인다(그림 base64 는 뺀다). 최대 30개. */
function summarizeOps(ops) {
  if (!Array.isArray(ops)) return undefined;
  const one = (op) => {
    if (op?.tool) return `${op.tool} ${clip(op.args ?? {}, 200)}`;
    if (op?.doc) return `doc.${op.doc}(${clip(op.a ?? [], 200).replace(/^\[|\]$/g, '')})`;
    if (op?.m) return `m.${op.m}(${clip(op.a ?? [], 200).replace(/^\[|\]$/g, '')})`;
    if (op?.run) return `run ${op.run}`;
    if (op?.image) { const { base64, ...rest } = op.image; return `image ${clip(rest, 200)} (${Math.round((base64?.length ?? 0) * 0.75 / 1024)}KB)`; }
    return clip(op, 200);
  };
  return ops.length > 30 ? [...ops.slice(0, 30).map(one), `…외 ${ops.length - 30}개`] : ops.map(one);
}

export function logEvent(ev, data = {}) {
  try {
    const s = readSession();
    fs.appendFileSync(LOG, JSON.stringify({ ts: new Date().toISOString(), ev, doc: s.source ? path.basename(s.source) : null, ...data }) + '\n');
  } catch { /* 기록 실패가 편집을 막지 않는다 */ }
}

/**
 * 에디터에 보낼 문서 바이트. 스킬 파이프라인 산출물(더미 줄 배치)이면 더미를 걷고 rhwp 로 잰 표 높이를
 * 적은 판(rhwp_layout.mjs)을 보낸다. 실패하면 더미만 걷어낸다(표가 겹칠 수 있다).
 * 원본 파일은 어느 경우에도 건드리지 않는다. 한글(한컴오피스)은 쓰지 않는다(2026-10-02).
 */
/** 줄 배치(linesegarray)가 없는 문단이 있고 글자처럼 취급하는 표가 있는가. */
function lacksLinesegsWithTacTable(buf) {
  const entries = readZip(buf, (n) => /^Contents\/section\d+\.xml$/.test(n)) || [];
  for (const e of entries) {
    const xml = e.data.toString('utf8');
    const paras = (xml.match(/<hp:p\b/g) || []).length;
    const segs = (xml.match(/<hp:linesegarray\b/g) || []).length;
    if (segs < paras && /<hp:tbl\b[^>]*>\s*<hp:sz\b[^>]*\/>\s*<hp:pos\b[^>]*treatAsChar="1"/.test(xml)) return true;
  }
  return false;
}

async function editorBytes(src) {
  const raw = fs.readFileSync(src);
  // engine: 이 창이 쓰는 WASM 지문(옛 창과 새 빌드 창을 가린다)
  const engine = engineId();
  if (!/\.hwpx$/i.test(src)) { logEvent('load', { layout: 'raw', engine }); return raw; }
  const stripped = stripDummyLinesegs(raw);
  // 더미가 없어도 줄 배치가 빠진 문단과 글자처럼 취급하는 표가 함께 있으면 같은 결함(rhwp#7419)에 걸린다 —
  // 양식 수정 도구(hwpx_modifier, hwpx_form_filler)는 고친 칸의 줄 배치를 지우고, 줄 배치 없이 저장하는 생성기도 있다.
  if (!stripped.removed && !lacksLinesegsWithTacTable(raw)) { logEvent('load', { layout: 'stored', engine }); return raw; }
  // rhwp 로 표 높이를 잰다(rhwp_layout.mjs). 안 되면 더미만 걷는다. 바뀐 표 높이(표 이름, 크기, 전후)를 남긴다
  try {
    const r = await rhwpLayout(raw);
    logEvent('load', { layout: 'rhwp', engine, dummy: stripped.removed, tables: r.tables, heights: r.changes.slice(0, 60) });
    return r.buf;
  } catch (e) {
    logEvent('load', { layout: 'strip', engine, dummy: stripped.removed, error: `rhwp 보정 실패: ${e?.message ?? e}` });
    return stripped.buf;
  }
}

function readSession() {
  try { return JSON.parse(fs.readFileSync(SESSION, 'utf8')); } catch { return {}; }
}
function writeSession(patch) {
  const s = { ...readSession(), ...patch };
  fs.writeFileSync(SESSION, JSON.stringify(s, null, 2));
  return s;
}

/** 줄 단위 diff. 앞뒤 공통 부분을 걷어 내고 가운데만 LCS 로 맞춘다. */
export function lineDiff(a, b) {
  return seqDiff(a.split('\n'), b.split('\n'));
}

/**
 * 글 모델(플러그인 model(): 본문 문단 글, 셀 문단 글, 표 모양) 두 개의 차이를 좌표로.
 * 반환: [{ op: '~'|'+'|'-', ref: 'p12'|'T1r0c1', before?, after? }] — 구역이 여럿이면 null(줄 diff 로)
 */
export function modelDiff(a, b) {
  if (!a || !b || a.sections !== 1 || b.sections !== 1) return null;
  const out = [];
  // 지운 문단과 넣은 문단 가운데 글이 비슷한 것끼리(순서대로) "바뀜"으로 묶는다. 좌표는 새 문서 기준.
  const raw = seqDiff(a.paras, b.paras);
  const dels = raw.filter((d) => d.op === '-'), adds = raw.filter((d) => d.op === '+');
  const used = new Set();
  let from = 0;
  for (const del of dels) {
    const k = adds.findIndex((add, j) => j >= from && !used.has(j) && similar(del.text, add.text) >= 0.3);
    if (k < 0) { out.push({ op: '-', ref: `p${del.line - 1}`, before: del.text }); continue; }
    used.add(k);
    from = k + 1;
    out.push({ op: '~', ref: `p${adds[k].line - 1}`, before: del.text, after: adds[k].text });
  }
  adds.forEach((add, j) => { if (!used.has(j)) out.push({ op: '+', ref: `p${add.line - 1}`, after: add.text }); });
  const cellRef = (k) => (k.endsWith('#0') ? k.slice(0, -2) : k);
  for (const k of new Set([...Object.keys(a.cells), ...Object.keys(b.cells)])) {
    if (a.cells[k] === b.cells[k]) continue;
    if (!(k in a.cells)) out.push({ op: '+', ref: cellRef(k), after: b.cells[k] });
    else if (!(k in b.cells)) out.push({ op: '-', ref: cellRef(k), before: a.cells[k] });
    else out.push({ op: '~', ref: cellRef(k), before: a.cells[k], after: b.cells[k] });
  }
  if (a.shape.replace(/@\d+\.\d+/g, '') !== b.shape.replace(/@\d+\.\d+/g, '')) out.push({ op: '!', ref: '표', after: '표 모양(행, 열, 병합)이 바뀌었다' });
  return out;
}

/** 두 글의 2글자 묶음 겹침(Dice 계수, 0~1). */
function similar(x, y) {
  if (x === y) return 1;
  const grams = (s) => { const m = new Map(); for (let i = 0; i < s.length - 1; i++) { const g = s.slice(i, i + 2); m.set(g, (m.get(g) || 0) + 1); } return m; };
  const gx = grams(x), gy = grams(y);
  let both = 0, total = 0;
  for (const [g, c] of gx) { both += Math.min(c, gy.get(g) || 0); total += c; }
  for (const c of gy.values()) total += c;
  return total ? (2 * both) / total : 0;
}

function seqDiff(A, B) {
  let p = 0;
  while (p < A.length && p < B.length && A[p] === B[p]) p++;
  let s = 0;
  while (s < A.length - p && s < B.length - p && A[A.length - 1 - s] === B[B.length - 1 - s]) s++;
  const a2 = A.slice(p, A.length - s), b2 = B.slice(p, B.length - s);
  const n = a2.length, m = b2.length;
  const out = [];
  if (n * m > 4_000_000) {       // 너무 크면 통째 교체로 본다
    a2.forEach((t, i) => out.push({ op: '-', line: p + i + 1, text: t }));
    b2.forEach((t, j) => out.push({ op: '+', line: p + j + 1, text: t }));
    return out;
  }
  const L = Array.from({ length: n + 1 }, () => new Uint32Array(m + 1));
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--)
    L[i][j] = a2[i] === b2[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
  let i = 0, j = 0;
  while (i < n || j < m) {
    if (i < n && j < m && a2[i] === b2[j]) { i++; j++; }
    else if (j < m && (i === n || L[i][j + 1] >= L[i + 1][j])) { out.push({ op: '+', line: p + j + 1, text: b2[j] }); j++; }
    else { out.push({ op: '-', line: p + i + 1, text: a2[i] }); i++; }
  }
  return out;
}

function saveSnapshot(body) {
  // 사용자 편집은 글과 위치만 온다(host.js snapshot). latest.hwpx 는 입력이 멎은 뒤 /api/latest 로 따로 온다
  const bytes = body.hwpxBase64 ? Buffer.from(body.hwpxBase64, 'base64') : null;
  if (bytes) {
    const tmp = LATEST + '.tmp';
    fs.writeFileSync(tmp, bytes);
    fs.renameSync(tmp, LATEST);
  }
  const text = String(body.text ?? '').replace(/\r\n/g, '\n');
  let prev = '';
  try { prev = fs.readFileSync(LATEST_TXT, 'utf8'); } catch { /* 첫 스냅샷 */ }
  fs.writeFileSync(LATEST_TXT, text);
  let prevModel = null;
  try { prevModel = JSON.parse(fs.readFileSync(LATEST_MODEL, 'utf8')); } catch { /* 첫 스냅샷 */ }
  if (body.model) fs.writeFileSync(LATEST_MODEL, JSON.stringify(body.model));
  const entry = {
    ts: new Date().toISOString(),
    source: body.source,           // user | claude | open
    changeSeq: body.changeSeq,
    cursor: body.cursor ?? null,
  };
  if (body.source === 'open') {
    entry.note = '문서 열림';
  } else {
    // 좌표 diff(p12, T1r0c1). 구역이 여럿이거나 모델이 없으면 줄 diff.
    const md = modelDiff(prevModel, body.model);
    entry.diff = md ?? lineDiff(prev, text);
    if (md) entry.coords = true;
    if (!entry.diff.length) entry.formatOnly = true;   // 글자는 그대로, 서식이나 개체만 바뀜
  }
  fs.appendFileSync(CHANGES, JSON.stringify(entry) + '\n');
  if (body.source === 'open') logEvent('open', { bytes: bytes.length });
  else {
    logEvent('edit', {
      by: body.source,
      refs: entry.formatOnly ? [] : entry.diff.slice(0, 12).map((d) => d.ref ?? `줄${d.line}`),
      count: entry.diff.length,
      formatOnly: Boolean(entry.formatOnly),
      at: entry.cursor?.cell?.ref ?? (entry.cursor ? `p${entry.cursor.para}` : null),
    });
  }
  writeSession({ lastSnapshotAt: entry.ts, changeSeq: body.changeSeq, bytes: bytes?.length });
  return entry;
}

// ── HTTP ─────────────────────────────────────────────────
function sendJson(res, status, obj) {
  const data = Buffer.from(JSON.stringify(obj));
  res.writeHead(status, { 'content-type': 'application/json; charset=utf-8', 'content-length': data.length, 'cache-control': 'no-store' });
  res.end(data);
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    req.on('data', (c) => chunks.push(c));
    req.on('end', () => {
      const raw = Buffer.concat(chunks).toString('utf8');
      try { resolve(raw ? JSON.parse(raw) : {}); } catch (e) { reject(e); }
    });
    req.on('error', reject);
  });
}

function serveStatic(req, res, urlPath) {
  for (const [prefix, dir] of STATIC) {
    if (!urlPath.startsWith(prefix)) continue;
    let rel = decodeURIComponent(urlPath.slice(prefix.length)) || 'index.html';
    if (rel.endsWith('/')) rel += 'index.html';
    const file = path.normalize(path.join(dir, rel));
    if (!file.startsWith(dir)) break;
    if (fs.existsSync(file) && fs.statSync(file).isFile()) {
      res.writeHead(200, { 'content-type': MIME[path.extname(file).toLowerCase()] || 'application/octet-stream', 'cache-control': 'no-cache' });
      fs.createReadStream(file).pipe(res);
      return;
    }
    break;
  }
  res.writeHead(404, { 'content-type': 'text/plain; charset=utf-8' });
  res.end('not found');
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, `http://${req.headers.host}`);
  const p = url.pathname;
  // 다른 웹사이트가 이 로컬 서버를 부르지 못하게 한다(CSRF, DNS 리바인딩). 스튜디오, 호스트는 같은 출처이고 CLI 는 Origin 이 없다
  const hostOk = /^(localhost|127\.0\.0\.1)(:\d+)?$/.test(req.headers.host ?? '');
  let originOk = true;
  if (req.headers.origin) {
    try { originOk = new URL(req.headers.origin).host === req.headers.host; } catch { originOk = false; }
  }
  // <img> 같은 GET 은 Origin 이 없다. 브라우저가 붙이는 Sec-Fetch-Site 로 /api/ 의 교차 사이트 요청을 막는다(CLI 는 이 머리가 없다)
  const fetchSite = req.headers['sec-fetch-site'];
  const siteOk = !p.startsWith('/api/') || !fetchSite || fetchSite === 'same-origin' || fetchSite === 'none';
  if (!hostOk || !originOk || !siteOk) return sendJson(res, 403, { ok: false, error: '허용되지 않은 출처' });
  try {
    if (p === '/api/log' && req.method === 'POST') {   // 호스트 페이지(화면 저장, 오류)와 CLI(start, save)가 남기는 기록
      const { ev, ...data } = await readBody(req);
      logEvent(String(ev || 'note'), data);
      return sendJson(res, 200, { ok: true });
    }
    if (p === '/api/logview') {   // 에디터 「로그」 패널: Claude 가 `changes`, `log` 로 읽는 것과 같은 줄
      const readJsonl = (f) => { try { return fs.readFileSync(f, 'utf8').split('\n').filter(Boolean).map((l) => JSON.parse(l)); } catch { return []; } };
      const limit = Math.min(2000, Number(url.searchParams.get('limit')) || 500);
      const ops = coalesceOps(readJsonl(OPS)).slice(-limit)
        .map((o) => ({ t: o.t, src: o.src, act: o.act, text: formatOp(o) }));
      const work = readJsonl(LOG).slice(-limit).map((e) => ({ t: Date.parse(e.ts), ev: e.ev, text: formatLog(e) }));
      return sendJson(res, 200, { ok: true, doc: readSession().source ?? null, ops, work });
    }
    if (p === '/api/ops' && req.method === 'POST') {   // 스튜디오 플러그인이 편집마다 보내는 기록
      const { ops } = await readBody(req);
      if (Array.isArray(ops) && ops.length) fs.appendFileSync(OPS, ops.map((o) => JSON.stringify(o)).join('\n') + '\n');
      return sendJson(res, 200, { ok: true });
    }
    if (p === '/api/system-fonts') {   // 글꼴 목록에 넣을 이 PC 의 설치 글꼴(브라우저 글꼴 접근 권한 없이)
      try {
        return sendJson(res, 200, { ok: true, fonts: systemFontFamilies() });
      } catch (e) {
        return sendJson(res, 200, { ok: false, error: String(e?.message || e), fonts: [] });
      }
    }
    if (p === '/api/font-metrics') {   // 편집 중 새로 고른 글꼴의 폭 표(문서 열기와 같은 규칙). 줄 나눔이 그 글꼴 폭을 쓰게 한다
      const names = url.searchParams.getAll('name').filter(Boolean);
      try {
        const fonts = fontMetricsForNames(names, await engineModule());
        if (fonts.read.length) logEvent('fonts', { read: fonts.read, missing: fonts.missing, why: '글꼴 고름' });
        return sendJson(res, 200, { ok: true, ...fonts });
      } catch (e) {
        return sendJson(res, 200, { ok: false, error: String(e?.message || e), metrics: [] });
      }
    }
    if (p === '/api/health') {
      return sendJson(res, 200, { ok: true, pid: process.pid, browser: Date.now() - lastPollAt < 30_000, app: Date.now() - lastAppPollAt < 30_000, pageAt: lastPageAt, session: readSession(), stateDir: STATE_DIR });
    }
    if (p === '/api/cmd' && req.method === 'POST') {
      const body = await readBody(req);
      if (body.type === 'shutdown') {
        // 다른 인스턴스의 앱 창이 닫히며 보낸 종료는 무시한다. 남의 창을 닫았는데 이 서버가 꺼졌다(2026-10-21)
        if (body.inst && body.inst !== path.basename(STATE_DIR)) return sendJson(res, 200, { ok: false, error: '다른 인스턴스의 종료 요청' });
        logEvent('stop');
        sendJson(res, 200, { ok: true });
        setTimeout(() => process.exit(0), 100);
        return;
      }
      const timeoutMs = Number(body.timeoutMs) || 60_000;
      delete body.timeoutMs;
      const result = await enqueue(body, timeoutMs);
      // Claude 의 편집 배치는 명령과 결과를 줄여 남긴다. 종전에는 「claude:run(9)」처럼 개수만 남아 무엇을 했는지 되짚을 수 없었다(2026-10-17)
      if (body.type === 'run') logEvent('run', { ops: summarizeOps(body.ops), ok: Boolean(result?.ok), result: clip(result?.ok ? result.result : result?.error, 400) });
      return sendJson(res, 200, result);
    }
    if (p === '/api/session') { lastPageAt = Date.now(); return sendJson(res, 200, { ok: true, session: SERVER_SID }); }
    if (p === '/api/poll') {
      // 앱 창은 서버를 다시 띄우면 다시 붙는 것이 정상이다(cli start 가 open 을 보낸다). 브라우저 탭만 세션을 가린다
      const sid = url.searchParams.get('sid');
      if (sid && sid !== SERVER_SID && url.searchParams.get('client') !== 'app') return sendJson(res, 200, { id: 0, type: 'stale' });
      lastPollAt = Date.now();
      // 앱 창이 붙어 있으면 브라우저 탭은 물러나게 한다. 두 화면이 명령을 나눠 받으면 편집과 측정이 뒤섞인다(2026-10-21)
      const isApp = url.searchParams.get('client') === 'app';
      // 다른 인스턴스의 앱 창이 포트를 물려받은 이 서버에 붙으면 물러나게 한다(2026-10-21, 협의회 보고서 창이 지도안 서버에 붙었다)
      const inst = url.searchParams.get('inst');
      if (isApp && inst && inst !== path.basename(STATE_DIR)) return sendJson(res, 200, { id: 0, type: 'yield' });
      if (isApp) {
        lastAppPollAt = Date.now();
        for (const r of pollers.filter((x) => !x.isApp)) sendJson(r, 200, { id: 0, type: 'yield' });
        pollers = pollers.filter((x) => x.isApp);
      } else if (Date.now() - lastAppPollAt < 30_000) {
        return sendJson(res, 200, { id: 0, type: 'yield' });
      }
      res.isApp = isApp;
      if (queue.length) return sendJson(res, 200, queue.shift());
      pollers.push(res);
      const t = setTimeout(() => {
        pollers = pollers.filter((r) => r !== res);
        sendJson(res, 200, { id: 0, type: 'noop' });
      }, 25_000);
      res.on('close', () => { clearTimeout(t); pollers = pollers.filter((r) => r !== res); });
      return;
    }
    if (p === '/api/result' && req.method === 'POST') {
      const body = await readBody(req);
      const w = waiting.get(body.id);
      if (w) { clearTimeout(w.timer); waiting.delete(body.id); w.resolve(body); }
      return sendJson(res, 200, { ok: true });
    }
    if (p === '/api/latest' && req.method === 'POST') {   // 워커가 내보낸 latest.hwpx(바이너리 그대로)
      const chunks = [];
      for await (const c of req) chunks.push(c);
      const body = Buffer.concat(chunks);
      if (body[0] !== 0x50 || body[1] !== 0x4b) return sendJson(res, 400, { ok: false, error: 'hwpx 가 아니다' });
      const tmp = LATEST + '.tmp';
      fs.writeFileSync(tmp, body);
      fs.renameSync(tmp, LATEST);
      return sendJson(res, 200, { ok: true });
    }
    if (p === '/api/snapshot' && req.method === 'POST') {
      const entry = saveSnapshot(await readBody(req));
      return sendJson(res, 200, { ok: true, diffLines: entry.diff?.length ?? 0 });
    }
    if (p === '/api/save-source' && req.method === 'POST') {   // 화면 저장(Ctrl+S, 저장 단추): 연결된 원본에 쓴다
      const s = readSession();
      if (!s.source || !/\.hwpx$/i.test(s.source)) return sendJson(res, 400, { ok: false, error: '연결된 hwpx 가 없다' });
      const { base64, hfMarkers, sid } = await readBody(req);
      if (sid && sid !== SERVER_SID) return sendJson(res, 409, { ok: false, error: '이 창은 끝난 에디터 세션이라 원본에 저장하지 않는다' });
      const fix = fixHfFields(Buffer.from(base64, 'base64'), hfMarkers ?? []);
      const img = s.proxyMap ? restoreImages(fix.buf, s.proxyMap) : null;   // 그림 축소 보기면 원본 그림으로
      if (img) fix.buf = img.buf;
      // 세션에서 처음 덮어쓸 때 원본을 작업 공간에 한 번 남긴다
      let backup = s.backup;
      if (!backup && fs.existsSync(s.source)) {
        const d = new Date(), two = (n) => String(n).padStart(2, '0');
        const stamp = `${d.getFullYear()}${two(d.getMonth() + 1)}${two(d.getDate())}_${two(d.getHours())}${two(d.getMinutes())}${two(d.getSeconds())}`;
        backup = path.join(STATE_DIR, 'backup', `${stamp}_${path.basename(s.source)}`);
        fs.mkdirSync(path.dirname(backup), { recursive: true });
        fs.copyFileSync(s.source, backup);
        writeSession({ backup });
      }
      fs.writeFileSync(s.source, fix.buf);
      logEvent('save', { by: 'user', path: s.source, bytes: fix.buf.length, hfFixed: fix.fixed || undefined, via: '에디터 화면', backup, imagesRestored: img?.restored });
      return sendJson(res, 200, { ok: true, path: s.source, backup });
    }
    if (p === '/api/doc') {       // 브라우저가 처음 열 문서를 받아 간다
      const s = readSession();
      if (!s.source || !fs.existsSync(s.source)) return sendJson(res, 404, { ok: false });
      let buf = await editorBytes(s.source);
      let proxy = null;
      // 큰 문서는 그림만 줄인 사본을 연다(image-proxy.mjs). 저장할 때 원본 그림으로 되돌린다
      if (PROXY_MIN_BYTES > 0 && buf.length > PROXY_MIN_BYTES && /\.hwpx$/i.test(s.source)) {
        try {
          proxy = await makeProxy(s.source, buf, STATE_DIR);
          logEvent('proxy', { images: proxy.images, fromMB: Math.round(buf.length / 1e6), toMB: Math.round(proxy.buf.length / 1e6), cached: proxy.cached });
          buf = proxy.buf;
        } catch (e) {
          logEvent('error', { where: '그림 축소 보기', error: String(e?.stderr || e?.message || e).slice(0, 300) });
        }
      }
      writeSession({ proxyMap: proxy?.map ?? null });
      // 엔진에 폭 표가 없는 글꼴은 설치된 글꼴 파일에서 읽어 함께 보낸다(font-metrics.mjs).
      // 호스트 페이지가 문서를 열기 전에 브라우저 엔진에 등록한다 — 한/글처럼 실제 글꼴 폭으로 줄을 나눈다
      // HWP 원본도 같은 규칙으로 보낸다(font-metrics.mjs 가 엔진의 getUsedFontFaces 로 글꼴 이름을 읽는다).
      // 폭 표를 못 만들면 조용히 엔진 어림으로 열지 않고 호스트 화면에 알린다(fontMetricsError)
      let fontMetrics = [];
      let fontMetricsError = null;
      try {
        const fonts = docFontMetrics(buf, await engineModule());
        fontMetrics = fonts.metrics;
        if (!fontMetrics.length) fontMetricsError = '글꼴 폭 표가 비었다(엔진이 등록을 지원하지 않거나 문서 글꼴 이름을 못 읽음)';
        if (fonts.read.length || fonts.missing.length) logEvent('fonts', { read: fonts.read, missing: fonts.missing });
      } catch (e) {
        fontMetricsError = String(e?.message || e).slice(0, 300);
        logEvent('error', { where: '글꼴 폭 표', error: fontMetricsError });
      }
      return sendJson(res, 200, { ok: true, fileName: path.basename(s.source), proxyImages: proxy?.images ?? 0, fontMetrics, fontMetricsError, base64: buf.toString('base64') });
    }
    return serveStatic(req, res, p);
  } catch (e) {
    return sendJson(res, 500, { ok: false, error: String(e?.stack || e) });
  }
});

server.listen(PORT, '127.0.0.1', () => {
  fs.writeFileSync(path.join(STATE_DIR, 'server.pid'), String(process.pid));
  console.log(`hwpx 에디터 브리지: http://localhost:${PORT}/  (작업 공간 ${STATE_DIR})`);
});
