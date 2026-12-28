/**
 * 설치된 글꼴 파일에서 글자 전진 폭(hmtx)을 읽어 엔진에 넘길 폭 표를 만든다(의존성 없음).
 *
 * 한/글은 설치된 글꼴 파일의 폭으로 줄을 나눈다. 엔진(rhwp)은 브라우저 안에서 돌아 글꼴 파일을 읽지 못하고 빌드에 넣은
 * 폭 표만 쓰므로, 표가 없는 글꼴은 한글 1.0em, 그 밖 0.5em 으로 어림해 줄 나눔이 어긋났다(2026-10-06 한컴산뜻돋움).
 * 이 PC 에서 도는 서버는 글꼴 파일을 읽을 수 있다 — 문서가 쓰는 글꼴을 여기서 읽어 엔진 패치
 * `registerFontMetrics`(patches/font-metrics-runtime*.rs)로 넘긴다. 2026-10-17 부터는 내장 표가 있는 글꼴도 파일을
 * 우선한다(patches/font-file-first-*.rs, 내장 표의 기호 폭이 파일, 한/글과 달랐다). 서버 전처리(rhwp_layout.mjs)와
 * 브라우저 엔진이 같은 표를 받는다.
 *
 *   node font-metrics.mjs <문서.hwpx>      문서의 글꼴마다: 엔진 내장 / 파일에서 읽음(파일, 한글 폭) / 못 찾음
 *
 * 글꼴 찾기: 글꼴 폴더(Windows 는 시스템, 사용자, 한/글이 자기 폴더에 두고 쓰는 글꼴)를 훑어 이름표(name)의 가족 이름과
 * 전체 이름을 색인한다. 문서의 글꼴 이름과 같은 가족의 보통 얼굴, 굵은 얼굴을 등록한다. 전체 이름으로만 맞으면
 * (「나눔스퀘어 Bold」처럼 굵기마다 이름이 따로인 글꼴) 그 얼굴 하나를 보통으로 등록한다.
 * 색인은 `~/.claude/cache/hwpx-editor/font-index.json` 에 두고 바뀐 파일만 다시 읽는다. .hft(한/글 옛 글꼴)는 읽지 않는다.
 */
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { readZip } from './hwpx-zip.mjs';

const CACHE = path.join(os.homedir(), '.claude', 'cache', 'hwpx-editor', 'font-index.json');
// 글꼴 파일이 없는 한컴 내장 글꼴(HCI Poppy, 윤명조, 신명 계열 등)의 폭 표. 한/글 2024 에서 40pt 로 글자마다 잰 PDF
// 글자 위치로 만들었다(hwpx 에디터기반 에이전트스킬 test/conformance/lab/build_hft_metrics.py, e9).
let hftMemo = null;
let hftBoldMemo = new Map();
let hftItalicMemo = new Map();
// 한글 칸(자모, 호환 자모, 음절, 확장 자모)이 아닌 코드 구간
const NON_HANGUL = [[0, 0x10ff], [0x1200, 0x312f], [0x3190, 0xa95f], [0xa980, 0xabff], [0xd800, 0x10ffff]];
let hwp3AliasMemo = null;
let builtinHangulMemo = null;
// 한/글 실측 자료(폭 표, 대체 글꼴, 별명)는 저장소 밖 사용자 캐시(~/.claude/cache/hwpx-editor/metrics)에 두고 먼저 읽는다.
// 없으면 이 파일 옆의 공개 판을 읽는다(없는 자료는 빈 값, 폭 표가 비면 서버가 fontMetricsError 로 알린다)
function dataFile(file) {
  const own = path.join(os.homedir(), '.claude', 'cache', 'hwpx-editor', 'metrics', file);
  return fs.existsSync(own) ? own : path.join(path.dirname(fileURLToPath(import.meta.url)), file);
}
function readLocalJson(file, empty) {
  try {
    return JSON.parse(fs.readFileSync(dataFile(file), 'utf8'));
  } catch {
    return empty;
  }
}
// HWP3 가져오기 별명 { 원래 이름: 내장 글꼴 이름 }(사본 실측, 비공개 지표 자료)
function hwp3Alias() {
  if (!hwp3AliasMemo) hwp3AliasMemo = readLocalJson('hwp3-alias.json', {});
  return hwp3AliasMemo;
}
// 한글만 내장 글꼴로 그리는 이름 { 이름: { boldExtra } }(사본 실측, 비공개 지표 자료)
function builtinHangul() {
  if (!builtinHangulMemo) builtinHangulMemo = readLocalJson('hft-builtin-hangul.json', {});
  return builtinHangulMemo;
}
function hftMetrics() {
  if (hftMemo) return hftMemo;
  try {
    const file = dataFile('hft-metrics.json');
    const all = JSON.parse(fs.readFileSync(file, 'utf8'));
    hftMemo = new Map(all.filter((m) => !m.bold && !m.italic).map((m) => [m.name, m]));
    // 굵게가 보통과 다른 얼굴인 내장 글꼴(HCI Poppy 등)의 굵게 표. 보통 표와 함께 등록한다
    hftBoldMemo = new Map(all.filter((m) => m.bold && !m.italic).map((m) => [m.name, m]));
    // 기울임이 보통과 다른 얼굴인 내장 글꼴(HCI Poppy, Morning Glory, Tulip)의 기울임 표
    hftItalicMemo = new Map(all.filter((m) => m.italic && !m.bold).map((m) => [m.name, m]));
  } catch {
    hftMemo = new Map();
  }
  return hftMemo;
}
// 한/글이 파일에 없는 글자에 쓰는 폭(1000 단위 em). fallback-faces.json 의 missingGlyphTable 이 가리키는 실측 표(근거는 그 README)
let hcrMemo = null;
function hcrFallback() {
  if (hcrMemo) return hcrMemo;
  hcrMemo = new Map();
  const hcr = !process.env.NO_HFT_METRICS && hftMetrics().get(fallbackFaces().missingGlyphTable);
  for (const [start, widths] of hcr?.ranges ?? []) {
    widths.forEach((w, i) => { if (w > 0) hcrMemo.set(start + i, (w * 1000) / (hcr.em || 1000)); });
  }
  return hcrMemo;
}
const CACHE_VERSION = 3;   // 2: 굵기(usWeightClass)를 싣는다, 3: 보여 줄 이름(display, names)을 싣는다
// 폭을 싣는 구간(엔진 내장 표와 같은 범위). 한글 음절과 한자는 따로 싣는다
const BLOCKS = [
  [0x0020, 0x007e], // ASCII
  [0x00a0, 0x00ff], // 라틴-1(가운뎃점 등)
  // fm5(2026-11-10): 문서에 실제 나오는데 빠져 있던 구간. 정답본, 새 문서, HWP 시료 글 전수(/c/dev/tmp/d10/fontscan/chars.tsv)에서
  // ı(0131) ʼ(02bc) ·(0387) α ο(03b1, 03bf) о(043e) ᴏ(1d0f) ả(1ea3) ⁾(207e) ₂(2082) ₩(20a9) ⃞(20de) ⦁(2981)
  // 기호 글꼴 사적 영역(f026~f0fe, f53a), 호환 한자(f90a, f967, f9f4)가 폭 표 밖이라 엔진이 1em 이나 0.5em 으로 어림했다
  // (n034 「₩」 함초롬바탕 엔진 1000, 한/글 PDF 792)
  [0x0100, 0x024f], // 라틴 확장 A, B
  [0x0250, 0x036f], // IPA 확장, 조정 글자, 결합 부호
  [0x0370, 0x03ff], // 그리스
  [0x0400, 0x052f], // 키릴
  [0x1d00, 0x1dff], // 음성 기호 확장
  [0x1e00, 0x1fff], // 라틴 확장 추가, 그리스 확장
  [0x2000, 0x206f], // 일반 문장 부호
  [0x2070, 0x20ff], // 위첨자와 아래첨자, 통화 기호, 기호용 결합 부호
  [0x2100, 0x27bf], // 글자꼴 기호, 로마 숫자, 화살표, 수학, 원 숫자, 괘선, 도형, 딩뱃
  [0x27c0, 0x2bff], // 수학 기호 A, B, 보조 화살표, 점자, 기타 기호와 화살표
  [0x3000, 0x303f], // CJK 문장 부호
  [0x3040, 0x30ff], // 히라가나, 가타카나(・ U+30FB 포함)
  [0x3100, 0x312f], // 주음 부호
  [0x3130, 0x318f], // 한글 호환 자모
  [0x3190, 0x31ff], // 한문 주석, 주음 확장, CJK 획, 가타카나 확장
  [0x3200, 0x33ff], // 원 한글, 단위 기호
  // 사적 영역은 문서에 나온 조각만 싣는다: 기호 글꼴(Wingdings 등)이 글리프를 두는 U+F000~F0FF, U+F500~F5FF
  [0xf000, 0xf0ff],
  [0xf500, 0xf5ff],
  [0xf900, 0xfaff], // 호환 한자
  [0xfe30, 0xfe6f], // CJK 호환 꼴, 작은 꼴
  [0xff00, 0xffef], // 전각, 반각 꼴
  // fm7g(2026-11-18): 캐나다 원주민 음절(d300 ᐧ U+1427 이 함초롬돋움 실측 표에 없어 어림 폭이었다), 그림 문자.
  [0x1400, 0x167f],
  // 그림 문자. 글꼴에 없으면 한/글은 Segoe UI Emoji 로 그린다(fileFallback)
  [0x1f300, 0x1faff],
  // 보충 사용자 영역 한컴 기호. 글꼴에 없으면 대체 글꼴(함초롬돋움, Haansoft Batang) 폭으로 채운다(사본 nv/hp/in6, in7, in9)
  [0xf0000, 0xf0fff],
];

function fontDirs() {
  const home = os.homedir();
  if (process.platform === 'win32') {
    const local = process.env.LOCALAPPDATA || path.join(home, 'AppData', 'Local');
    const programs = [process.env['ProgramFiles(x86)'], process.env.ProgramFiles].filter(Boolean);
    return [
      path.join(process.env.WINDIR || 'C:\\Windows', 'Fonts'),
      path.join(local, 'Microsoft', 'Windows', 'Fonts'),
      // 한/글 설치 폴더(HNC)의 글꼴 파일 폭은 실행 중에만 읽는다(2026-11-13 사용자 결정 「실행 중 읽기만 허용」, 휴먼명조 등).
      // 읽은 폭 값을 공개 저장소나 공개 파일로 옮기지 않는다
      ...programs.map((p) => path.join(p, 'HNC')),
    ];
  }
  if (process.platform === 'darwin') return ['/System/Library/Fonts', '/Library/Fonts', path.join(home, 'Library', 'Fonts')];
  return ['/usr/share/fonts', '/usr/local/share/fonts', path.join(home, '.fonts'), path.join(home, '.local', 'share', 'fonts')];
}

function fontFiles() {
  const files = [];
  const walk = (dir, depth) => {
    let entries;
    try { entries = fs.readdirSync(dir, { withFileTypes: true }); } catch { return; }
    for (const e of entries) {
      const p = path.join(dir, e.name);
      if (e.isDirectory()) { if (depth < 8) walk(p, depth + 1); } else if (/\.(ttf|otf|ttc)$/i.test(e.name)) files.push(p);
    }
  };
  for (const dir of fontDirs()) walk(dir, 0);
  return files;
}

function readAt(fd, pos, len) {
  const b = Buffer.alloc(len);
  return b.subarray(0, fs.readSync(fd, b, 0, len, pos));
}

/** 파일 안 글꼴들의 시작 위치(.ttc 는 여러 개) */
function faceOffsets(fd) {
  const head = readAt(fd, 0, 12);
  if (head.length < 12) return [];
  if (head.toString('latin1', 0, 4) !== 'ttcf') return [0];
  const offs = readAt(fd, 12, head.readUInt32BE(8) * 4);
  return Array.from({ length: Math.floor(offs.length / 4) }, (_, i) => offs.readUInt32BE(i * 4));
}

/** 글꼴 하나의 표 목록 { 이름: { offset, length } } */
function tableDir(fd, offset) {
  const head = readAt(fd, offset, 12);
  // TrueType(0x00010000, 'true'), CFF('OTTO')
  if (head.length < 12 || ![0x00010000, 0x74727565, 0x4f54544f].includes(head.readUInt32BE(0))) return null;
  const dir = readAt(fd, offset + 12, head.readUInt16BE(4) * 16);
  const tables = {};
  for (let i = 0; i + 16 <= dir.length; i += 16) {
    tables[dir.toString('latin1', i, i + 4)] = { offset: dir.readUInt32BE(i + 8), length: dir.readUInt32BE(i + 12) };
  }
  return tables;
}

function utf16be(raw) {
  const b = Buffer.from(raw.subarray(0, raw.length & ~1));
  b.swap16();
  return b.toString('utf16le');
}

/** 이름표: 가족 이름(1, 16)과 전체 이름(4), 모든 언어 */
function readNames(fd, table) {
  const b = readAt(fd, table.offset, Math.min(table.length, 1 << 20));
  const family = new Set();
  const full = new Set();
  // 글꼴 목록에 보여 줄 이름: Windows 이름표의 가족 이름(1번)을 대소문자 그대로, 한국어가 있으면 한국어(한/글 목록과 같다)
  let ko = '';
  let en = '';
  let any = '';
  const names = new Set();
  if (b.length < 6) return { family: [], full: [], display: '', names: [] };
  const strings = b.readUInt16BE(4);
  for (let i = 0, r = 6; i < b.readUInt16BE(2) && r + 12 <= b.length; i++, r += 12) {
    const nameId = b.readUInt16BE(r + 6);
    if (nameId !== 1 && nameId !== 4 && nameId !== 16) continue;
    const platform = b.readUInt16BE(r);
    const start = strings + b.readUInt16BE(r + 10);
    const raw = b.subarray(start, start + b.readUInt16BE(r + 8));
    let s = '';
    if (platform === 3 || platform === 0) s = utf16be(raw);
    else if (platform === 1 && b.readUInt16BE(r + 2) === 0) s = raw.toString('latin1');
    else if (platform === 1 && b.readUInt16BE(r + 2) === 3) { try { s = new TextDecoder('euc-kr').decode(raw); } catch { /* 풀지 못하는 이름은 건너뛴다 */ } }
    s = s.replace(/\0/g, '').trim();
    if (s && platform === 3 && nameId !== 4) {
      names.add(s);
      const lang = b.readUInt16BE(r + 4);
      if (nameId === 1 && lang === 0x0412 && !ko) ko = s;
      if (nameId === 1 && lang === 0x0409 && !en) en = s;
      if (nameId === 1 && !any) any = s;
    }
    s = s.toLowerCase();
    if (s) (nameId === 4 ? full : family).add(s);
  }
  return { family: [...family], full: [...full], display: ko || en || any, names: [...names] };
}

/** 파일의 글꼴마다 { index, family, full, bold, italic } */
function scanFile(file) {
  const faces = [];
  let fd;
  try {
    fd = fs.openSync(file, 'r');
    faceOffsets(fd).forEach((offset, index) => {
      const t = tableDir(fd, offset);
      if (!t?.name || !t.cmap || !t.hmtx || !t.hhea || !t.head) return;
      // 굵게, 기울임: OS/2 fsSelection(5번, 0번 비트), 없으면 head macStyle
      const os2 = t['OS/2'] && t['OS/2'].length >= 64 ? readAt(fd, t['OS/2'].offset + 62, 2) : null;
      const mac = readAt(fd, t.head.offset + 44, 2);
      const bold = os2?.length === 2 ? (os2.readUInt16BE(0) & 0x20) !== 0 : mac.length === 2 && (mac.readUInt16BE(0) & 1) !== 0;
      const italic = os2?.length === 2 ? (os2.readUInt16BE(0) & 1) !== 0 : mac.length === 2 && (mac.readUInt16BE(0) & 2) !== 0;
      // 굵기(OS/2 usWeightClass). 한 이름에 굵기 파일이 여럿인 글꼴(Pretendard 의 Black, Light 등)은 굵게 비트가 꺼져 있어
      // 비트만으로는 보통 얼굴을 못 고른다
      const wc = t['OS/2'] && t['OS/2'].length >= 6 ? readAt(fd, t['OS/2'].offset + 4, 2) : null;
      const weight = wc?.length === 2 ? wc.readUInt16BE(0) : bold ? 700 : 400;
      faces.push({ index, ...readNames(fd, t.name), bold, italic, weight });
    });
  } catch { /* 읽지 못하는 파일은 색인에 넣지 않는다 */ } finally {
    if (fd !== undefined) fs.closeSync(fd);
  }
  return faces;
}

let indexMemo = null;
/** 이 PC 글꼴 색인: [{ file, index, family, full, bold, italic }]. 디스크 캐시에서 바뀐 파일만 다시 읽는다 */
function fontIndex() {
  if (indexMemo) return indexMemo;
  let cache = {};
  try {
    const saved = JSON.parse(fs.readFileSync(CACHE, 'utf8'));
    if (saved.version === CACHE_VERSION) cache = saved.files;
  } catch { /* 캐시 없음 */ }
  const files = {};
  let changed = false;
  for (const file of fontFiles()) {
    let st;
    try { st = fs.statSync(file); } catch { continue; }
    const old = cache[file];
    if (old && old.size === st.size && old.mtime === st.mtimeMs) files[file] = old;
    else { files[file] = { size: st.size, mtime: st.mtimeMs, faces: scanFile(file) }; changed = true; }
  }
  if (changed || Object.keys(files).length !== Object.keys(cache).length) {
    try {
      fs.mkdirSync(path.dirname(CACHE), { recursive: true });
      fs.writeFileSync(CACHE, JSON.stringify({ version: CACHE_VERSION, files }));
    } catch { /* 캐시를 못 써도 색인은 쓴다 */ }
  }
  indexMemo = Object.entries(files).flatMap(([file, f]) => f.faces.map((face) => ({ file, ...face })));
  return indexMemo;
}

/** 글자 코드 → 글리프 번호 함수. 4바이트 표(format 12)를 먼저, 없으면 2바이트 표(format 4).
 * 유니코드 표가 없고 기호 표(3,0)만 있는 글꼴(Symbol, Wingdings)은 GDI 처럼 U+0020~00FF 를 U+F020~F0FF 로 찾는다
 * (d076 번호 머리 「·」 Symbol 10pt: 한/글 PDF 4.57pt = Symbol 0xB7 글머리 •. 전에는 폭이 모두 0 이라 함초롬바탕 대체값이 들어갔다) */
function readCmap(b) {
  const look = readCmapTable(b);
  if (look) return look;
  const sym = readCmapTable(b, true);
  if (!sym) return () => 0;
  return (code) => sym(code) || (code >= 0x20 && code <= 0xff ? sym(0xf000 + code) : 0);
}

/** cmap 의 유니코드 표(symbol 이면 3,0 기호 표) 하나로 찾는 함수. 없으면 null */
function readCmapTable(b, symbol = false) {
  let best = null;
  for (let i = 0, r = 4; i < b.readUInt16BE(2) && r + 8 <= b.length; i++, r += 8) {
    const platform = b.readUInt16BE(r);
    const encoding = b.readUInt16BE(r + 2);
    const offset = b.readUInt32BE(r + 4);
    if (offset + 4 > b.length) continue;
    const format = b.readUInt16BE(offset);
    const unicode = symbol ? platform === 3 && encoding === 0 : platform === 0 || (platform === 3 && (encoding === 1 || encoding === 10));
    if (!unicode || (format !== 4 && format !== 12)) continue;
    if (!best || format > best.format) best = { format, offset };
  }
  if (!best) return null;
  const o = best.offset;
  if (best.format === 12) {
    const groups = b.readUInt32BE(o + 12);
    return (code) => {
      let lo = 0;
      let hi = groups - 1;
      while (lo <= hi) {
        const mid = (lo + hi) >> 1;
        const g = o + 16 + mid * 12;
        if (g + 12 > b.length) return 0;
        if (code < b.readUInt32BE(g)) hi = mid - 1;
        else if (code > b.readUInt32BE(g + 4)) lo = mid + 1;
        else return b.readUInt32BE(g + 8) + (code - b.readUInt32BE(g));
      }
      return 0;
    };
  }
  const segX2 = b.readUInt16BE(o + 6);
  const ends = o + 14;
  const starts = ends + segX2 + 2;
  const deltas = starts + segX2;
  const ranges = deltas + segX2;
  return (code) => {
    if (code > 0xffff) return 0;
    let lo = 0;
    let hi = segX2 / 2 - 1;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (b.readUInt16BE(ends + mid * 2) < code) lo = mid + 1; else hi = mid;
    }
    const start = b.readUInt16BE(starts + lo * 2);
    if (start > code || b.readUInt16BE(ends + lo * 2) < code) return 0;
    const delta = b.readUInt16BE(deltas + lo * 2);
    const rangeOffset = b.readUInt16BE(ranges + lo * 2);
    if (rangeOffset === 0) return (code + delta) & 0xffff;
    const at = ranges + lo * 2 + rangeOffset + (code - start) * 2;
    if (at + 2 > b.length) return 0;
    const glyph = b.readUInt16BE(at);
    return glyph ? (glyph + delta) & 0xffff : 0;
  };
}

/** 얼굴 하나의 폭 표 { em, hangul, ranges, uniform } (엔진 registerFontMetrics 형식) */
// 글꼴마다 한/글이 파일에 없는 글자를 그리는 대체 글꼴과 그 폭(fallback-faces.json, 이 PC 한/글 13.0.0.4131 사본 PDF 글꼴 이름,
// 2026-11-07, /c/dev/tmp/d9/fb/scan.py). 표에 없는 글꼴은 종전대로 함초롬바탕 폭으로 채우고 FM_UNMAPPED 에 이름을 남긴다
let fbMemo = null;
function fallbackFaces() {
  if (fbMemo) return fbMemo;
  const t = readLocalJson('fallback-faces.json', { faces: {}, widths: {} });
  const widths = {};
  for (const [psn, { em: fem, ranges }] of Object.entries(t.widths)) {
    const m = new Map();
    for (const [start, ws] of ranges) ws.forEach((w, i) => { if (w > 0) m.set(start + i, (w * 1000) / fem); });
    widths[psn] = m;
  }
  fbMemo = { faces: t.faces, hangulFaces: t.hangulFaces ?? {}, widths, faceFiles: t.faceFiles ?? {}, missingGlyphTable: t.missingGlyphTable, spuaFace: t.spuaFace, emojiFace: t.emojiFace, missingFace: t.missingFace ?? {} };   // 자료 파일이 없는 PC 에서도 멈추지 않는다
  return fbMemo;
}
export const unmappedFallback = new Set();
function readWidths(face, name) {
  const fd = fs.openSync(face.file, 'r');
  try {
    const t = tableDir(fd, faceOffsets(fd)[face.index]);
    const em = readAt(fd, t.head.offset + 18, 2).readUInt16BE(0);
    const metrics = readAt(fd, t.hhea.offset + 34, 2).readUInt16BE(0);   // 전진 폭이 따로 적힌 글리프 수
    const hmtx = readAt(fd, t.hmtx.offset, t.hmtx.length);
    const glyphOf = readCmap(readAt(fd, t.cmap.offset, t.cmap.length));
    // 가변 글꼴의 이름 붙은 인스턴스면 그 좌표의 전진 폭 변화(HVAR)를 더한다
    const delta = face.coords ? advanceDeltas(fd, t, face) : () => 0;
    const width = (code) => {
      const glyph = glyphOf(code);
      const at = Math.min(glyph, metrics - 1) * 4;
      if (!glyph || at + 2 > hmtx.length) return 0;
      const w = hmtx.readUInt16BE(at) + delta(glyph);
      return w > 2 * em ? 0 : w;   // em 의 두 배를 넘는 폭은 깨진 값으로 보고 없는 것으로 친다
    };
    // 파일에 없는 글자는 한/글이 함초롬바탕 폭으로 잰다(lab e20: 맑은 고딕, 굴림, 바탕, HY헤드라인M 의 ‧ ◦ − ‣ • 등이
    // 모두 함초롬바탕 실측값과 같다). 엔진은 이런 글자를 1em 이나 0.5em 으로 어림했다
    const fbFace = fallbackFaces().faces[name.trim()];
    const fbMap = fbFace ? fallbackFaces().widths[fbFace] : null;
    const hcr = hcrFallback();
    // 대체 얼굴에 설치 파일과 한/글 실측 표가 있으면(fallback-faces.json faceFiles) 그 실측 표, 그다음 설치 파일
    const fbLink = fallbackFaces().faceFiles[fbFace];
    const fbFile = fbLink?.family ?? null;
    const fbHft = fbLink?.hft ? hftWidthMap(fbLink.hft) : null;
    const fallback = { get: (code) => fbMap?.get(code) ?? fbHft?.get(code) ?? fileFallback(fbFile, code) ?? hcr.get(code) ?? fileFallback(null, code) };
    const ranges = [];
    for (const [start, end] of BLOCKS) {
      const widths = [];
      for (let code = start; code <= end; code++) {
        const fb = fallback.get(code);
        if (!width(code) && fb && !fbMap?.has(code)) unmappedFallback.add(`${name} U+${code.toString(16)}`);
        widths.push(width(code) || (fb ? Math.round((fb * em) / 1000) : 0));
      }
      while (widths.length && widths[widths.length - 1] === 0) widths.pop();
      if (widths.some((w) => w > 0)) ranges.push([start, widths]);
    }
    const syllables = [];
    for (let code = 0xac00; code <= 0xd7a3; code++) syllables.push(width(code));
    const hangul = syllables.every((w) => w > 0 && w === syllables[0]) ? syllables[0] : syllables.some((w) => w > 0) ? syllables : null;
    const hanja = new Set();
    for (let code = 0x4e00; code <= 0x9fff; code++) { const w = width(code); if (w) hanja.add(w); }
    // 세로 수치(hhea ascender, -descender, lineGap). Word 호환 문서의 줄 높이가 이것으로 정해진다(lab harvest_wordcompat.py)
    const hh = readAt(fd, t.hhea.offset + 4, 6);
    const vm = [hh.readInt16BE(0), -hh.readInt16BE(2), hh.readInt16BE(4)];
    return { em, vm, hangul, ranges, uniform: hanja.size === 1 ? [[0x4e00, 0x9fff, [...hanja][0]]] : [] };
  } finally {
    fs.closeSync(fd);
  }
}

/**
 * 가변 글꼴의 이름 붙은 인스턴스(fvar). Windows 는 굵기 이름 인스턴스를 「가족 이름 + 공백 + 인스턴스 이름」 가족으로
 * 보여 준다(OpenType fvar 의 subfamilyNameID, name 표 1, 2, 16, 17). 「Noto Sans KR Medium」 → NotoSansKR-VF.ttf 의
 * Medium(wght 500). 한/글도 그 인스턴스 폭으로 잰다(사본 vf_thin, vf_medium, vf_black: PDF 라틴 진행 폭이 wght 100, 500,
 * 900 인스턴스 폭과 같다). 반환 [{ name: 인스턴스 이름(소문자), coords: 축별 좌표 }]
 */
function namedInstances(fd, t) {
  if (!t.fvar || !t.name) return [];
  const b = readAt(fd, t.fvar.offset, t.fvar.length);
  const axesAt = b.readUInt16BE(4);
  const axisCount = b.readUInt16BE(8);
  const axisSize = b.readUInt16BE(10);
  const count = b.readUInt16BE(12);
  const size = b.readUInt16BE(14);
  const axes = [];
  for (let i = 0; i < axisCount; i++) {
    const a = axesAt + i * axisSize;
    axes.push({ min: b.readInt32BE(a + 4) / 65536, def: b.readInt32BE(a + 8) / 65536, max: b.readInt32BE(a + 12) / 65536 });
  }
  const names = nameStrings(fd, t.name);
  const out = [];
  for (let i = 0; i < count; i++) {
    const r = axesAt + axisCount * axisSize + i * size;
    if (r + 4 + axisCount * 4 > b.length) break;
    const coords = axes.map((_, k) => b.readInt32BE(r + 4 + k * 4) / 65536);
    for (const n of names.get(b.readUInt16BE(r)) ?? []) out.push({ name: n.toLowerCase(), coords, axes });
  }
  return out;
}

/** name 표의 문자열들(Windows, 유니코드 플랫폼): 번호 → [문자열] */
function nameStrings(fd, table) {
  const b = readAt(fd, table.offset, Math.min(table.length, 1 << 20));
  const out = new Map();
  if (b.length < 6) return out;
  const strings = b.readUInt16BE(4);
  for (let i = 0, r = 6; i < b.readUInt16BE(2) && r + 12 <= b.length; i++, r += 12) {
    const platform = b.readUInt16BE(r);
    if (platform !== 3 && platform !== 0) continue;
    const start = strings + b.readUInt16BE(r + 10);
    const s = utf16be(b.subarray(start, start + b.readUInt16BE(r + 8))).replace(/\0/g, '').trim();
    const id = b.readUInt16BE(r + 6);
    if (s) out.set(id, [...(out.get(id) ?? []), s]);
  }
  return out;
}

/** 인스턴스 좌표를 정규화 좌표(-1~1, avar 반영)로 */
function normalizedCoords(fd, t, coords, axes) {
  const n = coords.map((v, i) => {
    const { min, def, max } = axes[i];
    const c = Math.min(Math.max(v, min), max);
    return c < def ? (def === min ? 0 : (c - def) / (def - min)) : c > def ? (max === def ? 0 : (c - def) / (max - def)) : 0;
  });
  if (!t.avar) return n;
  const b = readAt(fd, t.avar.offset, t.avar.length);
  let r = 8;
  for (let i = 0; i < Math.min(b.readUInt16BE(6), n.length); i++) {
    const pairs = b.readUInt16BE(r);
    r += 2;
    const map = [];
    for (let k = 0; k < pairs; k++, r += 4) map.push([b.readInt16BE(r) / 16384, b.readInt16BE(r + 2) / 16384]);
    for (let k = 1; k < map.length; k++) {
      if (n[i] <= map[k][0]) {
        const [x0, y0] = map[k - 1];
        const [x1, y1] = map[k];
        n[i] = x1 === x0 ? y0 : y0 + ((n[i] - x0) * (y1 - y0)) / (x1 - x0);
        break;
      }
    }
  }
  return n;
}

/** HVAR(OpenType 공개 명세)의 전진 폭 변화: 글리프 번호 → 더할 값. 표가 없으면 0 */
function advanceDeltas(fd, t, inst) {
  if (!t.HVAR) return () => 0;
  const coords = normalizedCoords(fd, t, inst.coords, inst.axes);
  const b = readAt(fd, t.HVAR.offset, t.HVAR.length);
  const store = b.readUInt32BE(4);
  const mapAt = b.readUInt32BE(8);
  // 변화 영역마다 이 좌표의 배율
  const regionsAt = store + b.readUInt32BE(store + 2);
  const axisCount = b.readUInt16BE(regionsAt);
  const scalars = [];
  for (let i = 0; i < b.readUInt16BE(regionsAt + 2); i++) {
    let scalar = 1;
    for (let a = 0; a < axisCount; a++) {
      const r = regionsAt + 4 + (i * axisCount + a) * 6;
      const [start, peak, end] = [b.readInt16BE(r) / 16384, b.readInt16BE(r + 2) / 16384, b.readInt16BE(r + 4) / 16384];
      const v = coords[a] ?? 0;
      if (peak === 0 || start > peak || peak > end || (start < 0 && end > 0)) continue;
      if (v === peak) continue;
      if (v <= start || v >= end) { scalar = 0; break; }
      scalar *= v < peak ? (v - start) / (peak - start) : (end - v) / (end - peak);
    }
    scalars.push(scalar);
  }
  const dataCount = b.readUInt16BE(store + 6);
  const dataAt = (k) => store + b.readUInt32BE(store + 8 + k * 4);
  const delta = (outer, inner) => {
    if (outer >= dataCount) return 0;
    const d = dataAt(outer);
    const items = b.readUInt16BE(d);
    if (inner >= items) return 0;
    const wordRaw = b.readUInt16BE(d + 2);
    const long = (wordRaw & 0x8000) !== 0;
    const words = wordRaw & 0x7fff;
    const regions = b.readUInt16BE(d + 4);
    const big = long ? 4 : 2;
    const small = long ? 2 : 1;
    let r = d + 6 + regions * 2 + inner * (words * big + (regions - words) * small);
    let sum = 0;
    for (let k = 0; k < regions; k++) {
      const region = b.readUInt16BE(d + 6 + k * 2);
      let v;
      if (k < words) { v = long ? b.readInt32BE(r) : b.readInt16BE(r); r += big; } else { v = long ? b.readInt16BE(r) : b.readInt8(r); r += small; }
      sum += v * (scalars[region] ?? 0);
    }
    return sum;
  };
  return (glyph) => {
    let outer = 0;
    let inner = glyph;
    if (mapAt) {
      const format = b.readUInt8(mapAt);
      const entry = b.readUInt8(mapAt + 1);
      const count = format === 0 ? b.readUInt16BE(mapAt + 2) : b.readUInt32BE(mapAt + 2);
      const at = mapAt + (format === 0 ? 4 : 6);
      const size = ((entry >> 4) & 3) + 1;
      const innerBits = (entry & 0xf) + 1;
      let v = 0;
      const i = Math.min(glyph, count - 1);
      for (let k = 0; k < size; k++) v = v * 256 + b.readUInt8(at + i * size + k);
      outer = Math.floor(v / 2 ** innerBits);
      inner = v % 2 ** innerBits;
    }
    return Math.round(delta(outer, inner));
  };
}

/** 가족 이름으로 못 찾은 이름을 가변 글꼴의 이름 붙은 인스턴스로 찾는다(「가족 이름 + 공백 + 인스턴스 이름」) */
function instanceFace(index, key) {
  for (const f of index) {
    const fam = f.family.find((n) => key.startsWith(n + ' '));
    const inst = fam && faceInstance(f, key.slice(fam.length + 1));
    if (inst) return inst;
  }
  return null;
}

/** 얼굴이 가변 글꼴이면 이름(소문자) 붙은 인스턴스 좌표를 단 얼굴, 아니면 null */
function faceInstance(face, sub) {
  let fd;
  try {
    fd = fs.openSync(face.file, 'r');
    const t = tableDir(fd, faceOffsets(fd)[face.index]);
    // 전진 폭 변화를 HVAR 로만 읽는다. HVAR 가 없는 가변 글꼴(gvar 유령 점만 있는 글꼴)은 종전대로 둔다
    const inst = t?.HVAR && namedInstances(fd, t).find((i) => i.name === sub);
    return inst ? { ...face, coords: inst.coords, axes: inst.axes } : null;
  } catch {
    return null;   // 읽지 못하는 파일
  } finally {
    if (fd !== undefined) fs.closeSync(fd);
  }
}

const metricsMemo = new Map();
/** 글꼴 이름 하나의 폭 표(보통, 있으면 굵은 얼굴). 이 PC 에 없으면 빈 배열 */
// 보충 사용자 영역(U+F0000~U+F0FFF)의 한컴 기호는 글자 모양 글꼴과 굵기에 상관없이 함초롬돋움 글리프로 그려지고 폭에 장평만
// 곱해진다(이 PC 한/글 13.0.0.4131 사본 PDF 글꼴이 모두 HCRDotum: 맑은 고딕 보통, 함초롬돋움 굵게, 장평 87% 글자 모양에서 같음).
// 그 폭을 함초롬돋움 파일(HCR Dotum 보통 얼굴, 굵은 얼굴도 이 구간 폭이 같다)에서 읽어 따로 싣는다(엔진 claude_spua_advance).
// 파일 폭 970, 485(1000 단위)가 40pt 사본의 0.969em, 0.4845em 과 같다(사본 nv/hp/mk4.py, 비 2:1)
const SPUA_BLOCK = [0xf0000, 0xf0fff];
let spuaMemo;
function spuaMetric() {
  if (spuaMemo !== undefined) return spuaMemo;
  spuaMemo = null;
  // 기호를 그리는 얼굴은 fallback-faces.json 의 spuaFace(설치 파일 가족 이름과 엔진에 알릴 이름, 근거는 hft-metrics.README.md)
  const sf = fallbackFaces().spuaFace;
  const face = sf && fontIndex().find((f) => f.family.includes(sf.family) && !f.bold && !f.italic);
  if (!face) return null;
  try {
    const fd = fs.openSync(face.file, 'r');
    try {
      const t = tableDir(fd, faceOffsets(fd)[face.index]);
      const em = readAt(fd, t.head.offset + 18, 2).readUInt16BE(0);
      const metrics = readAt(fd, t.hhea.offset + 34, 2).readUInt16BE(0);
      const hmtx = readAt(fd, t.hmtx.offset, t.hmtx.length);
      const glyphOf = readCmap(readAt(fd, t.cmap.offset, t.cmap.length));
      const widths = [];
      for (let code = SPUA_BLOCK[0]; code <= SPUA_BLOCK[1]; code++) {
        const glyph = glyphOf(code);
        const at = Math.min(glyph, metrics - 1) * 4;
        widths.push(glyph && at + 2 <= hmtx.length ? hmtx.readUInt16BE(at) : 0);
      }
      while (widths.length && widths[widths.length - 1] === 0) widths.pop();
      if (widths.some((w) => w > 0)) spuaMemo = { name: sf.name, spua: true, em, ranges: [[SPUA_BLOCK[0], widths]] };
    } finally {
      fs.closeSync(fd);
    }
  } catch { /* 깨진 글꼴 파일 */ }
  return spuaMemo;
}

// 설치된 글꼴 가족(이름 소문자)의 보통 얼굴 파일 폭 읽기: { em, width(code) } 또는 null
const familyFaceMemo = new Map();
function familyFace(key) {
  if (familyFaceMemo.has(key)) return familyFaceMemo.get(key);
  let out = null;
  const face = fontIndex().find((f) => f.family.includes(key) && !f.bold && !f.italic);
  if (face) {
    try {
      const fd = fs.openSync(face.file, 'r');
      try {
        const t = tableDir(fd, faceOffsets(fd)[face.index]);
        const em = readAt(fd, t.head.offset + 18, 2).readUInt16BE(0);
        const metrics = readAt(fd, t.hhea.offset + 34, 2).readUInt16BE(0);
        const hmtx = readAt(fd, t.hmtx.offset, t.hmtx.length);
        const glyphOf = readCmap(readAt(fd, t.cmap.offset, t.cmap.length));
        out = {
          em,
          width: (code) => {
            const glyph = glyphOf(code);
            const at = Math.min(glyph, metrics - 1) * 4;
            return glyph && at + 2 <= hmtx.length ? hmtx.readUInt16BE(at) : 0;
          },
        };
      } finally {
        fs.closeSync(fd);
      }
    } catch { out = null; }
  }
  familyFaceMemo.set(key, out);
  return out;
}

// 대체 글꼴 표(fallback-faces.json)와 함초롬바탕 실측 표에 없는 글자의 폭(1000 단위). 이 PC 한/글 13.0.0.4131 사본
// (nv/gw/mk.py, rd.py, 실제 문서 글자 모양 그대로 「가 + 글자 6 + 가」):
// - 대체 글꼴이 함초롬돋움, 함초롬바탕이면 그 설치 파일 폭이다. ⦁ U+2981 0.969em(파일 970), ʼ U+02BC 0.118em(128),
//   ᐧ U+1427 자간 -2.3% 에서 0.591(604), ᴏ U+1D0F 0.513(함초롬바탕 512), U+F53A 0.923(970, 자간 -4.5%)
// - 그림 문자는 글꼴과 상관없이 Segoe UI Emoji 로 그려지고 그 파일 폭이다(함초롬바탕, 한양중고딕 등 7자 모두 1.373em = 2812/2048)
// key 가 없으면 그림 문자만 본다
function fileFallback(key, code) {
  const emoji = code >= 0x1f300 && code <= 0x1faff;
  const f = familyFace(key ?? (emoji ? fallbackFaces().emojiFace : ''));
  if (!f || (!key && !emoji)) return undefined;
  const w = f.width(code);
  return w ? (w * 1000) / f.em : undefined;
}

// 한/글 실측 표 하나의 폭 Map(1000 단위)
const hftWidthMemo = new Map();
function hftWidthMap(name) {
  if (hftWidthMemo.has(name)) return hftWidthMemo.get(name);
  const m = new Map();
  const t = !process.env.NO_HFT_METRICS && hftMetrics().get(name);
  for (const [start, widths] of t?.ranges ?? []) widths.forEach((w, i) => { if (w > 0) m.set(start + i, (w * 1000) / (t.em || 1000)); });
  hftWidthMemo.set(name, m);
  return m;
}

// 한/글 실측 표(hft-metrics.json)에 없는 글자를 fileFallback 으로 채운 표 사본. 같은 이름의 설치 파일이 있으면 그 파일(지금은 함초롬
// 둘), 없으면 그림 문자만
function withFileFallback(hft, name) {
  const key = familyFace(name.toLowerCase()) ? name.toLowerCase() : null;
  const em = hft.em || 1000;
  const map = new Map();
  for (const [start, widths] of hft.ranges ?? []) widths.forEach((w, i) => { if (w > 0) map.set(start + i, w); });
  let added = 0;
  for (const [start, end] of BLOCKS) {
    for (let code = start; code <= end; code++) {
      if (map.has(code) || (code >= 0xac00 && code <= 0xd7a3)) continue;
      // 함초롬 아닌 내장 글꼴의 사적 영역 글자는 Haansoft Batang 글리프다(HWP3 sample11 137쪽: 내장 글꼴 글줄의 상자 글자 U+F080F 가
      // PDF 글꼴 Haansoft Batang, 0.504em)
      const hbSpua = !key && code >= 0xf0000 && code <= 0xf0fff ? fallbackFaces().widths[fallbackFaces().missingFace.table]?.get(code) : undefined;
      const fb = fileFallback(key, code) ?? hbSpua ?? fileFallback(null, code);
      if (fb) { map.set(code, Math.round((fb * em) / 1000)); added++; }
    }
  }
  if (!added) return hft;
  const codes = [...map.keys()].sort((a, b) => a - b);
  const ranges = [];
  for (const c of codes) {
    const last = ranges[ranges.length - 1];
    if (last && c === last[0] + last[1].length) last[1].push(map.get(c));
    else if (last && c - (last[0] + last[1].length) <= 8) { while (last[0] + last[1].length < c) last[1].push(0); last[1].push(map.get(c)); }
    else ranges.push([c, [map.get(c)]]);
  }
  return { ...hft, ranges };
}

export function metricsFor(name) {
  if (metricsMemo.has(name)) return metricsMemo.get(name);
  const key = name.trim().toLowerCase();
  const index = fontIndex();
  const family = index.filter((f) => f.family.includes(key));
  // 보통은 굵기 400, 굵게는 700 에 가장 가까운 얼굴(같으면 색인 차례)
  const near = (faces, w) => faces.reduce((best, f) => (!best || Math.abs((f.weight ?? 400) - w) < Math.abs((best.weight ?? 400) - w) ? f : best), null);
  let regular = near(family.filter((f) => !f.bold && !f.italic), 400) ?? index.find((f) => f.full.includes(key)) ?? family.find((f) => !f.italic) ?? family[0] ?? instanceFace(index, key);
  const bold = regular && family.includes(regular) ? near(family.filter((f) => f.bold && !f.italic && f !== regular), 700) : null;
  // 가변 글꼴을 가족 이름으로 부르면 Regular 인스턴스다(기본 인스턴스가 아니다). 사본 vf_family: 「Noto Sans KR」 의
  // 한/글 PDF 라틴 폭이 wght 400 인스턴스와 같고 기본(Thin, wght 100)과 다르다. 굵게(vf_family_bold)도 같은 폭이라
  // Bold 인스턴스는 등록하지 않는다
  if (regular && family.includes(regular) && !regular.coords) regular = faceInstance(regular, 'regular') ?? regular;
  const out = [];
  for (const [face, isBold] of [[regular, false], [bold, true]]) {
    if (!face) continue;
    try { out.push({ name, bold: isBold, file: face.file, ...readWidths(face, name) }); } catch { /* 깨진 글꼴 파일 */ }
  }
  metricsMemo.set(name, out);
  return out;
}

/**
 * 문서(hwpx)의 글자 모양이 가리키는 글꼴 이름. 글꼴 목록에는 쓰이지 않는 옛 글꼴이 수십 개 남아 있기도 해서
 * 목록 전체가 아니라 글자 모양(charPr fontRef)이 실제로 가리키는 것만 본다. 글자 모양을 못 읽으면 목록 전체.
 */
export function docFontFaces(hwpxBuf) {
  const header = (readZip(hwpxBuf, (n) => n === 'Contents/header.xml') || [])[0];
  if (!header) return [];
  const xml = header.data.toString('utf8');
  const byLang = {};   // 언어 → { 글꼴 번호: 이름 }
  const substOf = {};  // 이름 → 대체 글꼴 이름(hh:substFont)
  const all = new Set();
  for (const block of xml.matchAll(/<hh:fontface\b[^>]*\blang="(\w+)"[^>]*>([\s\S]*?)<\/hh:fontface>/g)) {
    const faces = (byLang[block[1].toLowerCase()] = {});
    for (const font of block[2].matchAll(/<hh:font\b[^>]*>(?:\s*<hh:substFont\b[^>]*\bface="([^"]*)")?/g)) {
      const id = /\bid="(\d+)"/.exec(font[0])?.[1];
      const face = /\bface="([^"]*)"/.exec(font[0])?.[1];
      if (id !== undefined && face !== undefined) { faces[id] = face; all.add(face); if (font[1]) (substOf[face] ??= new Set()).add(font[1]); }
    }
  }
  const used = new Set();
  for (const ref of xml.matchAll(/<hh:fontRef\b([^>]*)\/>/g)) {
    for (const [, lang, id] of ref[1].matchAll(/(\w+)="(\d+)"/g)) {
      const face = byLang[lang.toLowerCase()]?.[id];
      if (face !== undefined) used.add(face);
    }
  }
  // 없는 글꼴의 대체 글꼴도 잰다(엔진 rule_break 가 대체 글꼴 폭으로 줄을 나눈다. 사본 /c/dev/tmp/d13/fn4)
  const names = new Set(used.size ? used : all);
  for (const n of [...names]) for (const s of substOf[n] ?? []) names.add(s);
  return [...names];
}

/**
 * 문서가 쓰는 글꼴의 폭 표를 만든다(한/글 실측 표, 설치 파일, missing 차례. fontMetricsForNames).
 * mod = 엔진 모듈(rhwp.js). 반환 { metrics: 등록할 폭 표, read: 읽은 글꼴 이름, missing: 이 PC 에 없는 글꼴 이름 }.
 * 패치가 없는 엔진(npm 원본)이면 아무것도 하지 않는다.
 */
export function docFontMetrics(hwpxBuf, mod) {
  // HWP 는 압축 XML 이 아니다. 엔진이 읽은 글꼴 이름을 쓴다
  if (!(hwpxBuf[0] === 0x50 && hwpxBuf[1] === 0x4b)) {
    const doc = new mod.HwpDocument(hwpxBuf);
    const names = JSON.parse(doc.getUsedFontFaces());
    doc.free?.();
    // HWP3 파일(머리 「HWP Document File V3」)이면 한/글처럼 가져오기 별명을 쓴다. 에디터는 환경 변수 없이 이 판정으로 켠다
    const hwp3 = Buffer.from(hwpxBuf.subarray(0, 20)).toString('latin1') === 'HWP Document File V3';
    return fontMetricsForNames(names, mod, { hwp3 });
  }
  return fontMetricsForNames(docFontFaces(hwpxBuf), mod);
}

/** 글꼴 이름들의 폭 표(문서 열기와 같은 규칙). 에디터에서 새 글꼴을 고를 때도 쓴다(/api/font-metrics) */
export function fontMetricsForNames(names, mod, { hwp3 = false } = {}) {
  const result = { metrics: [], read: [], missing: [] };
  if (typeof mod?.hasBuiltinFontMetric !== 'function') return result;
  for (const name of names) {
    // 이름이 빈 글꼴(머리에 face="")은 없는 글꼴이다. 사본 /c/dev/tmp/d13/fn9 v2, v3(d062 굴림 이름을 비움): 한/글은 Haansoft Batang 으로 그린다
    if (name === '') { result.missing.push(name); result.metrics.push({ name, missing: true }); continue; }
    // 차례: ① 한/글에서 잰 표(hft-metrics.json)가 있으면 그 표 ② 없으면 설치된 글꼴 파일 ③ 그것도 없으면 missing.
    // ① 이 파일보다 앞인 것은 한/글이 같은 이름의 파일이 있어도 자기 값으로 조판하기 때문이다(함초롬 계열 `…` 0.964em 대
    // 파일 0.702em, lab e15. 한양 계열 × ° ± 따옴표, lab e21). 표의 자료가 「미설치 대체 표」(fallback)이면 missing 으로 알린다
    // (근거는 hft-metrics.README.md). ② 한/글 2024 는 설치된 글꼴 파일의 폭으로 조판한다(lab e2, e5: 엔진 내장 표와 달랐다)
    const hft = !process.env.NO_HFT_METRICS && hftMetrics().get(name);
    if (hft?.fallback) { result.missing.push(name); result.metrics.push({ name, missing: true }); continue; }
    if (hft) { result.read.push(name); result.metrics.push(withFileFallback(hft, name)); if (hftBoldMemo.has(name)) result.metrics.push(hftBoldMemo.get(name)); if (hftItalicMemo.has(name)) result.metrics.push(hftItalicMemo.get(name)); continue; }
    const faces = metricsFor(name);
    if (!faces.length) {
      // HWP3 가져오기 별명(hwp3-alias.json, HWP3 파일이거나 FM_HWP3=1 일 때): 한/글이 HWP3 를 열 때 이름을 내장 글꼴 이름으로 바꾼다.
      // 사본 nv/gw/out38(한/글이 HWP3 를 HWPX 로 저장): hwp3-table-grid-gap 의 「견명조」 가 「한양견명조」(HFT) 로 적힌다
      const alias = (hwp3 || process.env.FM_HWP3) && hwp3Alias()[name];
      const ahft = alias && !process.env.NO_HFT_METRICS && hftMetrics().get(alias);
      if (ahft) { result.read.push(name); result.metrics.push({ ...withFileFallback(ahft, alias), name }); continue; }
      // 설치되지 않은 글꼴은 등록하지 않는다. 한/글은 내장 한컴바탕으로 놓고, 엔진이 그 대체 폭과 세로 수치를
      // 쓴다(엔진 rule_break FALLBACK_WIDTHS, 사본 gp3, gp4, vm_probe2).
      // 한글 칸만 내장 글꼴로 그리는 이름(hft-builtin-hangul.json, 사본 nv/gw/mk40.py: PDF 한글이 T1 글꼴, 라틴은 Haansoft Batang)은
      // 폭은 대체 그대로이고 굵게면 한글에만 덧폭이 붙는다(boldPlain 은 한글 밖)
      {
        result.missing.push(name);
        const bh = builtinHangul()[name];
        result.metrics.push(bh ? { name, missing: true, boldExtra: bh.boldExtra, boldPlain: NON_HANGUL } : { name, missing: true });
      }
      continue;
    }
    result.read.push(name);
    result.metrics.push(...faces.map(({ file, ...metric }) => metric));
  }
  // 한컴 기호 폭은 문서가 쓰는 글꼴과 상관없이 싣는다(spuaMetric)
  const spua = spuaMetric();
  if (spua) result.metrics.push(spua);
  // 설치되지 않은 글꼴(한/글 내장 한컴바탕으로 놓임)의 사적 영역 글자는 Haansoft Batang 글리프다(사본 nv/hp/mk9.py, rd9.py:
  // 휴먼명조, 없는 글꼴 모두 PDF 글꼴 Haansoft Batang, 1736자). 그 폭은 대체 표(fallback-faces.json)의 Haansoft Batang 표다
  const mf = fallbackFaces().missingFace;
  const hb = fallbackFaces().widths[mf.table];
  if (hb) {
    const widths = [];
    for (let code = SPUA_BLOCK[0]; code <= SPUA_BLOCK[1]; code++) widths.push(Math.round(((hb.get(code) ?? 0) * 1024) / 1000));
    while (widths.length && widths[widths.length - 1] === 0) widths.pop();
    if (widths.some((w) => w > 0)) result.metrics.push({ name: mf.name, spua: true, em: 1024, ranges: [[SPUA_BLOCK[0], widths]] });
  }
  // 대상 MS_WORD + 「글꼴에 어울리는 굵기 적용」 문서에서 설치되지 않은 글꼴의 굵은 글자는 한컴바탕 대체의 굵은 얼굴 폭이다
  // (사본 /c/dev/tmp/d11/vhb, vmb/w: 한글 1004/1024em, 「[」 503/1024em. HWP201X 대상이거나 설정이 없으면 보통 폭). 대체 표의
  // 「Haansoft Batang Bold」 를 fallbackBold 항목으로 싣고, 엔진이 그 조건일 때만 쓴다
  const hbb = fallbackFaces().widths[mf.boldTable];
  if (hbb && hbb.size) {
    const codes = [...hbb.keys()].sort((a, b) => a - b);
    const ranges = [];
    for (const code of codes) {
      const w = Math.round((hbb.get(code) * 1024) / 1000);
      const last = ranges[ranges.length - 1];
      if (last && last[0] + last[1].length === code) last[1].push(w);
      else ranges.push([code, [w]]);
    }
    result.metrics.push({ name: mf.name, fallbackBold: true, em: 1024, ranges });
  }
  // 글꼴별 대체 얼굴 대응표(그 글꼴에 없는 글자를 한/글이 그리는 글꼴). 엔진이 font-family 목록 둘째에 넣어 폭과 그리는 글꼴의 출처를 맞춘다
  // 한글 칸 대체 얼굴(라틴 전용 글꼴의 한글. 사본 /c/dev/tmp/d11/vlat: 19개 중 Arial 만 맑은 고딕)
  result.metrics.push({ name: 'fallbackFaces', fallbackFaces: fallbackFaces().faces, hangulFaces: fallbackFaces().hangulFaces });
  return result;
}

/**
 * 이 PC 에 설치된 글꼴 가족(글꼴 목록용). [{ name: 보여 줄 이름(한국어 이름이 있으면 그것), aliases: 다른 이름들 }].
 * 기울임만 있는 얼굴과 이름이 「@」 로 시작하는 세로쓰기 얼굴은 뺀다
 */
export function systemFontFamilies() {
  const byName = new Map();
  for (const face of fontIndex()) {
    const name = face.display;
    if (!name || name.startsWith('@')) continue;
    const entry = byName.get(name) ?? { name, aliases: new Set(), upright: false };
    for (const alias of face.names ?? []) if (alias !== name) entry.aliases.add(alias);
    if (!face.italic) entry.upright = true;
    byName.set(name, entry);
  }
  return [...byName.values()]
    .filter((entry) => entry.upright)
    .map(({ name, aliases }) => ({ name, aliases: [...aliases] }))
    .sort((a, b) => a.name.localeCompare(b.name, 'ko'));
}

/** 폭 표를 엔진 모듈에 등록한다(이미 등록한 것은 엔진이 건너뛴다). 반환: 새로 등록한 얼굴 수 */
export function registerInto(mod, metrics) {
  if (!metrics.length || typeof mod?.registerFontMetrics !== 'function') return 0;
  return mod.registerFontMetrics(JSON.stringify(metrics));
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const file = process.argv[2];
  if (!file) { console.error('사용법: node font-metrics.mjs <문서.hwpx>'); process.exit(2); }
  const dir = process.env.RHWP_ENGINE || path.join(path.dirname(fileURLToPath(import.meta.url)), 'studio-dist', 'node');
  const mod = await import(pathToFileURL(path.join(dir, 'rhwp.js')).href);
  mod.initSync({ module: fs.readFileSync(path.join(dir, 'rhwp_bg.wasm')) });
  const buf = fs.readFileSync(file);
  for (const name of docFontFaces(buf)) {
    const builtin = mod.hasBuiltinFontMetric?.(name);
    if (hftMetrics().get(name)?.fallback) { console.log(`대체 표   ${name}`); continue; }
    if (hftMetrics().has(name)) { console.log(`한/글 실측 ${name}`); continue; }
    if (builtin && !metricsFor(name).length) { console.log(`내장      ${name}`); continue; }
    const faces = metricsFor(name);
    if (!faces.length) { console.log(`못 찾음   ${name}`); continue; }
    for (const f of faces) {
      const hangul = Array.isArray(f.hangul) ? '음절마다 다름' : f.hangul ?? '없음';
      console.log(`파일      ${name}${f.bold ? ' (굵게)' : ''} ← ${path.basename(f.file)}  em ${f.em}, 한글 ${hangul}, 구간 ${f.ranges.length}, 한자 ${f.uniform[0]?.[2] ?? '없음'}`);
    }
  }
  const r = docFontMetrics(buf, mod);
  console.log(`등록 ${registerInto(mod, r.metrics)}개 얼굴 (읽음 ${r.read.length}, 못 찾음 ${r.missing.length})`);
}
