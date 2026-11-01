"""줄 안 가로 위치를 한/글 PDF 와 대조한다. 줄의 첫 글자와 끝 글자 x 차이를 센다.

python exp/classify_x.py <exe> [문서 수 제한]
"""

import atexit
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
EXE = sys.argv[1]
LIMIT = int(sys.argv[2]) if len(sys.argv) > 2 else 0
JSON_OUT = sys.argv[3] if len(sys.argv) > 3 else ""


def rows(chars):
    r = {}
    for x, y, c in chars:
        if c.strip():
            r.setdefault(round(y, 1), []).append((x, c))
    out = {}
    seen = Counter()
    for _, cs in r.items():
        cs.sort()
        t = "".join(c for _, c in cs)
        if len(t) >= 6:
            seen[t[:6]] += 1
            out[t[:6]] = (cs[0][0], cs[-1][0], len(t))
    return {k: v for k, v in out.items() if seen[k] == 1}


def one(pdf):
    name = pdf.stem
    src = pdf.with_suffix(".hwpx")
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
    res = {"lines": 0, "start": 0, "end": 0, "ex": []}
    if len(svgs) != len(doc):
        shutil.rmtree(d, True)
        return name, None
    for sv, pg in zip(svgs, doc):
        ech = []
        for m in re.finditer(
            r"<text\b([^>]*)>([^<]*)</text>", sv.read_text(encoding="utf-8")
        ):
            xy = text_xy(m.group(1))
            if xy:
                ech.append((xy[0] * 0.75, xy[1] * 0.75, m.group(2)))
        hch = [
            (c["origin"][0], c["origin"][1], c["c"])
            for b in pg.get_text("rawdict")["blocks"]
            for ln in b.get("lines", [])
            for sp in ln["spans"]
            for c in sp["chars"]
        ]
        e, h = rows(ech), rows(hch)
        for k in e.keys() & h.keys():
            if e[k][2] != h[k][2]:
                continue
            res["lines"] += 1
            ds, de = e[k][0] - h[k][0], e[k][1] - h[k][1]
            if abs(ds) > 1:
                res["start"] += 1
            if abs(de) > 1:
                res["end"] += 1
            if (abs(ds) > 1 or abs(de) > 1) and len(res["ex"]) < 3:
                res["ex"].append((k, round(ds, 1), round(de, 1)))
    shutil.rmtree(d, True)
    return name, res


pdfs = sorted((OUT / "fresh" / "rt").glob("*.pdf"))
if LIMIT:
    pdfs = pdfs[:LIMIT]
tot = Counter()
per = []
with cf.ThreadPoolExecutor(8) as ex:
    for name, r in ex.map(one, pdfs):
        if r:
            tot["줄"] += r["lines"]
            tot["시작 1pt 넘음"] += r["start"]
            tot["끝 1pt 넘음"] += r["end"]
            per.append((r["start"] + r["end"], name, r["ex"]))
print(dict(tot))
if JSON_OUT:
    Path(JSON_OUT).write_text(json.dumps({p[1]: (p[0], p[2]) for p in per}, ensure_ascii=False), encoding="utf-8")
for p in sorted(per, reverse=True)[:14]:
    print(p)
