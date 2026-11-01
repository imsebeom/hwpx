"""미주와 다단 사본 실험. 한/글이 저장한 d006 의 머리글 설정만 빌려 작은 문서를 만든다.

    python make_note_probe.py <출력 폴더>

줄 배치 없이 쓴다. 한/글로 다시 저장한 판(resave.py)의 vertpos 와 PDF 를 note_probe_read.py 로 읽는다.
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
HEAD = SEC[: SEC.index("<hp:p ")]
SECPR = re.search(r"<hp:secPr .*?</hp:secPr>", SEC, re.DOTALL).group(0)
LONG = "가나다라마바사아자차카타파하 " * 12


def note_pr(
    sec,
    *,
    above=850,
    below=567,
    between=0,
    place="END_OF_DOCUMENT",
    line="SOLID",
    length="14692344",
):
    def fix(m):
        s = m.group(0)
        s = re.sub(
            r'betweenNotes="\d+" belowLine="\d+" aboveLine="\d+"',
            f'betweenNotes="{between}" belowLine="{below}" aboveLine="{above}"',
            s,
        )
        s = re.sub(r'place="\w+"', f'place="{place}"', s)
        s = re.sub(
            r'<hp:noteLine length="-?\d+" type="\w+"',
            f'<hp:noteLine length="{length}" type="{line}"',
            s,
        )
        return s

    return re.sub(r"<hp:endNotePr>.*?</hp:endNotePr>", fix, sec, flags=re.DOTALL)


def col(n=1, kind="NEWSPAPER", same=True, widths=None, gap=1134):
    if n == 1:
        return '<hp:ctrl><hp:colPr id="" type="NEWSPAPER" layout="LEFT" colCount="1" sameSz="1" sameGap="0"/></hp:ctrl>'
    if same:
        return f'<hp:ctrl><hp:colPr id="" type="{kind}" layout="LEFT" colCount="{n}" sameSz="1" sameGap="{gap}"/></hp:ctrl>'
    inner = "".join(f'<hp:colSz width="{w}" gap="{g}"/>' for w, g in widths)
    return f'<hp:ctrl><hp:colPr id="" type="{kind}" layout="LEFT" colCount="{n}" sameSz="0" sameGap="0">{inner}</hp:colPr></hp:ctrl>'


def note_body(tag, num, text):
    kind = "ENDNOTE" if tag == "endNote" else "FOOTNOTE"
    return (
        f'<hp:ctrl><hp:{tag} number="{num}" suffixChar="41" instId="{1000 + num}">'
        '<hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="TOP" linkListIDRef="0" linkListNextIDRef="0" textWidth="0" textHeight="0" hasTextRef="0" hasNumRef="0">'
        '<hp:p id="0" paraPrIDRef="0" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0"><hp:run charPrIDRef="0">'
        f'<hp:ctrl><hp:autoNum num="{num}" numType="{kind}"><hp:autoNumFormat type="DIGIT" userChar="" prefixChar="" suffixChar=")" supscript="0"/></hp:autoNum></hp:ctrl>'
        f"<hp:t> {text}</hp:t></hp:run></hp:p></hp:subList></hp:{tag}></hp:ctrl>"
    )


def para(text="본문 문단입니다.", *, first="", extra="", page=0, column=0):
    return (
        f'<hp:p id="0" paraPrIDRef="0" styleIDRef="0" pageBreak="{page}" columnBreak="{column}" merged="0">'
        f'<hp:run charPrIDRef="0">{first}<hp:t>{text}</hp:t>{extra}</hp:run></hp:p>'
    )


def table(rows, cols=2, width=20000, row_h=3000, flow=True):
    cells = ""
    for r in range(rows):
        cells += "<hp:tr>"
        for c in range(cols):
            cells += (
                '<hp:tc name="" header="0" hasMargin="0" protect="0" editable="0" dirty="0" borderFillIDRef="1">'
                '<hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="TOP" linkListIDRef="0" linkListNextIDRef="0" textWidth="0" textHeight="0" hasTextRef="0" hasNumRef="0">'
                f'<hp:p id="0" paraPrIDRef="0" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0"><hp:run charPrIDRef="0"><hp:t>칸{r}{c}</hp:t></hp:run></hp:p></hp:subList>'
                f'<hp:cellAddr colAddr="{c}" rowAddr="{r}"/><hp:cellSpan colSpan="1" rowSpan="1"/><hp:cellSz width="{width // cols}" height="{row_h}"/>'
                '<hp:cellMargin left="510" right="510" top="141" bottom="141"/></hp:tc>'
            )
        cells += "</hp:tr>"
    return (
        f'<hp:tbl id="1" zOrder="0" numberingType="TABLE" textWrap="TOP_AND_BOTTOM" textFlow="BOTH_SIDES" lock="0" dropcapstyle="None" pageBreak="CELL" repeatHeader="0" rowCnt="{rows}" colCnt="{cols}" cellSpacing="0" borderFillIDRef="1" noAdjust="0">'
        f'<hp:sz width="{width}" widthRelTo="ABSOLUTE" height="{rows * row_h}" heightRelTo="ABSOLUTE" protect="0"/>'
        f'<hp:pos treatAsChar="0" affectLSpacing="0" flowWithText="{int(flow)}" allowOverlap="0" holdAnchorAndSO="0" vertRelTo="PARA" horzRelTo="PARA" vertAlign="TOP" horzAlign="LEFT" vertOffset="0" horzOffset="0"/>'
        '<hp:outMargin left="0" right="0" top="0" bottom="0"/><hp:inMargin left="510" right="510" top="141" bottom="141"/>'
        f"{cells}</hp:tbl>"
    )


def build(name, sections, **pr):
    """sections: 구역마다 문단 XML 목록. 첫 문단은 secPr 과 단 정의를 앞에 붙인다"""
    secs = []
    for ps, first_col in sections:
        sp = note_pr(SECPR, **pr)
        ps = list(ps)
        ps[0] = ps[0].replace(
            '<hp:run charPrIDRef="0">', f'<hp:run charPrIDRef="0">{sp}{first_col}', 1
        )
        secs.append(HEAD + "".join(ps) + "</hs:sec>")
    with zipfile.ZipFile(OUT / f"{name}.hwpx", "w") as w:
        for info, data in ENTRIES:
            if info.filename == "Contents/section0.xml":
                data = secs[0].encode("utf-8")
            elif info.filename.startswith("Preview/"):
                continue
            elif info.filename == "Contents/header.xml":
                data = re.sub(rb'secCnt="\d+"', f'secCnt="{len(secs)}"'.encode(), data)
            elif info.filename == "Contents/content.hpf" and len(secs) > 1:
                t = data.decode("utf-8")
                t = t.replace(
                    '<opf:item id="section0" href="Contents/section0.xml" media-type="application/xml"/>',
                    "".join(
                        f'<opf:item id="section{k}" href="Contents/section{k}.xml" media-type="application/xml"/>'
                        for k in range(len(secs))
                    ),
                )
                t = t.replace(
                    '<opf:itemref idref="section0" linear="yes"/>',
                    "".join(
                        f'<opf:itemref idref="section{k}" linear="yes"/>'
                        for k in range(len(secs))
                    ),
                )
                data = t.encode("utf-8")
            w.writestr(
                info,
                data,
                compress_type=zipfile.ZIP_STORED
                if info.filename == "mimetype"
                else zipfile.ZIP_DEFLATED,
            )
        for k, s in enumerate(secs[1:], 1):
            w.writestr(
                f"Contents/section{k}.xml",
                s.encode("utf-8"),
                compress_type=zipfile.ZIP_DEFLATED,
            )


def en(k, text="미주 본문."):
    return note_body("endNote", k, text)


def fn(k, text="각주 본문."):
    return note_body("footNote", k, text)


C1 = col(1)
# 미주
build("e01_one", [([para(extra=en(1) if i == 2 else "") for i in range(5)], C1)])
build("e02_three", [([para(extra=en(i + 1) if i < 3 else "") for i in range(5)], C1)])
build(
    "e03_gaps",
    [([para(extra=en(i + 1) if i < 3 else "") for i in range(5)], C1)],
    above=1000,
    below=300,
    between=850,
)
build(
    "e04_nosep",
    [([para(extra=en(i + 1) if i < 3 else "") for i in range(5)], C1)],
    line="NONE",
    length="0",
)
build("e05_fill", [([para(extra=en(i + 1) if i < 3 else "") for i in range(38)], C1)])
build(
    "e06_many",
    [([para(extra=en(i + 1, LONG) if i < 40 else "") for i in range(42)], C1)],
)
build(
    "e07_foot",
    [
        (
            [
                para(extra=(en(1) if i == 1 else fn(1) if i == 3 else ""))
                for i in range(5)
            ],
            C1,
        )
    ],
)
build(
    "e08_docend2",
    [
        ([para("일구역", extra=en(1) if i == 1 else "") for i in range(4)], C1),
        ([para("이구역", extra=en(2) if i == 1 else "") for i in range(4)], C1),
    ],
)
build(
    "e09_secend2",
    [
        ([para("일구역", extra=en(1) if i == 1 else "") for i in range(4)], C1),
        ([para("이구역", extra=en(2) if i == 1 else "") for i in range(4)], C1),
    ],
    place="END_OF_SECTION",
)
build("e10_full", [([para(extra=en(1) if i == 0 else "") for i in range(44)], C1)])
build("e11_empty", [([para("", extra=en(1))], C1)])
build(
    "e12_bigfirst",
    [([para(extra=en(i + 1, LONG * 6) if i < 2 else "") for i in range(30)], C1)],
    between=850,
)
build("e13_table", [([para(extra=en(1)), para(extra=table(3))], C1)])
# 다단
build("c01_two", [([para(LONG) for i in range(45)], col(2))])
build("c02_three", [([para(LONG) for i in range(70)], col(3))])
build("c03_bal", [([para(LONG) for i in range(15)], col(2, "BALANCED_NEWSPAPER"))])
build(
    "c04_change",
    [
        (
            [para(LONG) for i in range(3)]
            + [para(LONG, first=col(2, "BALANCED_NEWSPAPER"))]
            + [para(LONG) for i in range(7)]
            + [para(LONG, first=col(1))]
            + [para(LONG) for i in range(3)],
            C1,
        )
    ],
)
build("c05_break", [([para(column=1 if i == 3 else 0) for i in range(8)], col(2))])
build(
    "c06_diff",
    [
        (
            [para(LONG) for i in range(30)],
            col(2, same=False, widths=[(14000, 1200), (32988, 0)]),
        )
    ],
)
build(
    "c07_table",
    [
        (
            [para() for i in range(20)]
            + [para(extra=table(30, 2, 18000))]
            + [para() for i in range(5)],
            col(2),
        )
    ],
)
build(
    "c08_foot",
    [([para(LONG, extra=fn(i + 1) if i in (2, 8) else "") for i in range(30)], col(2))],
)
build(
    "c09_endnote",
    [([para(LONG, extra=en(i + 1) if i < 3 else "") for i in range(12)], col(2))],
)
build(
    "c10_change_new",
    [
        (
            [para(LONG) for i in range(3)]
            + [para(LONG, first=col(2))]
            + [para(LONG) for i in range(7)]
            + [para(LONG, first=col(1))]
            + [para(LONG) for i in range(3)],
            C1,
        )
    ],
)
build(
    "c11_overflow",
    [
        (
            [para(LONG) for i in range(12)]
            + [para(LONG, first=col(2, "BALANCED_NEWSPAPER"))]
            + [para(LONG) for i in range(30)],
            C1,
        )
    ],
)
build("c12_par", [([para(LONG) for i in range(12)], col(2, "PARALLEL"))])
build(
    "c13_pagebreak",
    [([para(LONG, page=1 if i == 6 else 0) for i in range(12)], col(2))],
)
build("c14_bal3", [([para(LONG) for i in range(22)], col(3, "BALANCED_NEWSPAPER"))])
