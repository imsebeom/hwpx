"""규칙만으로 표 높이와 문단 위치를 계산해 한/글 저장값과 비교한다. 예외 조건을 넣지 않는다.

    python rule_flow.py [폴더] [--show N]

저장값 가운데 입력으로 쓰는 것: 줄의 textheight, spacing, 줄 수(줄 나눔 결과), cellSz, 여백, 문단 간격.
쓰지 않고 정답으로만 비교하는 것: vertpos, vertsize, 표 sz height.
"""

import glob
import os
import re
import sys
import zipfile
from collections import Counter

from lxml import etree

sys.stdout.reconfigure(encoding="utf-8")
HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
HH = "{http://www.hancom.co.kr/hwpml/2011/head}"


def sgn(v):
    v = int(v)
    return v - (1 << 32) if v >= 1 << 31 else v


class Doc:
    def __init__(self, path):
        z = zipfile.ZipFile(path)
        self.para = {}
        for pp in etree.fromstring(z.read("Contents/header.xml")).iter(HH + "paraPr"):
            m = next((e for e in pp.iter() if e.tag.endswith("margin")), None)
            d = (
                {c.tag.split("}")[1]: sgn(c.get("value", 0)) for c in m}
                if m is not None
                else {}
            )
            self.para[pp.get("id")] = (d.get("prev", 0), d.get("next", 0))
        self.no_adjust = b"doNotAdjustEmptyAnchorLine" in z.read("Contents/header.xml")
        self.brk = {}
        for pp in etree.fromstring(z.read("Contents/header.xml")).iter(HH + "paraPr"):
            b = pp.find(HH + "breakSetting")
            self.brk[pp.get("id")] = dict(b.attrib) if b is not None else {}
        self.char_h = {
            c.get("id"): int(c.get("height", 0))
            for c in etree.fromstring(z.read("Contents/header.xml")).iter(HH + "charPr")
        }
        self.sections = [
            etree.fromstring(z.read(n))
            for n in sorted(z.namelist())
            if re.match(r"Contents/section\d+\.xml", n)
        ]


def lines(p):
    """줄 목록. 어울림 개체 옆 조각은 줄 첫 조각(비트 17)만 센다"""
    return [s for s in p.findall(f"{HP}linesegarray/{HP}lineseg") if int(s.get("flags", "131072")) & 0x20000]


def run_object(e):
    """실행 안 원소가 개체면 그 개체. hp:switch 는 첫 case 의 개체(차트 등)를 본다"""
    if e.find(HP + "pos") is not None:
        return e
    if e.tag == HP + "switch":
        case = e.find(HP + "case")
        if case is not None:
            for c in case:
                if c.find(HP + "pos") is not None:
                    return c
    return None


def objects(p):
    return [o for r in p.findall(HP + "run") for e in r if (o := run_object(e)) is not None]


def obj_height(doc, e):
    """개체 바깥 높이(여백 제외). 표는 다시 재고 나머지는 적힌 값"""
    if e.tag == HP + "tbl":
        return table_height(doc, e)
    return int(e.find(HP + "sz").get("height"))


def caption_extra(doc, e):
    """위아래 캡션이 더하는 높이: 캡션 내용(마지막 줄 뒤 간격 제외) + 간격. 왼쪽, 오른쪽은 높이에 안 들어간다"""
    c = e.find(HP + "caption")
    if c is None or c.get("side", "BOTTOM") not in ("TOP", "BOTTOM"):
        return 0
    h = stack(doc, c.find(HP + "subList").findall(HP + "p"))
    return (h or 0) + int(c.get("gap", 0))


def outer(e):
    om = e.find(HP + "outMargin")
    return (int(om.get("top")), int(om.get("bottom"))) if om is not None else (0, 0)


def line_height(doc, p, seg_idx):
    """줄 높이: 글자처럼 취급 표만 든 줄은 표 + 바깥 여백, 그 밖은 저장 textheight"""
    seg = lines(p)[seg_idx]
    tacs = [
        o
        for o in objects(p)
        if o.find(HP + "pos").get("treatAsChar") == "1" and o.tag == HP + "tbl"
    ]
    th = int(seg.get("textheight"))
    if tacs and seg_idx < len(tacs) and len(lines(p)) == len(tacs):
        t = tacs[seg_idx]
        a, b = outer(t)
        # 줄 높이는 표와 그 줄 글자 크기 중 큰 값이다
        size = max((doc.char_h.get(r.get("charPrIDRef"), 0) for r in p.findall(HP + "run")), default=0)
        return max(obj_height(doc, t) + a + b + caption_extra(doc, t), size)
    return th


def has_text(p):
    """글이나 탭, 줄 바꿈이 하나라도 있는 문단(빈 앵커 판정용)"""
    for r in p.findall(HP + "run"):
        for t in r.findall(HP + "t"):
            if len(t) or (t.text or ""):
                return True
    return False


def stack(doc, paras):
    """문단을 위에서부터 쌓는다. 위아래 배치 개체는 앵커 줄 기준에 놓고, 막힌 줄은 그 바닥으로 내린다.

    반환: (내용 바닥, 마지막 줄 뒤 간격을 뺀 흐름 끝). 줄 배치가 없으면 None
    """
    y = 0
    bottom = 0
    floats = []

    def below(top, h):
        for a, b in sorted(floats):
            if top < b and top + h > a:
                top = b
        return top

    for p in paras:
        prev, nxt = doc.para.get(p.get("paraPrIDRef"), (0, 0))
        segs = lines(p)
        if not segs:
            return None
        # 개체 기준은 문단 위 간격을 뺀 자리다
        anchor = y
        # 빈 문단 첫 줄은 자기 개체에만 비키지 않는다
        empty_anchor = False
        for o in objects(p):
            P = o.find(HP + "pos")
            if P.get("treatAsChar") != "0" or P.get("vertRelTo") != "PARA":
                continue
            a, b = outer(o)
            h = obj_height(doc, o)
            if h is None:
                return None
            wrap = o.get("textWrap", "TOP_AND_BOTTOM")
            if wrap in ("TOP_AND_BOTTOM", "SQUARE") and P.get("flowWithText") == "1":
                off = sgn(P.get("vertOffset"))
                top = max(anchor + max(off, 0), 0)
                if wrap == "SQUARE":
                    # 어울림 개체는 줄을 막지 않아도 칸을 키운다
                    bottom = max(bottom, top + a + h + b)
                    continue
                top = below(top, a + h + b)
                floats.append((top, top + a + h + b))
                bottom = max(bottom, top + a + h + b)
                empty_anchor = not has_text(p)
        for i, s in enumerate(segs):
            h = line_height(doc, p, i)
            if i == 0:
                top = y + prev
                if not (empty_anchor and floats):
                    top = below(top, h)
            else:
                top = below(y, h)
            bottom = max(bottom, top + h)
            y = top + h + int(s.get("spacing"))
        y += nxt
    return bottom


def cell_content(doc, tc):
    """칸 내용 높이. 마지막 줄 뒤 간격은 넣지 않는다"""
    return stack(doc, tc.find(HP + "subList").findall(HP + "p"))


def table_height(doc, t):
    """행을 위에서부터 하나씩 확정한다. 병합 칸의 모자란 몫은 그 칸이 끝나는 행에 붙는다"""
    rows = int(t.get("rowCnt"))
    cs = int(t.get("cellSpacing", 0))
    im = t.find(HP + "inMargin")
    u = 1 if t.get("noAdjust") == "1" else 100
    ends = {}
    for tr in t.findall(HP + "tr"):
        for tc in tr.findall(HP + "tc"):
            a = tc.find(HP + "cellAddr")
            sp = tc.find(HP + "cellSpan")
            r0 = int(a.get("rowAddr"))
            r1 = r0 + int(sp.get("rowSpan")) - 1
            if tc.get("hasMargin") == "1":
                m = tc.find(HP + "cellMargin")
                pad = int(m.get("top")) + int(m.get("bottom"))
            else:
                pad = int(im.get("top")) + int(im.get("bottom"))
            c = cell_content(doc, tc)
            if c is None:
                return None
            need = max(int(tc.find(HP + "cellSz").get("height")), max(u, pad), pad + c)
            ends.setdefault(r1, []).append((r0, need))
    tops = {0: cs}
    y = cs
    for r in range(rows):
        nxt = y + u
        for r0, need in ends.get(r, []):
            nxt = max(nxt, tops[r0] + need + cs)
        tops[r + 1] = nxt
        y = nxt
    return y


def check_tables(files, show):
    st = Counter()
    bad = []
    for f in files:
        d = Doc(f)
        for sec in d.sections:
            for t in sec.iter(HP + "tbl"):
                sz = int(t.find(HP + "sz").get("height"))
                h = table_height(d, t)
                st["표"] += 1
                if h is None:
                    st["줄 없음"] += 1
                    continue
                diff = h - sz
                if abs(diff) <= 10:
                    st["일치"] += 1
                elif (
                    h > sz
                    and t.get("pageBreak") != "NONE"
                    and t.find(HP + "pos").get("treatAsChar") == "0"
                ):
                    st["첫 조각일 수 있음"] += 1
                else:
                    st["다름"] += 1
                    bad.append(
                        (
                            abs(diff),
                            os.path.basename(f)[:4],
                            diff,
                            sz,
                            t.get("rowCnt"),
                            t.get("colCnt"),
                            t.find(HP + "pos").get("treatAsChar"),
                            t.get("pageBreak"),
                        )
                    )
    print("표 높이", dict(st))
    bad.sort(reverse=True)
    hist = Counter()
    for b in bad:
        hist[min(b[0] // 100 * 100, 2000)] += 1
    print("차이 분포(100 단위)", sorted(hist.items())[:12])
    for b in bad[:show]:
        print(" ", b)


def body_height(sec):
    pp = next(sec.iter(HP + "pagePr"))
    m = pp.find(HP + "margin")
    h = int(pp.get("height"))
    if pp.get("landscape") == "NARROWLY":
        h = int(pp.get("width"))
    return h - sum(int(m.get(k)) for k in ("top", "bottom", "header", "footer"))


def para_kind(doc, p):
    ks = []
    for o in objects(p):
        P = o.find(HP + "pos")
        tag = o.tag.split("}")[1]
        ks.append(("글자처럼" if P.get("treatAsChar") == "1" else o.get("textWrap", "?")) + ":" + tag)
    return "+".join(sorted(set(ks))) or ("글" if has_text(p) else "빈")


def check_flow(files, show):
    """문단마다 앞 문단 저장 위치에서 다음 위치를 예측한다(오차가 뒤로 번지지 않게)"""
    st = Counter()
    bad = Counter()
    ex = {}
    for f in files:
        d = Doc(f)
        for sec in d.sections:
            bh = body_height(sec)
            ps = sec.findall(HP + "p")
            floats_bottom = 0
            for a, c in zip(ps, ps[1:]):
                sa, sc = lines(a), lines(c)
                if not sa or not sc:
                    st["줄 없음"] += 1
                    continue
                last = sa[-1]
                pa = doc_para(d, a)
                pc = doc_para(d, c)
                i = len(sa) - 1
                h = line_height(d, a, i)
                end = int(last.get("vertpos")) + h + int(last.get("spacing")) + pa[1]
                pred = end + pc[0]
                # 앞 문단의 위아래 개체 바닥에 막히면 그 아래로
                top0 = int(sa[0].get("vertpos"))
                for o in objects(a):
                    P = o.find(HP + "pos")
                    if P.get("treatAsChar") == "0" and o.get("textWrap") == "TOP_AND_BOTTOM" and P.get("vertRelTo") == "PARA":
                        oa, ob = outer(o)
                        oh = obj_height(d, o)
                        if oh is not None:
                            pred = max(pred, top0 + max(sgn(P.get("vertOffset")), 0) + oa + oh + ob)
                real = int(sc[0].get("vertpos"))
                st["문단"] += 1
                first_h = line_height(d, c, 0)
                forced = c.get("pageBreak") == "1" or c.get("columnBreak") == "1"
                will_break = forced or pred + first_h >= bh
                # 쪽 넘김: 줄 위치가 예측보다 크게 앞으로 돌아갔다
                if real < pred - 10 and real <= int(last.get("vertpos")):
                    key = "쪽 넘김 맞음" if will_break else "쪽 넘김 예측 못함"
                    st[key] += 1
                    if not will_break:
                        k = (para_kind(d, a), para_kind(d, c))
                        bad[("넘김", *k)] += 1
                        ex.setdefault(("넘김", *k), (os.path.basename(f)[:4], pred, real, first_h, bh))
                elif abs(real - pred) <= 10:
                    st["위치 맞음"] += 1
                else:
                    st["위치 다름"] += 1
                    k = (para_kind(d, a), para_kind(d, c))
                    bad[("위치", *k)] += 1
                    ex.setdefault(("위치", *k), (os.path.basename(f)[:4], pred, real, real - pred))
    print("문단 위치", dict(st))
    for k, n in bad.most_common(show):
        print(" ", n, k, ex[k])


def doc_para(d, p):
    return d.para.get(p.get("paraPrIDRef"), (0, 0))


def table_row_tops(doc, t):
    """행 위치 목록. 표 높이와 같은 규칙"""
    rows = int(t.get("rowCnt"))
    cs = int(t.get("cellSpacing", 0))
    im = t.find(HP + "inMargin")
    u = 1 if t.get("noAdjust") == "1" else 100
    ends = {}
    for tr in t.findall(HP + "tr"):
        for tc in tr.findall(HP + "tc"):
            ad = tc.find(HP + "cellAddr")
            r0 = int(ad.get("rowAddr"))
            r1 = r0 + int(tc.find(HP + "cellSpan").get("rowSpan")) - 1
            m = tc.find(HP + "cellMargin") if tc.get("hasMargin") == "1" else im
            pad = int(m.get("top")) + int(m.get("bottom"))
            c = cell_content(doc, tc)
            if c is None:
                return None
            ends.setdefault(r1, []).append((r0, max(int(tc.find(HP + "cellSz").get("height")), max(u, pad), pad + c)))
    tops = [cs]
    for r in range(rows):
        nxt = tops[r] + u
        for r0, need in ends.get(r, []):
            nxt = max(nxt, tops[r0] + need + cs)
        tops.append(nxt)
    return tops


def cell_lines(doc, tc):
    """칸의 줄을 (줄 높이, 뒤 간격, 앞 문단 위 간격) 목록으로. 개체가 든 칸은 None"""
    out = []
    for p in tc.find(HP + "subList").findall(HP + "p"):
        prev, nxt = doc.para.get(p.get("paraPrIDRef"), (0, 0))
        segs = lines(p)
        if not segs:
            return None
        # 칸 안 위아래 개체는 앵커 앞에 흐름 단위로 놓는다. 표는 행 단위로 잘리고 그림은 통째다
        floats = [o for o in objects(p) if o.find(HP + "pos").get("treatAsChar") == "0"]
        if any(o.get("textWrap") != "TOP_AND_BOTTOM" or o.find(HP + "pos").get("vertRelTo") != "PARA" for o in floats):
            return None
        for o in floats:
            oa, ob = outer(o)
            if o.tag == HP + "tbl":
                rows = {}
                for tc in o.iter(HP + "tc"):
                    if tc.getparent().getparent() is not o:
                        continue
                    ad = tc.find(HP + "cellAddr")
                    rows.setdefault(int(ad.get("rowAddr")), 0)
                h = table_height(doc, o)
                if h is None:
                    return None
                # 행 위치를 표 높이 계산과 같은 방식으로 얻는다
                tops = table_row_tops(doc, o)
                if tops is None:
                    return None
                units = [tops[i + 1] - tops[i] for i in range(len(tops) - 1)]
                for i, u in enumerate(units):
                    out.append((u + (oa if i == 0 else 0) + (ob if i == len(units) - 1 else 0), 0, 0))
            else:
                out.append((obj_height(doc, o) + oa + ob, 0, 0))
        for i, sg in enumerate(segs):
            if floats and i == 0 and not has_text(p):
                continue
            out.append(
                (
                    line_height(doc, p, i),
                    int(sg.get("spacing")) + (nxt if i == len(segs) - 1 else 0),
                    prev if i == 0 else 0,
                )
            )
    return out


def split_table(doc, t, room):
    """표를 나눈다. room: 첫 조각에 쓸 수 있는 행 영역 높이. 반환: 조각 높이 목록, 다루지 못하면 None"""
    rows = int(t.get("rowCnt"))
    cs = int(t.get("cellSpacing", 0))
    im = t.find(HP + "inMargin")
    u = 1 if t.get("noAdjust") == "1" else 100
    brk = t.get("pageBreak")
    grid = {}
    for tr in t.findall(HP + "tr"):
        for tc in tr.findall(HP + "tc"):
            a = tc.find(HP + "cellAddr")
            sp = tc.find(HP + "cellSpan")
            if int(sp.get("rowSpan")) != 1:
                return None
            if tc.get("hasMargin") == "1":
                m = tc.find(HP + "cellMargin")
                pad = int(m.get("top")) + int(m.get("bottom"))
            else:
                pad = int(im.get("top")) + int(im.get("bottom"))
            ls = cell_lines(doc, tc)
            if ls is None:
                return None
            grid.setdefault(int(a.get("rowAddr")), []).append(
                {"pad": pad, "lines": ls, "decl": int(tc.find(HP + "cellSz").get("height")), "header": tc.get("header") == "1"}
            )

    def row_need(cells):
        n = u
        for c in cells:
            body = 0
            for i, (h, sp, pv) in enumerate(c["lines"]):
                body += pv + h + (sp if i < len(c["lines"]) - 1 else 0)
            n = max(n, c["pad"] + body, c["decl"], c["pad"])
        return n

    head = 0
    if t.get("repeatHeader") == "1":
        for r in range(rows):
            if any(c["header"] for c in grid.get(r, [])):
                head += row_need(grid[r]) + cs
            else:
                break
    frags = []
    r = 0
    avail = room
    first_frag = True
    while r < rows:
        y = cs + (head if not first_frag else 0)
        start = r
        cut = False
        while r < rows:
            need = row_need(grid[r])
            limit = avail - y - cs - u
            if need <= limit:
                y += need + cs
                r += 1
                continue
            if brk == "TABLE":
                break
            forced = r == start and not first_frag
            placed = 0
            any_line = False
            decl_max = max(c["decl"] for c in grid[r])
            for c in grid[r]:
                lim = limit - c["pad"]
                body = 0
                n = 0
                for h, sp, pv in c["lines"]:
                    if body + pv + h > lim and not (forced and n == 0):
                        break
                    body += pv + h + sp
                    n += 1
                if n:
                    any_line = True
                    last_sp = c["lines"][n - 1][1]
                    placed = max(placed, c["pad"] + body - last_sp)
                c["lines"] = c["lines"][n:]
                c["decl"] = max(c["pad"], c["decl"] - (c["pad"] + body))
            if any_line:
                # 나뉜 행 높이: 놓인 내용과 (칸 선언 높이, 한계 중 작은 값) 가운데 큰 값
                y += max(placed, min(decl_max, limit)) + cs
                cut = True
            break
        if r == start and not cut:
            if first_frag:
                frags.append(0)
                first_frag = False
                avail = None
                return frags  # 첫 조각이 비면 표 전체가 다음 쪽으로(시제품 범위 밖)
            return None
        frags.append(y)
        first_frag = False
        avail = room_next
    return frags


room_next = 0


def check_split(files, show):
    global room_next
    st = Counter()
    ex = []
    for f in files:
        d = Doc(f)
        for sec in d.sections:
            bh = body_height(sec)
            room_next = bh
            for p in sec.findall(HP + "p"):
                segs = lines(p)
                for o in objects(p):
                    if o.tag != HP + "tbl":
                        continue
                    P = o.find(HP + "pos")
                    if P.get("treatAsChar") != "0" or o.get("pageBreak") == "NONE" or not segs:
                        continue
                    sz = int(o.find(HP + "sz").get("height"))
                    h = table_height(d, o)
                    if h is None or h <= sz + 10:
                        continue
                    oa, ob = outer(o)
                    off = max(sgn(P.get("vertOffset")), 0) if P.get("vertRelTo") == "PARA" else 0
                    top = int(segs[0].get("vertpos"))
                    room = bh - 1 - top - off - oa - ob
                    st["나뉜 표"] += 1
                    fr = split_table(d, o, room)
                    if fr is None:
                        st["범위 밖(병합, 칸 안 개체)"] += 1
                        continue
                    if abs(fr[0] - sz) <= 10:
                        st["첫 조각 맞음"] += 1
                    else:
                        st["첫 조각 다름"] += 1
                        ex.append((os.path.basename(f)[:4], "계산", fr[0], "저장", sz, "차", fr[0] - sz, "room", room, o.get("pageBreak"), "조각", len(fr)))
    print("표 나누기", dict(st))
    for e in ex[:show]:
        print(" ", e)


def main():
    args = sys.argv[1:]
    show = int(args[args.index("--show") + 1]) if "--show" in args else 15
    folder = next((a for a in args if not a.startswith("--") and not a.isdigit()), None)
    folder = folder or os.path.join(
        os.path.dirname(__file__), "..", "out", "fresh", "rt"
    )
    files = sorted(glob.glob(os.path.join(folder, "*.hwpx")))
    check_tables(files, 0)
    check_flow(files, 0)
    check_split(files, show)


if __name__ == "__main__":
    main()
