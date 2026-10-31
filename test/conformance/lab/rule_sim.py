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
    # 표 전체가 들어가면 나누지 않는다
    if tops[-1] <= first_room + 1:
        return [tops[-1]]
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
    # 병합 묶음의 시작 행
    block_start = list(range(rows))
    for r0, cl in cells.items():
        for c in cl:
            for r in range(r0 + 1, min(r0 + c["rs"], rows)):
                block_start[r] = min(block_start[r], block_start[r0])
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
            if used_in_row:
                # 이어지는 행: 남은 칸 줄과 남은 선언 높이로 다시 잰다
                row_h = u
                for c in cells.get(r, []):
                    if c["rs"] != 1:
                        continue
                    ls = c["lines"] or []
                    body = sum(pv + h + sp for h, sp, pv in ls) - (ls[-1][1] if ls else 0)
                    row_h = max(row_h, c["pad"] + body, c["decl"], c["pad"])
                row_h += cs
            else:
                row_h = tops[r + 1] - tops[r]
            limit = room - y - cs - u
            if row_h - cs <= limit:
                y += row_h
                r += 1
                used_in_row = 0
                continue
            if brk == "TABLE":
                # TABLE 은 병합 묶음 시작까지 되돌려 넘긴다
                while r > start and block_start[r] < r:
                    y -= tops[r] - tops[r - 1]
                    r -= 1
                break
            # 걸친 칸은 다음 조각으로 이어지므로 이 행에서 자를 칸은 한 행 칸뿐이다
            own = [c for c in cells.get(r, []) if c["rs"] == 1]
            if not own or any(c["lines"] is None for c in own):
                break
            placed = 0
            any_line = False
            decl_max = max(c["decl"] for c in own)
            forced = r == start and not first
            for c in own:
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
            if any_line:
                h = max(placed, min(decl_max, limit))
                y += h + cs
                # 이어지는 칸의 선언 높이 = 선언 - 앞 조각 행 높이
                rest = max(c["decl"] for c in own) - h
                for c in own:
                    c["decl"] = max(c["pad"], c["decl"] - h)
                used_in_row = 1
                cut = True
                # 내용이 다 놓였고 남은 선언 높이가 작으면 다음 조각에 이어지지 않는다
                if all(not c["lines"] for c in own) and rest < 1283:
                    r += 1
                    used_in_row = 0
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


def object_lines(p):
    """개체 순서대로 그 개체가 든 줄 번호. 글자 1칸, 컨트롤과 개체 8칸으로 세어 줄 시작과 비교한다"""
    starts = [int(x.get("textpos")) for x in R.lines(p)]
    pos = 0
    out = []
    for r in p.findall(HP + "run"):
        for e in r:
            tag = e.tag.split("}")[1]
            if tag == "t":
                pos += len(e.text or "")
                for c in e:
                    pos += 8 if c.tag.endswith("Mark") else 1
                    pos += len(c.tail or "")
            elif R.run_object(e) is not None:
                line = 0
                for i, st in enumerate(starts):
                    if st <= pos:
                        line = i
                out.append(line)
                pos += 8
            else:
                pos += 8
    return out


def line_notes(p):
    """줄 번호별 본문 각주 목록. 칸 안 각주는 쪽 공간을 차감하지 않으므로 뺀다"""
    starts = [int(x.get("textpos")) for x in R.lines(p)]
    pos = 0
    out = {}
    for r in p.findall(HP + "run"):
        for e in r:
            tag = e.tag.split("}")[1]
            if tag == "t":
                pos += len(e.text or "")
                for c in e:
                    pos += 8 if c.tag.endswith("Mark") else 1
                    pos += len(c.tail or "")
                continue
            if tag == "ctrl":
                for c in e:
                    if c.tag == HP + "footNote":
                        line = 0
                        for i, st in enumerate(starts):
                            if st <= pos:
                                line = i
                        out.setdefault(line, []).append(c)
            # 개체 안 각주도 쪽 공간을 쓴다
            if e.find(HP + "pos") is not None:
                for c in e.iter(HP + "footNote"):
                    line = 0
                    for i, st in enumerate(starts):
                        if st <= pos:
                            line = i
                    out.setdefault(line, []).append(c)
            pos += 8
    return out


def strict_empty(p):
    """글자도 개체도 없고 구역, 단 정의 컨트롤만 있을 수 있는 문단"""
    if R.has_text(p) or R.objects(p):
        return False
    for r in p.findall(HP + "run"):
        for e in r:
            tag = e.tag.split("}")[1]
            if tag in ("t", "secPr"):
                continue
            if tag == "ctrl" and all(c.tag.endswith("colPr") for c in e):
                continue
            return False
    return True


def note_height(doc, n):
    """각주 본문 높이. 마지막 줄 뒤 간격은 넣지 않는다"""
    return R.stack(doc, n.find(HP + "subList").findall(HP + "p")) or 0


def simulate(doc, sec):
    """문서를 쌓아 문단 첫 줄마다 (쪽, 위치) 를 낸다. 순서: 앞 개체에 비키기 → 쪽 끝 판정 → 자기 개체 놓기"""
    bh = R.body_height(sec)
    page = 1
    y = 0
    floats = []
    out = {}
    ps = sec.findall(HP + "p")
    note_used = 0
    after_split = False
    pp = next(sec.iter(HP + "pagePr"))
    mg = pp.find(HP + "margin")
    col_w = int(pp.get("height" if pp.get("landscape") == "NARROWLY" else "width")) - int(mg.get("left")) - int(mg.get("right")) - int(mg.get("gutter", 0))

    carried = []  # 다음 쪽 맨 위에 놓일 개체: (조각 수 - 1, 바닥)
    margin_top = int(mg.get("top")) + int(mg.get("header"))
    paper_h = int(pp.get("width" if pp.get("landscape") == "NARROWLY" else "height"))

    def next_page():
        # 새 쪽: 넘어온 개체가 있으면 맨 위부터 놓는다
        nonlocal page, floats, note_used, y
        page += 1
        floats = []
        squares.clear()
        note_used = 0
        y = 0
        for extra, bot in carried:
            page += extra
            if extra:
                floats = []
            top = floats[-1][1] if floats else 0
            floats.append((top, top + bot))
        carried.clear()

    squares = []  # 줄을 막지 않는 어울림 개체: (위, 아래, 왼쪽, 오른쪽)

    def below(top, h):
        for fa, fb in sorted(floats):
            if top < fb and top + h > fa:
                top = fb
        # 겹치는 어울림 개체를 모두 뺀 빈 띠가 최소 폭보다 좁으면 가장 먼저 끝나는 개체 바닥으로 내린다
        while True:
            hit = sorted((x0, x1, b) for a, b, x0, x1 in squares if top < b and top + h > a)
            if not hit:
                return top
            edge, widest = 0, 0
            for x0, x1, _ in hit:
                widest = max(widest, x0 - edge)
                edge = max(edge, x1)
            if max(widest, col_w - edge) >= 1440:
                return top
            top = min(b for _, _, b in hit)

    sp = next(sec.iter(HP + "footNotePr")).find(HP + "noteSpacing")
    note_first = int(sp.get("aboveLine")) + int(sp.get("belowLine"))
    note_gap = int(sp.get("betweenNotes"))
    note_used = 0

    def note_cost(lst):
        # 첫 각주는 구분선 위아래, 다음부터는 각주 사이 간격을 더한다
        used = note_used
        for n in lst:
            used += (note_gap if used else note_first) + note_height(doc, n)
        return used

    def fits(top, h, lst=()):
        # 각주는 줄을 놓은 뒤 등록하므로 자기 줄 각주는 판정에 넣지 않는다
        return top + h + note_used < bh

    vis = next(sec.iter(HP + "visibility"), None)
    hide_on = vis is not None and vis.get("hideFirstEmptyLine") == "1"
    hidden = {}
    for pi, p in enumerate(ps):
        prev, nxt = doc.para.get(p.get("paraPrIDRef"), (0, 0))
        brk = doc.brk.get(p.get("paraPrIDRef"), {})
        segs = R.lines(p)
        if not segs:
            return None
        # 쪽을 넘겨 나뉜 표 바로 다음 문단의 단 나누기는 쓰지 않는다
        col_break = p.get("columnBreak") == "1" and not after_split
        after_split = False
        if pi and (p.get("pageBreak") == "1" or col_break or brk.get("pageBreakBefore") == "1") and (y > 0 or floats):
            next_page()
        heights = [R.line_height(doc, p, i) for i in range(len(segs))]
        spacing = [int(x.get("spacing")) for x in segs]
        # 줄을 시험으로 놓아 몇 줄이 이 쪽에 드는지 본다
        ty = below(y + prev, heights[0])
        fit = 0
        cur = ty
        notes = line_notes(p)
        seen = []
        for i in range(len(segs)):
            if i:
                cur = below(cur, heights[i])
            seen += notes.get(i, [])
            if not fits(cur, heights[i], seen):
                break
            fit += 1
            cur += heights[i] + spacing[i]
        n = len(segs)
        at_top = y == 0 and not floats
        # 빈 줄 감추기: 안 들어가는 완전히 빈 문단은 쪽마다 둘까지 높이 0 으로 그 쪽에 남는다
        if hide_on and fit == 0 and not at_top and strict_empty(p) and hidden.get(page, 0) < 2:
            hidden[page] = hidden.get(page, 0) + 1
            out[pi] = (page, y + prev, False)
            continue
        move_all = False
        if fit < n and not at_top:
            if brk.get("keepLines") == "1":
                move_all = True
            elif brk.get("widowOrphan") == "1" and (n < 4 or fit <= 1):
                move_all = True
            if fit == 0:
                move_all = True
        # 다음 문단과 함께: 이어진 문단들 뒤 첫 줄이 이 쪽에 안 들면 묶음 처음부터 넘긴다
        if not move_all and not at_top and brk.get("keepWithNext") == "1":
            cur2 = y
            j = pi
            while j < len(ps):
                q = ps[j]
                bq = doc.brk.get(q.get("paraPrIDRef"), {})
                pq, nq = doc.para.get(q.get("paraPrIDRef"), (0, 0))
                sq = R.lines(q)
                if not sq:
                    break
                if bq.get("keepWithNext") != "1":
                    if not fits(cur2 + pq, R.line_height(doc, q, 0)):
                        move_all = True
                    break
                cur2 += pq
                for k, x in enumerate(sq):
                    cur2 += R.line_height(doc, q, k) + int(x.get("spacing"))
                cur2 += nq
                j += 1
        if move_all:
            # 앞 문단이 다음 문단과 함께면 이어진 묶음까지 함께 넘어가지만, 시제품은 줄 위치만 본다
            next_page()
            ty = below(prev, heights[0])
        empty = not R.has_text(p)
        lines_of = object_lines(p)
        tb = {}
        sq = {}
        for oi, o in enumerate(R.objects(p)):
            P = o.find(HP + "pos")
            if P.get("treatAsChar") != "0":
                continue
            wrap = o.get("textWrap", "")
            # 어울림 개체는 양옆 빈 폭이 모두 최소 구간 폭보다 좁으면 줄을 막는다
            if wrap == "SQUARE":
                om = o.find(HP + "outMargin")
                w = int(o.find(HP + "sz").get("width"))
                w += (int(om.get("left")) + int(om.get("right"))) if om is not None else 0
                left = max(R.sgn(P.get("horzOffset")), 0) if P.get("horzAlign") == "LEFT" else col_w - w
                if P.get("horzRelTo") == "PAPER" and P.get("horzAlign") == "LEFT":
                    left -= int(mg.get("left")) + int(mg.get("gutter", 0))
                if max(left, col_w - left - w) < 1440:
                    wrap = "TOP_AND_BOTTOM"
                elif P.get("vertRelTo") == "PARA":
                    sq.setdefault(lines_of[oi], []).append((max(R.sgn(P.get("vertOffset")), 0), int(o.find(HP + "sz").get("height")), left, left + w, *R.outer(o)))
            if wrap == "TOP_AND_BOTTOM":
                tb.setdefault(lines_of[oi], []).append(o)
        out[pi] = (page, ty, False)
        cur = ty
        pushed = False
        for i in range(n):
            base = cur - prev if i == 0 else cur
            for off0, h0, x0, x1, oa, ob in sq.get(i, []):
                squares.append((base + off0, base + off0 + oa + h0 + ob, x0, x1))
            fragmented = False
            own_carried = False
            for o in tb.get(i, []):
                P = o.find(HP + "pos")
                a, b = R.outer(o)
                # 캡션은 개체 바깥 상자에 들어간다
                b += R.caption_extra(doc, o)
                off = max(R.sgn(P.get("vertOffset")), 0)
                rel = P.get("vertRelTo")
                if rel != "PARA":
                    # 쪽 기준 개체는 앵커와 무관하게 놓인다
                    org = -margin_top if rel == "PAPER" else 0
                    area = paper_h if rel == "PAPER" else bh
                    h = R.obj_height(doc, o)
                    if h is None:
                        return None
                    va = P.get("vertAlign")
                    if va == "BOTTOM":
                        org += area - (a + h + b) - 2 * off
                    elif va == "CENTER":
                        org += (area - (a + h + b)) // 2 - off
                    floats.append((org + off, org + off + a + h + b))
                    continue
                top = below(base + off, a + b + 1)
                if o.tag == HP + "tbl" and not carried and sum(x.tag == HP + "tbl" for x in tb[i]) >= 2 and o is not tb[i][0] and top + a + (R.obj_height(doc, o) or 0) + b >= bh:
                    # 함께 앵커된 뒤 표도 쪼개지 않고 다음 쪽으로 간다
                    carried.append((0, a + R.obj_height(doc, o) + b))
                    own_carried = True
                    continue
                if o.tag == HP + "tbl" and carried:
                    # 앞 개체가 다음 쪽으로 넘어갔으면 이 표도 그 아래부터 놓인다
                    ch = sum(x[1] for x in carried)
                    fr = split(doc, o, bh - 1 - ch - a - b, bh - 1 - a - b) if o.get("pageBreak") != "NONE" else None
                    h = R.obj_height(doc, o)
                    if h is None:
                        return None
                    last = h if fr is None else fr[-1]
                    carried.append((0 if fr is None else len(fr) - 1, a + last + b))
                    own_carried = True
                elif o.tag == HP + "tbl":
                    fr = split(doc, o, bh - 1 - top - a - b, bh - 1 - a - b) if o.get("pageBreak") != "NONE" else None
                    h = R.obj_height(doc, o)
                    if h is None:
                        return None
                    if fr is None and top + a + h + b >= bh and top > 0:
                        if P.get("flowWithText") == "1":
                            # 나눌 수 없는 표가 안 들어가면 다음 쪽 맨 위로 간다
                            carried.append((0, a + h + b))
                            own_carried = True
                        else:
                            # 본문과 함께 움직이지 않는 표는 쪽 안으로 올라온다
                            top = max(bh - (a + h + b), 0)
                            floats.append((top, top + a + h + b))
                    elif fr is None or len(fr) == 1:
                        floats.append((top, top + a + (h if fr is None else fr[0]) + b))
                    else:
                        # 앞서 넘어온 개체가 있으면 그 아래에 놓는다
                        page += len(fr) - 2
                        next_page()
                        st = floats[-1][1] if floats and len(fr) == 2 else 0
                        floats = [(0, st + a + fr[-1] + b)]
                        fragmented = True
                        after_split = True
                else:
                    floats.append((top, top + a + int(o.find(HP + "sz").get("height")) + b))
            if own_carried and not empty:
                next_page()
                cur = 0
                if i == 0:
                    out[pi] = (page, 0, False)
            # 앵커 줄만 있는 빈 문단의 첫 줄은 자기 개체에 비키지 않고 제자리에 남는다
            if fragmented:
                cur = floats[-1][1] if i else 0
                pushed = True
                # 빈 앵커 줄이거나 첫 조각이 줄 아래에서 시작하면 줄은 앞쪽에 남는다
                if i == 0 and (
                    (empty and not any(o.find(HP + "pos").get("treatAsChar") == "1" for o in R.objects(p)) and len(tb.get(0, [])) < 2 and not doc.no_adjust)
                    or off >= prev + heights[0]
                ):
                    # 앵커 줄은 앞쪽에 남았다. 새 쪽 커서는 맨 위이고 다음 줄은 조각 바닥에 비킨다(위 간격이 묻힌다)
                    y = 0
                    break
            # 빈 앵커 줄은 자기 개체에 비키지 않는다. 글자처럼 취급 개체가 든 줄은 빈 줄이 아니다
            # 위아래 표가 둘 이상 앵커된 줄도 첫 표 아래로 밀린다
            own_para = len(tb.get(0, [])) < 2 and any(o.find(HP + "pos").get("vertRelTo") == "PARA" for o in tb.get(0, [])) and not any(
                o.find(HP + "pos").get("treatAsChar") == "1" for o in R.objects(p)
            )
            if not (i == 0 and empty and own_para and not doc.no_adjust):
                cur = below(cur, heights[i])
                if i == 0:
                    out[pi] = (page, cur, False)
            if not fits(cur, heights[i], notes.get(i, [])) and (i > 0 or cur > 0):
                next_page()
                cur = 0
                if i == 0:
                    out[pi] = (page, cur, False)
            # 각주는 줄을 놓은 뒤 등록한다
            note_used = note_cost(notes.get(i, []))
            y = cur + heights[i] + spacing[i]
            cur = y
        if pushed and n == 1 and tb.get(0):
            continue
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
        rs = [simulate(d, sec) for sec in d.sections]
        if any(r is None for r in rs):
            st["줄 없음(건너뜀)"] += 1
            continue
        # 구역은 새 쪽에서 시작한다. 문단 번호에 구역을 붙여 함께 센다
        pages = sum(r[0] for r in rs)
        out = {(si, pi): v for si, r in enumerate(rs) for pi, v in r[1].items()}
        truth = {(si, pi): v for si, sec in enumerate(d.sections) for pi, v in stored_pages(sec)[1].items()}
        real = res.get(k, {}).get("pages")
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
            # 표가 쪽을 넘으면 저장값만으로 쪽 번호를 복원할 수 없어 위치만 본다(쪽은 문서 전체 쪽수로)
            if abs(out[pi][1] - v) <= 10:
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
