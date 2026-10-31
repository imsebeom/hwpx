"""어긋난 글줄을 괘선 대조로 나눈다: 줄 바로 위 괘선도 같이 어긋나면 행 높이나 표 위치, 같으면 칸 안 글 위치.

python exp/classify_rules.py <exe> <classify_y 결과 json>
"""

import atexit
import bisect
import concurrent.futures as cf
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

import fitz

from svgpos import text_xy

sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).resolve().parent.parent
OUT = HERE.parent / "out"
EXE = sys.argv[1] if len(sys.argv) > 1 else ""


def text_rows(chars):
    rows = {}
    for x, y, c in chars:
        rows.setdefault(round(y, 1), []).append((x, c))
    out = {}
    for y, cs in rows.items():
        t = re.sub(r"\s", "", "".join(c for _, c in sorted(cs)))
        if len(t) >= 6:
            out.setdefault(t[:6], []).append(y)
    return {k: v[0] for k, v in out.items() if len(v) == 1}


def above(rules, y):
    i = bisect.bisect_left(rules, y)
    return rules[i - 1] if i else None


def one(name):
    src = OUT / "fresh" / "rt" / f"{name}.hwpx"
    pdf = OUT / "fresh" / "rt" / f"{name}.pdf"
    d = tempfile.mkdtemp(prefix="rendery_")
    atexit.register(shutil.rmtree, d, True)
    subprocess.run(
        [EXE, str(src)],
        capture_output=True,
        check=False,
        env={**os.environ, "CLAUDE_SVG": d, "CLAUDE_METRICS_DIR": str(OUT / "metrics")},
    )
    svgs = sorted(Path(d).glob("*.svg"), key=lambda p: int(p.stem))
    doc = fitz.open(pdf)
    if len(svgs) != len(doc):
        shutil.rmtree(d, True)
        return name, None
    res = Counter()
    samples = {}
    for i, (sv, pg) in enumerate(zip(svgs, doc)):
        s = sv.read_text(encoding="utf-8")
        ech = []
        for m in re.finditer(r"<text\b([^>]*)>([^<]*)</text>", s):
            xy = text_xy(m.group(1))
            if xy:
                ech.append((xy[0], xy[1] * 0.75, m.group(2)))
        hch = [
            (c["origin"][0], c["origin"][1], c["c"])
            for b in pg.get_text("rawdict")["blocks"]
            for ln in b.get("lines", [])
            for sp in ln["spans"]
            for c in sp["chars"]
        ]
        e, h = text_rows(ech), text_rows(hch)
        er = sorted(
            {
                round(float(v) * 0.75, 1)
                for v in re.findall(r'<line [^>]*y1="([\d.]+)"', s)
            }
        )
        hr = sorted(
            {
                round(y, 1)
                for dr in pg.get_drawings()
                for r in [dr["rect"]]
                if r.width > 8
                for y in (r.y0, r.y1)
            }
        )
        for k in e.keys() & h.keys():
            diff = e[k] - h[k]
            if abs(diff) <= 2:
                continue
            ea, ha = above(er, e[k]), above(hr, h[k])
            if ea is None or ha is None or h[k] - ha > 400:
                kind = "괘선 없음"
            else:
                r = ea - ha
                if abs(r) <= 1:
                    kind = "괘선 같음(칸 안 글 위치)"
                elif abs(r - diff) <= 1:
                    kind = "괘선도 같이(행 높이, 표 위치)"
                else:
                    kind = "괘선 다르게"
            res[kind] += 1
            samples.setdefault(kind, []).append((i + 1, k, round(diff, 1)))
    shutil.rmtree(d, True)
    return name, (res, samples)


def main():
    prev = json.load(open(sys.argv[2], encoding="utf-8"))  # noqa: SIM115
    names = sorted(k for k, v in prev.items() if v["bad"])
    tot = Counter()
    bydoc = {}
    with cf.ProcessPoolExecutor(8) as ex:
        for name, r in ex.map(one, names):
            if not r:
                continue
            tot.update(r[0])
            bydoc[name] = r
    print(tot.most_common())
    for kind in tot:
        rows = sorted(
            ((v[0][kind], k) for k, v in bydoc.items() if v[0][kind]), reverse=True
        )[:12]
        print(kind)
        for n, k in rows:
            print("  ", k, n, bydoc[k][1][kind][:3])


if __name__ == "__main__":
    main()
