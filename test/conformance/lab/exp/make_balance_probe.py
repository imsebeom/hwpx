"""다단 균형 경계 사본. 시험 높이 증가폭과 건너뛰는 최대 높이를 한/글에서 잰다.

    python make_balance_probe.py <출력 폴더>

s(증가폭): 글 한 줄, 큰 표 B, 작은 표 C. 앞 단에 B 가 들어갈 시험 높이 구간 폭은 일정하고 시작 평균은 B 의 절반씩 움직인다.
B 를 조금씩 바꾸면 B 가 앞 단으로 가는 문서가 주기적으로 나온다. 증가폭 s 면 B 의 주기는 2s 다.
h(건너뜀): 두 줄 문서의 글자 크기를 바꿔 최대 단 높이가 1000 부근을 지나게 한다. 안 건너뛰면 줄이 두 단으로 갈린다.
"""

import atexit
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
scratch = tempfile.mkdtemp(prefix="balprobe_")
atexit.register(shutil.rmtree, scratch, True)
sys.argv[1] = scratch
sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_note_probe as m

m.OUT = out
BAL = m.col(2, "BALANCED_NEWSPAPER")
for b in range(10000, 20001, 200):
    m.build(
        f"s{b}",
        [
            (
                [
                    m.para("글줄"),
                    m.para("", extra=m.table(1, 1, 18000, b)),
                    m.para("", extra=m.table(1, 1, 18000, 2000)),
                ],
                BAL,
            )
        ],
    )
for h in range(360, 411, 5):
    name = f"h{h}"
    m.build(name, [([m.para("글"), m.para("글")], BAL)])
    p = out / f"{name}.hwpx"
    with zipfile.ZipFile(p) as z:
        items = [(i, z.read(i.filename)) for i in z.infolist()]
    with zipfile.ZipFile(p, "w") as w:
        for i, d in items:
            if i.filename == "Contents/header.xml":
                d = re.sub(
                    rb'(<hh:charPr id="0" height=")\d+"',
                    lambda x: x.group(1) + str(h).encode() + b'"',
                    d,
                )
            w.writestr(
                i,
                d,
                compress_type=zipfile.ZIP_STORED
                if i.filename == "mimetype"
                else zipfile.ZIP_DEFLATED,
            )
