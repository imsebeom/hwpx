"""Rust 규칙 코어의 표 높이를 파이썬 시제품, 한/글 저장 sz 와 대조한다.

python rule_flow_diff.py <exe> [--show N]
"""

import glob
import os
import subprocess
import sys
from collections import Counter

EXE = sys.argv[1]
SHOW = int(sys.argv[sys.argv.index("--show") + 1]) if "--show" in sys.argv else 20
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
    # 본문 표만(머리말, 각주 안 표는 Rust 쪽 목록에 없다)
    tbls = []

    def walk(t):
        tbls.append(t)
        for tr in t.findall(HP + "tr"):
            for tc in tr.findall(HP + "tc"):
                for p in tc.find(HP + "subList").findall(HP + "p"):
                    for r in p.findall(HP + "run"):
                        for x in r.findall(HP + "tbl"):
                            walk(x)

    for sec in d.sections:
        for p in sec.findall(HP + "p"):
            for r in p.findall(HP + "run"):
                for x in r.findall(HP + "tbl"):
                    walk(x)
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
    if len(rs) != len(tbls):
        st["표 수 다름"] += 1
        bad.append((os.path.basename(f)[:4], "표 수", len(tbls), len(rs)))
        continue
    for i, (t, b) in enumerate(zip(tbls, rs)):
        a = R.table_height(d, t)
        sz = int(t.find(HP + "sz").get("height"))
        st["표"] += 1
        if a == b:
            st["같음"] += 1
            continue
        st["다름"] += 1
        ok_a = a is not None and abs(a - sz) <= 10
        ok_b = b is not None and abs(b - sz) <= 10
        k = (
            "둘 다 sz"
            if ok_a and ok_b
            else "파이썬이 sz"
            if ok_a
            else "Rust 가 sz"
            if ok_b
            else "둘 다 아님"
        )
        st[k] += 1
        bad.append(
            (
                os.path.basename(f)[:4],
                i,
                "py",
                a,
                "rs",
                b,
                "sz",
                sz,
                k,
                t.get("rowCnt"),
                t.get("colCnt"),
                t.find(HP + "pos").get("treatAsChar"),
            )
        )
print(dict(st))
for b in bad[:SHOW]:
    print(b)
