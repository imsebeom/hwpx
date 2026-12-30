/**
 * 스킬이 쓸 파이썬을 정한다. install.mjs 가 고른 실행 파일을 ~/.cache/hwpx-skill/python.txt 에 적고,
 * hwpx.mjs 와 editor/cli.mjs 가 그것을 쓴다. 기록이 없으면 PATH 에서 찾는다.
 */
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

export const CACHE = path.join(os.homedir(), '.cache', 'hwpx-skill');
export const PYTHON_FILE = path.join(CACHE, 'python.txt');
const WIN = process.platform === 'win32';
/** 안내에 찍을 실행 명령. Node 를 따로 받은 PC 에서는 hwpx.ps1, hwpx.sh 가 자기 이름을 넘긴다. */
export const SELF = process.env.HWPX_SELF || `node "${path.join(path.dirname(fileURLToPath(import.meta.url)), 'hwpx.mjs')}"`;
// 따로 받은 Node 는 PATH 에 없다. 파이썬 스크립트가 node, npm 을 이름으로 부르므로 앞에 넣는다
if (process.execPath.startsWith(CACHE + path.sep)) process.env.PATH = path.dirname(process.execPath) + path.delimiter + (process.env.PATH ?? '');
// 작업 폴더에 놓인 python.exe 나 lxml.py 를 집지 않게, 찾고 확인하는 일은 스킬 폴더에서 한다
const SAFE = { cwd: path.dirname(fileURLToPath(import.meta.url)), windowsHide: true };

/** install.mjs 가 적어 둔 파이썬. 없거나 지워졌으면 null. */
export function recordedPython() {
  try {
    const p = fs.readFileSync(PYTHON_FILE, 'utf8').trim();
    return p && fs.existsSync(p) ? p : null;
  } catch { return null; }
}

let found;
export const pythonPath = () => recordedPython() || (found ??= findPython() || (WIN ? 'python' : 'python3'));

/** 이 파이썬에서 모듈을 모두 부를 수 있는가. */
export const hasModules = (py, mods) =>
  spawnSync(py, ['-c', `import ${mods.join(', ')}`], { ...SAFE, stdio: 'ignore' }).status === 0;

/**
 * PC 에 깔린 파이썬(3.10 이상)의 실제 경로. 없으면 null.
 * Windows 의 python3 은 Microsoft Store 안내만 띄우는 껍데기일 때가 많아, 이름이 아니라 실행해 본 결과로 고른다.
 */
export function findPython() {
  const names = WIN ? [['py', '-3'], ['python'], ['python3']] : [['python3'], ['python']];
  for (const [cmd, ...args] of names) {
    const code = 'import sys; sys.stdout.reconfigure(encoding="utf-8"); print(sys.executable if sys.version_info >= (3, 10) else "")';
    const r = spawnSync(cmd, [...args, '-c', code], { ...SAFE, encoding: 'utf8' });
    const exe = r.status === 0 ? r.stdout.trim() : '';
    if (exe) return exe;
  }
  return null;
}
