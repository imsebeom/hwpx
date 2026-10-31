"""Rust 규칙 코어의 표 높이를 파이썬 시제품과 대조한다.

python rule_flow_diff.py <exe>
"""

import glob
import os
import subprocess
import sys
from collections import Counter

EXE = sys.argv[1]
sys.argv = ["x"]
import rule_flow as R

HP = R.HP
sys.stdout.reconfigure(encoding="utf-8")
root = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "out", "fresh", "rt"
)
st = Counter()
bad = []
for f in sorted(glob.glob(os.path.join(root, "*.hwpx"))):
    d = R.Doc(f)
    py = [R.table_height(d, t) for sec in d.sections for t in sec.iter(HP + "tbl")]
    o = subprocess.run(
        [EXE, f],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        check=False,
        env={**os.environ, "CLAUDE_RULEH": "1"},
    ).stdout
    rs = [x.split("\t")[2] for x in o.split("\n") if "\tRULEH\t" in x]
    rs = [None if v == "-" else int(v) for v in rs]
    st["문서"] += 1
    if len(rs) != len(py):
        st["표 수 다름"] += 1
        bad.append((os.path.basename(f)[:4], "표 수", len(py), len(rs)))
        continue
    for i, (a, b) in enumerate(zip(py, rs)):
        st["표"] += 1
        if a == b:
            st["같음"] += 1
        else:
            st["다름"] += 1
            bad.append((os.path.basename(f)[:4], i, a, b))
print(dict(st))
for b in bad[:20]:
    print(b)
