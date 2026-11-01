"""사본 실험 저장본을 읽는다. 문단마다 첫 줄 vertpos, horzpos, horzsize, 칸 안 미주 줄 위치

python note_probe_read.py <저장본 폴더>
"""

import glob
import re
import sys
import zipfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
A = re.compile(
    r'<hp:lineseg textpos="(-?\d+)" vertpos="(-?\d+)" vertsize="(-?\d+)" textheight="(-?\d+)" baseline="(-?\d+)" spacing="(-?\d+)" horzpos="(-?\d+)" horzsize="(-?\d+)"'
)

for f in sorted(glob.glob(sys.argv[1] + "/*.hwpx")):
    z = zipfile.ZipFile(f)
    print("==", Path(f).stem)
    for n in sorted(
        x for x in z.namelist() if re.match(r"Contents/section\d+\.xml", x)
    ):
        x = z.read(n).decode("utf-8", "ignore")
        # 미주 본문을 떼어 낸다
        notes = re.findall(r"<hp:endNote .*?</hp:endNote>", x, re.DOTALL)
        body = re.sub(r"<hp:(endNote|footNote) .*?</hp:\1>", "", x, flags=re.DOTALL)
        rows = []
        for m in re.finditer(r"<hp:p .*?</hp:p>", body, re.DOTALL):
            ls = A.findall(m.group(0))
            rows.append([(int(a[1]), int(a[6]), int(a[7])) for a in ls])
        print(" ", n[9:17], "문단", len(rows))
        print(
            "  본문",
            " ".join(
                f"{r[0][0]}@{r[0][1]}" + (f"+{len(r) - 1}" if len(r) > 1 else "")
                if r
                else "-"
                for r in rows
            ),
        )
        for k, t in enumerate(notes):
            ls = A.findall(t)
            print(
                "  미주",
                k,
                [(int(a[1]), int(a[2]), int(a[5]), int(a[6])) for a in ls][:6],
                "줄",
                len(ls),
            )
