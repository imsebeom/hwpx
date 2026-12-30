/**
 * 스킬이 쓸 파이썬을 정한다. install.mjs 가 고른 실행 파일을 ~/.cache/hwpx-skill/python.txt 에 적고,
 * hwpx.mjs 와 editor/cli.mjs 가 그것을 쓴다. 기록이 없으면 종전처럼 PATH 의 python(Windows) / python3 다.
 */
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';

export const CACHE = path.join(os.homedir(), '.cache', 'hwpx-skill');
export const PYTHON_FILE = path.join(CACHE, 'python.txt');
const WIN = process.platform === 'win32';

/** install.mjs 가 적어 둔 파이썬. 없거나 지워졌으면 null. */
export function recordedPython() {
  try {
    const p = fs.readFileSync(PYTHON_FILE, 'utf8').trim();
    return p && fs.existsSync(p) ? p : null;
  } catch { return null; }
}

export const pythonPath = () => recordedPython() || (WIN ? 'python' : 'python3');

/** 이 파이썬에서 모듈을 모두 부를 수 있는가. */
export const hasModules = (py, mods) =>
  spawnSync(py, ['-c', `import ${mods.join(', ')}`], { stdio: 'ignore', windowsHide: true }).status === 0;

/**
 * PC 에 깔린 파이썬(3.10 이상)의 실제 경로. 없으면 null.
 * Windows 의 python3 은 Microsoft Store 안내만 띄우는 껍데기일 때가 많아, 이름이 아니라 실행해 본 결과로 고른다.
 */
export function findPython() {
  const names = WIN ? [['py', '-3'], ['python'], ['python3']] : [['python3'], ['python']];
  for (const [cmd, ...args] of names) {
    const code = 'import sys; sys.stdout.reconfigure(encoding="utf-8"); print(sys.executable if sys.version_info >= (3, 10) else "")';
    const r = spawnSync(cmd, [...args, '-c', code], { encoding: 'utf8', windowsHide: true });
    const exe = r.status === 0 ? r.stdout.trim() : '';
    if (exe) return exe;
  }
  return null;
}
