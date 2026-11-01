"""사본 폴더의 한/글 PDF 를 줄 위치(HWPUNIT, 용지 왼쪽 위 기준) JSON 으로 옮긴다.

python note_probe_pdf.py <폴더> <출력.json>
"""

import glob
import json
import sys
from pathlib import Path

import pymupdf

sys.stdout.reconfigure(encoding="utf-8")
out = {}
for f in sorted(glob.glob(sys.argv[1] + "/*.pdf")):
    pages = []
    for pg in pymupdf.open(f):
        # 축소 인쇄 없음: 1pt = 100 HWPUNIT
        sx = 59528 / pg.rect.width
        sy = 84186 / pg.rect.height
        rows = []
        for b in pg.get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                sp = ln["spans"]
                t = "".join(s["text"] for s in sp).strip()
                if t:
                    o = sp[0]["origin"]
                    rows.append([round(o[0] * sx), round(o[1] * sy), t[:6]])
        pages.append(rows)
    out[Path(f).stem] = pages
Path(sys.argv[2]).write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
print(len(out))
