"""조판 가설 사본 실험. 한/글이 저장한 d006 으로 변형 문서를 만든다.

    python make_flow_probe.py <출력 폴더>

ⓐ 실제 문서의 저장 값만 바꾼 판 ⓑ 머리글 설정만 빌려 만든 작은 표 문서.
결과는 measure.py 로 한/글 PDF 를 받아 flow_probe_read.py 로 읽는다.
"""

import re
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent.parent / "out" / "fresh" / "rt" / "d006.hwpx"
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
Z = zipfile.ZipFile(SRC)
ENTRIES = [(i, Z.read(i.filename)) for i in Z.infolist()]
SEC = next(d for i, d in ENTRIES if i.filename == "Contents/section0.xml").decode(
    "utf-8"
)


def save(name, sec):
    with zipfile.ZipFile(OUT / f"{name}.hwpx", "w") as w:
        for info, data in ENTRIES:
            if info.filename == "Contents/section0.xml":
                data = sec.encode("utf-8")
            elif info.filename.startswith("Preview/"):
                continue
            w.writestr(
                info,
                data,
                compress_type=zipfile.ZIP_STORED
                if info.filename == "mimetype"
                else zipfile.ZIP_DEFLATED,
            )


def attr_map(sec, name, fn):
    return re.sub(
        rf'(<hp:lineseg\b[^>]*?\b{name}=")(-?\d+)(")',
        lambda m: m.group(1) + str(fn(int(m.group(2)))) + m.group(3),
        sec,
    )


# ⓐ 저장 값 변형
save("a00_base", SEC)
save("a01_vertpos_shift", attr_map(SEC, "vertpos", lambda v: v + 1370))
save("a02_vertpos_zero", attr_map(SEC, "vertpos", lambda v: 0))
save("a03_vertsize_plus", attr_map(SEC, "vertsize", lambda v: v + 1000))
save("a04_textheight_plus", attr_map(SEC, "textheight", lambda v: v + 500))
save("a05_spacing_plus", attr_map(SEC, "spacing", lambda v: v + 300))
save("a06_baseline_plus", attr_map(SEC, "baseline", lambda v: v + 300))
save("a07_horzsize_minus", attr_map(SEC, "horzsize", lambda v: v - 1))
save(
    "a08_flags_clear",
    attr_map(SEC, "flags", lambda v: v & ~0x20000),
)
save(
    "a09_tblsz_half",
    re.sub(
        r'(<hp:tbl\b[^>]*><hp:sz [^>]*?\bheight=")(\d+)(")',
        lambda m: m.group(1) + str(int(m.group(2)) // 2) + m.group(3),
        SEC,
    ),
)
save(
    "a10_tblsz_double",
    re.sub(
        r'(<hp:tbl\b[^>]*><hp:sz [^>]*?\bheight=")(\d+)(")',
        lambda m: m.group(1) + str(int(m.group(2)) * 2) + m.group(3),
        SEC,
    ),
)

# ⓑ 작은 표 문서: 첫 문단(구역 정의)을 그대로 두고 뒤를 바꾼다
first_end = SEC.index("</hp:p>") + len("</hp:p>")
HEAD = SEC[:first_end]
TAIL = "</hs:sec>"
tbl = re.search(r"<hp:tbl\b[^>]*>", SEC).group(0)
sz = re.search(
    r"<hp:tbl\b[^>]*>(<hp:sz [^>]*/>)(<hp:pos [^>]*/>)(<hp:outMargin [^>]*/>)(<hp:inMargin [^>]*/>)",
    SEC,
)
tc = re.search(r"<hp:tc\b[^>]*>", SEC).group(0)
sublist = re.search(r"<hp:subList\b[^>]*>", SEC).group(0)
PP = re.search(r'<hp:p [^>]*paraPrIDRef="(\d+)"', SEC[first_end:]).group(1)
CP = re.search(r'<hp:run charPrIDRef="(\d+)"><hp:t>', SEC).group(1)
WIDTH = 40000
_id = [100]


def para(text="", extra=""):
    _id[0] += 1
    return (
        f'<hp:p id="{_id[0]}" paraPrIDRef="{PP}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
        f'<hp:run charPrIDRef="{CP}">{extra}<hp:t>{text}</hp:t></hp:run></hp:p>'
    )


def cell(col, row, cs, rs, w, h, paras):
    return (
        f"{tc}{sublist}{''.join(paras)}</hp:subList>"
        f'<hp:cellAddr colAddr="{col}" rowAddr="{row}"/><hp:cellSpan colSpan="{cs}" rowSpan="{rs}"/>'
        f'<hp:cellSz width="{w}" height="{h}"/>'
        f'<hp:cellMargin left="510" right="510" top="141" bottom="141"/></hp:tc>'
    )


def table(rows, nrow, ncol, height, tac=False, brk="CELL"):
    t = re.sub(r'rowCnt="\d+"', f'rowCnt="{nrow}"', tbl)
    t = re.sub(r'colCnt="\d+"', f'colCnt="{ncol}"', t)
    t = re.sub(r'pageBreak="\w+"', f'pageBreak="{brk}"', t)
    t = re.sub(r'repeatHeader="\d"', 'repeatHeader="0"', t)
    s = re.sub(r'\bwidth="\d+"', f'width="{WIDTH}"', sz.group(1))
    s = re.sub(r'\bheight="\d+"', f'height="{height}"', s)
    p = re.sub(r'treatAsChar="\d"', f'treatAsChar="{int(tac)}"', sz.group(2))
    p = re.sub(r'textWrap="\w+"', 'textWrap="TOP_AND_BOTTOM"', p)
    body = "".join(f"<hp:tr>{''.join(r)}</hp:tr>" for r in rows)
    x = t + s + p + sz.group(3) + sz.group(4) + body + "</hp:tbl>"
    return para("", x)


def doc(name, *blocks):
    save(name, HEAD + "".join(blocks) + TAIL)


W2 = WIDTH // 2
LINE = "가나다라마바사아자차 카타파하가나다라 "
# 병합 칸 모자란 몫: 왼쪽 3행 병합에 긴 글, 오른쪽 한 행씩
long_ = [para(f"병합칸{i}") for i in range(9)]
doc(
    "r01_span_short",
    table(
        [
            [cell(0, 0, 1, 3, W2, 900, long_), cell(1, 0, 1, 1, W2, 300, [para("R0")])],
            [cell(1, 1, 1, 1, W2, 300, [para("R1")])],
            [cell(1, 2, 1, 1, W2, 300, [para("R2")])],
        ],
        3,
        2,
        900,
    ),
    para("표뒤글"),
)
# 끝나는 칸이 없는 행: 가운데 행의 모든 칸이 걸침
doc(
    "r02_span_empty_row",
    table(
        [
            [
                cell(0, 0, 1, 2, W2, 600, [para("왼A"), para("왼B")]),
                cell(1, 0, 1, 3, W2, 900, [para(f"오{i}") for i in range(6)]),
            ],
            [],
            [cell(0, 2, 1, 1, W2, 300, [para("왼C")])],
        ],
        3,
        2,
        900,
    ),
    para("표뒤글"),
)
# 표 sz 가 칸 합보다 큰 표(모든 열 합 같음). 한/글이 마지막 행을 키우는가(c22 규칙)
for name, h in (("r03_sz_equal", 3000), ("r04_sz_large", 9000), ("r05_sz_small", 500)):
    doc(
        name,
        table(
            [
                [
                    cell(0, 0, 1, 1, W2, 1500, [para("A")]),
                    cell(1, 0, 1, 1, W2, 1500, [para("B")]),
                ],
                [
                    cell(0, 1, 1, 1, W2, 1500, [para("C")]),
                    cell(1, 1, 1, 1, W2, 1500, [para("D")]),
                ],
            ],
            2,
            2,
            h,
        ),
        para("표뒤글"),
    )
    # 글자처럼 취급 판도
    doc(
        name + "_tac",
        table(
            [
                [
                    cell(0, 0, 1, 1, W2, 1500, [para("A")]),
                    cell(1, 0, 1, 1, W2, 1500, [para("B")]),
                ],
                [
                    cell(0, 1, 1, 1, W2, 1500, [para("C")]),
                    cell(1, 1, 1, 1, W2, 1500, [para("D")]),
                ],
            ],
            2,
            2,
            h,
            tac=True,
        ),
        para("표뒤글"),
    )


# 칸 나눔 첫 조각 최소 높이: 윗 표로 남은 자리를 조절하고 CELL 표 칸 글 여러 줄
def filler(h):
    return table([[cell(0, 0, 1, 1, WIDTH, h, [para("채움")])]], 1, 1, h, tac=True)


BODY = 84186 - 5668 - 4252 - 2834 - 2834
HEADROOM = 3300  # 첫 문단 + 채움 표 바깥 여백
for gap in (1500, 2000, 2500, 3000, 3500, 4000, 5000):
    lines = [para(f"칸줄{i}") for i in range(12)]
    doc(
        f"c{gap:05d}",
        filler(BODY - HEADROOM - gap),
        table([[cell(0, 0, 1, 1, WIDTH, 300, lines)]], 1, 1, 300),
    )

# 쪽 끝 맞춤 경계: 채움 표 높이를 조금씩 바꿔 뒤 글이 넘어가는 자리
for d in range(-8, 9, 2):
    doc(f"b{d + 100:03d}", filler(BODY - HEADROOM - 4000 + d * 50), para("끝줄A"), para("끝줄B"))

print(len(list(OUT.glob("*.hwpx"))), "개")
