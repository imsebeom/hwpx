"""미주, 다단 사본: 엔진 SVG 글줄 위치를 한/글 PDF(note_probe_pdf.py 의 JSON)와 맞댄다.

python note_probe_cmp.py <exe> <사본 폴더> <hancom.json> [접두 ...]
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
EXE, DIR, HAN = sys.argv[1:4]
PICK = sys.argv[4:]
han = json.loads(Path(HAN).read_text(encoding="utf-8"))
METRICS = Path(__file__).resolve().parents[2] / "out" / "metrics"
tmp = tempfile.mkdtemp(prefix="npcmp_")
mdir = Path(tmp) / "m"
mdir.mkdir()
src_m = METRICS / "d006.json"


def lines_of(svg):
    chars = []
    for m in re.finditer(r"<text\b([^>]*)>([^<]*)</text>", svg):
        a, t = m.group(1), m.group(2)
        if not t.strip():
            continue
        tr = re.search(r"translate\(([\d.-]+)[ ,]+([\d.-]+)\)", a)
        x = re.search(r'\bx="([\d.-]+)"', a)
        y = re.search(r'\by="([\d.-]+)"', a)
        if tr:
            chars.append((float(tr.group(1)), float(tr.group(2)), t))
        elif x and y:
            chars.append((float(x.group(1)), float(y.group(1)), t))
    rows = {}
    for c in chars:
        rows.setdefault(round(c[1] * 10), []).append(c)
    out = []
    for v in rows.values():
        v.sort()
        cur = [v[0]]
        for c in v[1:]:
            if c[0] - cur[-1][0] > 60:
                out.append(
                    (
                        round(cur[0][0] * 75),
                        round(cur[0][1] * 75),
                        "".join(k[2] for k in cur)[:6],
                        round(cur[-1][0] * 75),
                    )
                )
                cur = [c]
            else:
                cur.append(c)
        out.append(
            (
                round(cur[0][0] * 75),
                round(cur[0][1] * 75),
                "".join(k[2] for k in cur)[:6],
                round(cur[-1][0] * 75),
            )
        )
    return out


pages_bad = line_bad = line_all = 0
for name in sorted(han):
    if PICK and not any(name.startswith(p) for p in PICK):
        continue
    f = Path(DIR) / f"{name}.hwpx"
    if not f.exists():
        continue
    if src_m.exists():
        shutil.copy(src_m, mdir / f"{name}.json")
    sd = Path(tmp) / name
    sd.mkdir(exist_ok=True)
    subprocess.run(
        [EXE, str(f)],
        env={**os.environ, "CLAUDE_SVG": str(sd), "CLAUDE_METRICS_DIR": str(mdir)},
        capture_output=True,
        check=False,
        timeout=120,
    )
    svgs = sorted(
        sd.rglob("*.svg"),
        key=lambda p: [int(x) for x in re.findall(r"\d+", p.stem)] or [0],
    )
    hp = han[name]
    notes = []
    if len(svgs) != len(hp):
        pages_bad += 1
        notes.append(f"쪽수 {len(svgs)} 대 {len(hp)}")
    for p in range(min(len(svgs), len(hp))):
        mine = lines_of(svgs[p].read_text(encoding="utf-8", errors="ignore"))
        want = hp[p]
        line_all += len(want)
        bad = 0
        first = ""
        # 한/글 조각마다: 같은 기준선에 그 왼쪽에서 시작한 엔진 줄이 있어야 한다
        for w in want:
            if not any(abs(c[1] - w[1]) <= 300 and c[0] <= w[0] + 300 and w[0] <= c[3] + 1500 for c in mine):
                bad += 1
                if not first:
                    near = min(mine, key=lambda c: abs(c[0] - w[0]) + abs(c[1] - w[1]), default=None)
                    first = f"{w[2]} 한글({w[0]},{w[1]}) 엔진 {near[:2] if near else '없음'}"
        # 엔진 줄 시작마다: 같은 기준선이 한/글에 있으면 그 시작 x 에 조각이 있어야 한다. 기준선이 없는 것은 위 첨자 번호다
        for c in mine:
            row = [w for w in want if abs(c[1] - w[1]) <= 300]
            if row and not any(abs(c[0] - w[0]) <= 300 for w in row):
                # 위 첨자가 줄 기준선 근처에 찍히면 그 줄 안쪽이다
                if len(c[2]) > 2:
                    bad += 1
                    if not first:
                        first = f"{c[2]} 엔진({c[0]},{c[1]}) 한글 시작 없음"
        line_bad += bad
        if bad:
            notes.append(f"{p + 1}쪽 틀림 {bad}/{len(want)} {first}")
    print(
        ("DIFF " if notes else "SAME ")
        + name
        + (": " + " | ".join(notes[:3]) if notes else "")
    )
print(f"쪽수 틀림 {pages_bad}, 줄 틀림 {line_bad}/{line_all}")
shutil.rmtree(tmp, ignore_errors=True)
