"""Rust 규칙 조판(쪽, 문단 위치)을 파이썬 시뮬레이션, 한/글 저장값과 대조한다.

python rule_sim_diff.py <exe> [--show N]
"""

import glob
import json
import os
import subprocess
import sys
from collections import Counter

EXE = sys.argv[1]
SHOW = int(sys.argv[sys.argv.index("--show") + 1]) if "--show" in sys.argv else 20
sys.argv = ["x"]
# 대조할 시제품을 환경 변수로 바꿀 수 있다
if os.environ.get("RULE_SIM_MODULE"):
    sys.path.insert(0, os.path.dirname(os.environ["RULE_SIM_MODULE"]))
    S = __import__(os.path.basename(os.environ["RULE_SIM_MODULE"])[:-3]).S
else:
    import rule_sim as S

R = S.R
sys.stdout.reconfigure(encoding="utf-8")
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "fresh")
with open(os.path.join(root, "res.json"), encoding="utf-8") as fp:
    res = json.load(fp)
st = Counter()
bad = []
for f in sorted(glob.glob(os.path.join(root, "rt", "*.hwpx"))):
    k = os.path.basename(f)[:-5]
    d = R.Doc(f)
    if len(d.sections) != 1:
        continue
    r = S.simulate(d, d.sections[0])
    if r is None:
        continue
    py_pages, py_out = r
    o = subprocess.run(
        [EXE, f],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        check=False,
        env={**os.environ, "CLAUDE_RULES": "1"},
    ).stdout
    rs_pages = None
    rs_out = {}
    for ln in o.split("\n"):
        c = ln.split("\t")
        if len(c) >= 3 and c[1] == "RULEP":
            rs_pages = int(c[2])
        elif len(c) >= 5 and c[1] == "RULES":
            rs_out[int(c[2])] = (int(c[3]), int(c[4]))
    st["문서"] += 1
    real = res.get(k, {}).get("pages")
    if rs_pages == real:
        st["Rust 쪽수 = 한글"] += 1
    if py_pages == real:
        st["파이썬 쪽수 = 한글"] += 1
    if rs_pages == py_pages:
        st["쪽수 같음(Rust, 파이썬)"] += 1
    first = None
    for pi, v in py_out.items():
        st["문단"] += 1
        if rs_out.get(pi) == (v[0], v[1]):
            st["문단 같음"] += 1
        elif first is None:
            first = (pi, "py", v[:2], "rs", rs_out.get(pi))
    if first:
        bad.append((k, py_pages, rs_pages, real, first))
print(dict(st))
for b in bad[:SHOW]:
    print(b)
print("다른 문서", len(bad))
