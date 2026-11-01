"""규칙 표 빌더를 타는 표의 비율을 낸다. 쪽 트리를 그리며 나오는 진단(CLAUDE_RTAB)을 모은다.

python exp/table_builder_share.py <exe>
"""

import atexit
import concurrent.futures as cf
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).resolve().parent.parent
OUT = HERE.parent / "out"
EXE = sys.argv[1]


def one(src):
    d = tempfile.mkdtemp(prefix="rendery_")
    atexit.register(shutil.rmtree, d, True)
    r = subprocess.run(
        [EXE, str(src)],
        capture_output=True,
        check=False,
        env={
            **os.environ,
            "CLAUDE_RTAB": "1",
            "CLAUDE_SVG": d,
            "CLAUDE_METRICS_DIR": str(OUT / "metrics"),
        },
    )
    shutil.rmtree(d, True)
    c = Counter()
    for line in r.stderr.decode("utf-8", "replace").splitlines():
        if line.startswith("RTAB "):
            c[line[5:].strip()] += 1
    return c


files = sorted((OUT / "fresh" / "rt").glob("*.hwpx"))
total = Counter()
with cf.ThreadPoolExecutor(8) as ex:
    for c in ex.map(one, files):
        total.update(c)
print("문서", len(files))
for k, v in sorted(total.items()):
    print(k, v)
