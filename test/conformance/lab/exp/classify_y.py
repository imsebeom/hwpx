"""그림 위치 지표의 2pt 넘는 줄을 원인 묶음으로 나눈다.

    python exp/classify_y.py <exe> <결과.json>

한 쪽에서 윗줄과의 차가 1pt 넘게 바뀌는 곳을 「벌어짐」으로 센다. 뒷줄은 그 벌어짐을 물려받은 것이라,
벌어짐 수가 실제로 고칠 원인 수에 가깝다. 벌어짐마다 두 줄 사이(한/글 PDF 기준)에 무엇이 있는지 본다.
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
EXE = sys.argv[1] if len(sys.argv) > 1 else ""


def lines_from_chars(chars):
    rows = {}
    for x, y, c in chars:
        rows.setdefault(round(y, 1), []).append((x, c))
    out = []
    for y, cs in rows.items():
        t = re.sub(r"\s", "", "".join(c for _, c in sorted(cs)))
        if len(t) >= 6:
            out.append((t[:6], y))
    return out


def keyed(lines):
    cnt = Counter(k for k, _ in lines)
    return {k: y for k, y in lines if cnt[k] == 1}


def fit_scale(pairs):
    """엔진 y = a * 한글 y + b. 문서 전체가 축소 인쇄면 a 가 1 에서 벗어난다"""
    n = len(pairs)
    if n < 10:
        return 1.0
    mx = sum(h for _, h in pairs) / n
    my = sum(e for e, _ in pairs) / n
    den = sum((h - mx) ** 2 for _, h in pairs)
    return sum((h - mx) * (e - my) for e, h in pairs) / den if den else 1.0


def between(pg_info, y0, y1):
    lo, hi = min(y0, y1), max(y0, y1)
    if any(a < hi and b > lo for a, b in pg_info["images"]):
        return "그림"
    n = sum(1 for y in pg_info["hlines"] if lo < y < hi)
    if n:
        return "표 괘선"
    return "글줄 사이"


def one(name):
    src = OUT / "fresh" / "rt" / f"{name}.hwpx"
    pdf = OUT / "fresh" / "rt" / f"{name}.pdf"
    if not pdf.exists():
        return name, None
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
    pages = []
    pairs = []
    for i, (sv, pg) in enumerate(zip(svgs, doc)):
        s = sv.read_text(encoding="utf-8")
        ech = []
        for m in re.finditer(r"<text\b([^>]*)>([^<]*)</text>", s):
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
        e, h = keyed(lines_from_chars(ech)), keyed(lines_from_chars(hch))
        rows = sorted((h[k], e[k], k) for k in e.keys() & h.keys())
        pairs += [(ey, hy) for hy, ey, _ in rows]
        info = {"images": [], "hlines": []}
        for im in pg.get_image_info():
            b = im["bbox"]
            info["images"].append((b[1], b[3]))
        for dr in pg.get_drawings():
            r = dr["rect"]
            if r.width > 10 and r.height < 2:
                info["hlines"].append(r.y0)
            elif r.width > 10:
                info["hlines"] += [r.y0, r.y1]
        pages.append((i + 1, rows, info))
    shutil.rmtree(d, True)
    a = fit_scale(pairs)
    n = bad = 0
    jumps = []
    for pno, rows, info in pages:
        prev = None
        prev_h = None
        for hy, ey, k in rows:
            diff = round(ey - hy, 1)
            n += 1
            if abs(diff) > 2.0:
                bad += 1
            if prev is None:
                if abs(diff) > 1.0:
                    jumps.append((pno, k, diff, diff, "쪽 첫 줄"))
            elif abs(diff - prev) > 1.0:
                jumps.append(
                    (pno, k, round(diff - prev, 1), diff, between(info, prev_h, hy))
                )
            prev, prev_h = diff, hy
    return name, {"lines": n, "bad": bad, "scale": round(a, 4), "jumps": jumps}


def main():
    files = sorted(p.stem for p in (OUT / "fresh" / "rt").glob("*.hwpx"))
    res = {}
    with cf.ProcessPoolExecutor(8) as ex:
        for i, (name, r) in enumerate(ex.map(one, files)):
            if r:
                res[name] = r
            if i % 40 == 0:
                print(i, len(files), flush=True)
    Path(sys.argv[2]).write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")

    tot = sum(r["lines"] for r in res.values())
    bad = sum(r["bad"] for r in res.values())
    print(f"문서 {len(res)}, 줄 {tot}, 2pt 넘는 줄 {bad}")
    scaled = {k for k, r in res.items() if abs(r["scale"] - 1) > 0.01}
    print(
        f"축소 인쇄로 보이는 문서(기울기 1% 넘게 벗어남) {len(scaled)}, 그 안의 2pt 넘는 줄 {sum(res[k]['bad'] for k in scaled)}"
    )
    kinds = Counter()
    size = Counter()
    for k, r in res.items():
        if k in scaled:
            continue
        for _, _, step, _, kind in r["jumps"]:
            kinds[kind] += 1
            size[(kind, "2pt 넘음" if abs(step) > 2 else "1~2pt")] += 1
    print("벌어짐 종류", kinds.most_common())
    print("크기별", sorted(size.items()))
    print("줄이 많은 문서")
    for k, r in sorted(res.items(), key=lambda kv: -kv[1]["bad"])[:30]:
        print(
            f"  {k} 나쁜 줄 {r['bad']}/{r['lines']} 기울기 {r['scale']} 벌어짐 {len(r['jumps'])}"
        )
    conc = sorted((r["bad"] for r in res.values()), reverse=True)
    acc = 0
    for i, v in enumerate(conc, 1):
        acc += v
        if i in (5, 10, 20, 40, 80):
            print(f"  상위 {i}개 문서가 {acc}/{bad}")


if __name__ == "__main__":
    main()
