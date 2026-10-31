"""문서 전체를 규칙으로만 이어서 쌓아 쪽수와 줄 위치를 한/글 저장값과 대조한다. 저장 vertpos 로 다시 맞추지 않는다.

    python rule_sim.py [--show N] [--ids d001,d002]

입력으로 쓰는 저장값: 줄의 textheight, spacing, 줄 수. 정답으로만 쓰는 것: vertpos, 쪽수(res.json).
"""

import glob
import json
import os
import sys
from collections import Counter

sys.argv, ARGV = ["x"], sys.argv[1:]
import rule_flow as R

HP = R.HP
sys.stdout.reconfigure(encoding="utf-8")


def row_table(doc, t):
    """행마다 (높이, 나눌 수 있는 칸 정보). 병합 칸은 끝나는 행에 모자란 몫으로 들어간다"""
    rows = int(t.get("rowCnt"))
    cs = int(t.get("cellSpacing", 0))
    im = t.find(HP + "inMargin")
    u = 1 if t.get("noAdjust") == "1" else 100
    ends = {}
    cells = {}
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
            c = R.cell_content(doc, tc)
            if c is None:
                return None
            decl = int(tc.find(HP + "cellSz").get("height"))
            need = max(decl, max(u, pad), pad + c)
            ends.setdefault(r1, []).append((r0, need))
            cells.setdefault(r0, []).append(
                {
                    "pad": pad,
                    "decl": decl,
                    "rs": r1 - r0 + 1,
                    "lines": R.cell_lines(doc, tc),
                    "header": tc.get("header") == "1",
                }
            )
    tops = [cs]
    for r in range(rows):
        nxt = tops[r] + u
        for r0, need in ends.get(r, []):
            nxt = max(nxt, tops[r0] + need + cs)
        tops.append(nxt)
    return tops, cells, cs, u


def split(doc, t, first_room, page_room):
    """조각 높이 목록. 첫 원소 0 이면 첫 조각을 놓지 못해 표 전체가 다음 쪽으로 간다"""
    info = row_table(doc, t)
    if info is None:
        return None
    tops, cells, cs, u = info
    rows = len(tops) - 1
    brk = t.get("pageBreak")
    # 머리 행 묶음
    head_end = 0
    if t.get("repeatHeader") == "1":
        while head_end < rows and any(c["header"] for c in cells.get(head_end, [])):
            head_end += 1
    head = tops[head_end] - tops[0] if head_end else 0
    # 병합 묶음: 칸이 걸친 행들은 같은 묶음
    block_end = list(range(1, rows + 1))
    for r0, cl in cells.items():
        for c in cl:
            for r in range(r0, min(r0 + c["rs"], rows)):
                block_end[r] = max(block_end[r], r0 + c["rs"])
    for r in range(rows - 2, -1, -1):
        if block_end[r] > r + 1:
            block_end[r] = max(
                block_end[r], block_end[r + 1] if block_end[r] > r + 1 else 0
            )
    frags = []
    r = 0
    used_in_row = 0  # 나뉜 행에서 앞 조각이 쓴 높이
    room = first_room
    first = True
    guard = 0
    while r < rows:
        guard += 1
        if guard > 2000:
            return None
        y = cs + (head if not first and r >= head_end else 0)
        start = r
        cut = False
        while r < rows:
            row_h = tops[r + 1] - tops[r] - used_in_row
            limit = room - y - cs - u
            if row_h - cs <= limit:
                y += row_h
                r += 1
                used_in_row = 0
                continue
            if brk == "TABLE" or block_end[r] > r + 1 or not cells.get(r):
                break
            all_lines = all(c["lines"] is not None for c in cells[r])
            if not all_lines:
                break
            placed = 0
            any_line = False
            decl_max = max(c["decl"] for c in cells[r])
            forced = r == start and not first
            for c in cells[r]:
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
                    placed = max(placed, c["pad"] + body - c["lines"][n - 1][1])
                c["lines"] = c["lines"][n:]
                c["decl"] = max(c["pad"], c["decl"] - (c["pad"] + body))
            if any_line:
                h = max(placed, min(decl_max, limit))
                y += h + cs
                used_in_row += h
                cut = True
            break
        if r == start and not cut:
            if first:
                # 첫 조각에 아무것도 못 놓음: 다음 쪽에서 다시
                frags.append(0)
                first = False
                room = page_room
                continue
            # 다음 조각에서도 못 놓으면 강제로 놓는다
            y += tops[r + 1] - tops[r]
            r += 1
            used_in_row = 0
        frags.append(y)
        first = False
        room = page_room
    return frags


def simulate(doc, sec):
    """문서를 쌓아 문단 첫 줄마다 (쪽, 위치) 를 낸다"""
    bh = R.body_height(sec)
    page = 1
    y = 0
    floats = []
    out = {}
    for pi, p in enumerate(sec.findall(HP + "p")):
        prev, nxt = doc.para.get(p.get("paraPrIDRef"), (0, 0))
        segs = R.lines(p)
        if not segs:
            return None
        if (
            pi
            and (p.get("pageBreak") == "1" or p.get("columnBreak") == "1")
            and (y > 0 or floats)
        ):
            page += 1
            y = 0
            floats = []
        empty = not R.has_text(p)
        anchor = y + prev
        tb = []
        for o in R.objects(p):
            P = o.find(HP + "pos")
            if (
                P.get("treatAsChar") == "0"
                and o.get("textWrap", "") == "TOP_AND_BOTTOM"
                and P.get("vertRelTo") == "PARA"
            ):
                tb.append(o)
        pushed_page = 0
        for o in tb:
            P = o.find(HP + "pos")
            a, b = R.outer(o)
            off = max(R.sgn(P.get("vertOffset")), 0)
            top = anchor + off
            for fa, fb in sorted(floats):
                if top < fb and top + a + b + 1 > fa:
                    top = fb
            if o.tag == HP + "tbl":
                fr = (
                    split(doc, o, bh - 1 - top - a - b, bh - 1 - a - b)
                    if o.get("pageBreak") != "NONE"
                    else None
                )
                h = R.obj_height(doc, o)
                if h is None:
                    return None
                if fr is None or len(fr) == 1:
                    last = h if fr is None else fr[0]
                    floats.append((top, top + a + last + b))
                else:
                    extra = len(fr) - 1
                    if fr[0] == 0:
                        extra = len(fr) - 1
                    pushed_page += extra
                    floats = [(0, a + fr[-1] + b)]
                    anchor = 0 if not empty else anchor
            else:
                floats.append((top, top + a + int(o.find(HP + "sz").get("height")) + b))
        if pushed_page:
            # 앵커 줄은 앞쪽에 남고 표가 뒤쪽까지 간다. 다음 문단은 마지막 조각 아래에서
            out[pi] = (page, int(segs[0].get("vertpos")), True)
            page += pushed_page
            y = floats[-1][1] if floats else 0
            continue
        for i, s in enumerate(segs):
            h = R.line_height(doc, p, i)
            top = y + (prev if i == 0 else 0)
            if not (i == 0 and empty and tb):
                for fa, fb in sorted(floats):
                    if top < fb and top + h > fa:
                        top = fb
            if top + h >= bh and (y > 0 or i > 0):
                page += 1
                top = prev if i == 0 else 0
                floats = []
            if i == 0:
                out[pi] = (page, top, False)
            y = top + h + int(s.get("spacing"))
        y += nxt
    return page, out


def stored_pages(sec):
    """저장 vertpos 로 문단별 쪽 번호를 복원한다(정답)"""
    page = 1
    last_end = None
    out = {}
    for pi, p in enumerate(sec.findall(HP + "p")):
        for i, s in enumerate(R.lines(p)):
            v = int(s.get("vertpos"))
            # 줄 시작이 앞 줄 시작보다 앞이거나, 둘 다 쪽 맨 위(0)면 새 쪽
            if last_end is not None and (v < last_end or (v == 0 and last_end == 0)):
                page += 1
            last_end = v
            if i == 0:
                out[pi] = (page, v)
    return page, out


def main():
    show = int(ARGV[ARGV.index("--show") + 1]) if "--show" in ARGV else 20
    ids = set(ARGV[ARGV.index("--ids") + 1].split(",")) if "--ids" in ARGV else None
    root = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "out", "fresh"
    )
    res = json.load(open(os.path.join(root, "res.json"), encoding="utf-8"))  # noqa: SIM115
    st = Counter()
    rows = []
    for f in sorted(glob.glob(os.path.join(root, "rt", "*.hwpx"))):
        k = os.path.basename(f)[:-5]
        if ids and k not in ids:
            continue
        d = R.Doc(f)
        if len(d.sections) != 1:
            st["여러 구역(건너뜀)"] += 1
            continue
        sec = d.sections[0]
        r = simulate(d, sec)
        if r is None:
            st["줄 없음(건너뜀)"] += 1
            continue
        pages, out = r
        real = res.get(k, {}).get("pages")
        _, truth = stored_pages(sec)
        st["문서"] += 1
        if pages == real:
            st["쪽수 같음"] += 1
        else:
            st["쪽수 다름"] += 1
        tot = same = 0
        first = None
        for pi, (pg, v) in truth.items():
            if pi not in out:
                continue
            tot += 1
            if out[pi][0] == pg and abs(out[pi][1] - v) <= 10:
                same += 1
            elif first is None:
                first = (pi, "예측", out[pi][:2], "정답", (pg, v))
        st["문단"] += tot
        st["문단 맞음"] += same
        rows.append((same / max(tot, 1), k, pages, real, same, tot, first))
    print(dict(st))
    if st["문단"]:
        print("문단 위치까지 맞음", round(st["문단 맞음"] / st["문단"] * 100, 1), "%")
    rows.sort(key=lambda x: x[0])
    for r in rows[:show]:
        print(" ", round(r[0], 2), r[1], "쪽", r[2], r[3], r[4], "/", r[5], r[6])
    print(
        "완전 일치 문서",
        sum(1 for r in rows if r[0] == 1 and r[2] == r[3]),
        "/",
        len(rows),
    )


if __name__ == "__main__":
    main()
