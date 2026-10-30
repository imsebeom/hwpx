"""make_flow_probe.py 사본을 한/글로 낸 PDF 와 재저장 XML 을 읽는다.

python flow_probe_read.py <rt 폴더>
"""

import re
import sys
import zipfile
from itertools import pairwise
from pathlib import Path

import fitz

sys.stdout.reconfigure(encoding="utf-8")
RT = Path(sys.argv[1])


def lines(doc):
    out = []
    for i, pg in enumerate(doc):
        rows = {}
        for b in pg.get_text("rawdict")["blocks"]:
            for ln in b.get("lines", []):
                for sp in ln["spans"]:
                    for c in sp["chars"]:
                        rows.setdefault(round(c["origin"][1], 1), []).append(
                            (c["origin"][0], c["c"])
                        )
        for y, cs in sorted(rows.items()):
            t = re.sub(r"\s", "", "".join(c for _, c in sorted(cs)))
            if t:
                out.append((i + 1, y, t))
    return out


base = lines(fitz.open(RT / "a00_base.pdf"))
print("== a 저장 값 변형: 기준 대비 글줄 차")
for f in sorted(RT.glob("a*.pdf")):
    cur = lines(fitz.open(f))
    n = len(fitz.open(f))
    same = sum(1 for a, b in zip(base, cur) if a == b)
    diffs = [
        round(b[1] - a[1], 1)
        for a, b in zip(base, cur)
        if a[0] == b[0] and a[2] == b[2]
    ]
    moved = sum(1 for d in diffs if abs(d) > 0.2)
    print(
        f"{f.stem:22s} 쪽 {n} 줄 {len(cur)}/{len(base)} 같은 줄 {same} 움직인 줄 {moved} 최대 {max(map(abs, diffs), default=0)}"
    )

print("== r 표")
for f in sorted(RT.glob("r*.pdf")):
    d = fitz.open(f)
    ys = sorted(
        {round(x["rect"].y0, 1) for x in d[0].get_drawings() if x["rect"].width > 20}
        | {round(x["rect"].y1, 1) for x in d[0].get_drawings() if x["rect"].width > 20}
    )
    gaps = [round(b - a, 1) for a, b in pairwise(ys)]
    print(f.stem, "쪽", len(d), "가로선 y", ys, "간격", gaps)
    print("   글", [(y, t) for _, y, t in lines(d)][:14])
    x = RT / (f.stem + ".hwpx")
    if x.exists():
        s = zipfile.ZipFile(x).read("Contents/section0.xml").decode("utf8")
        print(
            "   저장 표 sz",
            re.findall(r'<hp:tbl\b[^>]*><hp:sz [^>]*?height="(\d+)"', s),
            "칸",
            re.findall(r'cellSz width="\d+" height="(\d+)"', s),
        )

print("== c 칸 나눔 첫 조각")
for f in sorted(RT.glob("c*.pdf")):
    d = fitz.open(f)
    ls = lines(d)
    print(
        f.stem,
        "쪽",
        len(d),
        "1쪽 칸줄",
        [t for p, _, t in ls if p == 1 and t.startswith("칸줄")],
        "2쪽 첫",
        [(y, t) for p, y, t in ls if p == 2][:1],
    )

print("== b 쪽 끝 맞춤")
for f in sorted(RT.glob("b*.pdf")):
    d = fitz.open(f)
    ls = lines(d)
    s = (
        zipfile.ZipFile(RT / (f.stem + ".hwpx"))
        .read("Contents/section0.xml")
        .decode("utf8")
    )
    seg = re.findall(
        r'<hp:lineseg [^>]*vertpos="(\d+)" vertsize="(\d+)"[^>]*spacing="(\d+)"', s
    )
    print(
        f.stem,
        "쪽",
        len(d),
        [(p, t) for p, _, t in ls if t.startswith("끝줄")],
        "줄",
        seg[-3:],
    )
