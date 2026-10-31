"""조판 규칙 사본 실험 2차. d006 의 저장 값을 줄 종류별로 바꾼다.

    python make_rule_probe.py <출력 폴더>

t: 글자처럼 취급 표가 든 줄, x: 글만 있는 본문 줄, c: 칸 안 줄, o: 줄 시작 순서.
"""

import sys
import zipfile
from pathlib import Path

from lxml import etree

HERE = Path(__file__).resolve().parent
SRC = HERE.parent.parent / "out" / "fresh" / "rt" / "d006.hwpx"
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
Z = zipfile.ZipFile(SRC)
RAW = Z.read("Contents/section0.xml")
ENTRIES = [(i.filename, Z.read(i.filename)) for i in Z.infolist()]


def segs(p):
    return p.findall(f"{HP}linesegarray/{HP}lineseg")


def has_tac_table(p):
    return any(
        t.find(HP + "pos").get("treatAsChar") == "1"
        for r in p.findall(HP + "run")
        for t in r.findall(HP + "tbl")
    )


def has_object(p):
    return any(e.find(HP + "pos") is not None for r in p.findall(HP + "run") for e in r)


def bump(seg, attr, d):
    seg.set(attr, str(int(seg.get(attr)) + d))


def save(name, fn):
    root = etree.fromstring(RAW)
    fn(root)
    with zipfile.ZipFile(OUT / f"{name}.hwpx", "w") as w:
        for n, d in ENTRIES:
            if n == "Contents/section0.xml":
                d = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
            if n.startswith("Preview/"):
                continue
            w.writestr(n, d, compress_type=zipfile.ZIP_STORED if n == "mimetype" else zipfile.ZIP_DEFLATED)


def on_body(pred, attr, d):
    def f(root):
        for p in root.findall(HP + "p"):
            if pred(p):
                for s in segs(p):
                    bump(s, attr, d)

    return f


def on_cells(attr, d):
    def f(root):
        for sl in root.iter(HP + "subList"):
            for p in sl.findall(HP + "p"):
                for s in segs(p):
                    bump(s, attr, d)

    return f


def is_text(p):
    return not has_object(p)


save("a00_base", lambda r: None)
for a, d in (("textheight", 500), ("spacing", 300), ("baseline", 300)):
    save(f"t_{a}", on_body(has_tac_table, a, d))
    save(f"x_{a}", on_body(is_text, a, d))
    save(f"c_{a}", on_cells(a, d))
save("c_vertpos", on_cells("vertpos", 1370))
save("c_vertsize", on_cells("vertsize", 1000))


def swap_textpos(root):
    n = 0
    for sl in root.iter(HP + "p"):
        g = segs(sl)
        if len(g) >= 2:
            g[1].set(
                "textpos", "0" if int(g[0].get("textpos")) > 0 else g[1].get("textpos")
            )
            g[0].set("textpos", str(int(g[1].get("textpos")) + 3))
            n += 1
    print("줄 시작 뒤집음", n)


save("o_textpos", swap_textpos)
print(len(list(OUT.glob("*.hwpx"))), "개")
