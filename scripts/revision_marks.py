"""남이 고쳐 보낸 hwpx 의 교정 표시(취소선, 색 글자)를 문단별로 뽑는다.

글자만 뽑아 원본과 비교하면 취소선 글자도 「남아 있는 글」로 읽혀, 지우라는 표시를 놓치고
겹친 문장을 손으로 짐작해 고치게 된다(2026-12-08 가이드북 2부 7장 보완본에서 취소선 4곳, 빨간 글 1곳을 놓쳤다).
교정본을 반영하기 전에 이것부터 돌린다.

사용:
    python revision_marks.py 교정본.hwpx            # 표시가 있는 문단을 ~~지움~~ <<더함>> 으로
    python revision_marks.py 교정본.hwpx --intended  # 취소선을 뺀 「의도한 본문」 전체 (원본과 diff 용)
    python revision_marks.py 교정본.hwpx --black "#000000,#FFFFFF"  # 표시로 보지 않을 색(기본: 검정, 흰색)
"""

import argparse
import re
import sys
import zipfile

from lxml import etree

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
HH = "{http://www.hancom.co.kr/hwpml/2011/head}"


def char_marks(z, black):
    """charPr id → (취소선 여부, 색). 표시가 없는 글자 모양은 넣지 않는다."""
    head = etree.fromstring(z.read("Contents/header.xml"))
    marks = {}
    for cp in head.iter(HH + "charPr"):
        st = cp.find(HH + "strikeout")
        strike = st is not None and st.get("shape", "NONE") != "NONE"
        color = (cp.get("textColor") or "#000000").upper()
        if strike or color not in black:
            marks[cp.get("id")] = (strike, color)
    return marks


def in_memo(el):
    return any(etree.QName(a).localname == "fieldBegin" for a in el.iterancestors())


def leaf_paras(root):
    """표 칸 안까지 포함해 글을 직접 담은 문단만(메모 본문 제외)."""
    for p in root.iter(HP + "p"):
        if in_memo(p):
            continue
        if any(q is not p for q in p.iter(HP + "p")):
            continue
        yield p


def render(p, marks, intended):
    out, marked = [], False
    for r in p.findall(HP + "run"):
        t = "".join(x.text or "" for x in r.findall(HP + "t"))
        if not t:
            continue
        m = marks.get(r.get("charPrIDRef"))
        if m and m[0]:
            marked = True
            if not intended:
                out.append(f"~~{t}~~")
        elif m:
            marked = True
            out.append(t if intended else f"<<{t}>>")
        else:
            out.append(t)
    return "".join(out), marked


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("hwpx")
    ap.add_argument("--intended", action="store_true", help="취소선을 뺀 본문 전체")
    ap.add_argument(
        "--black", default="#000000,#FFFFFF", help="표시로 보지 않을 글자색"
    )
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    black = {c.strip().upper() for c in a.black.split(",")}
    z = zipfile.ZipFile(a.hwpx)
    marks = char_marks(z, black)
    colors = sorted({c for _, c in marks.values()})
    if not a.intended:
        print(f"표시 글자 모양 {len(marks)}개, 색 {colors}")
    n = 0
    for name in sorted(
        x for x in z.namelist() if re.match(r"Contents/section\d+\.xml$", x)
    ):
        root = etree.fromstring(z.read(name))
        for i, p in enumerate(leaf_paras(root)):
            text, marked = render(p, marks, a.intended)
            if a.intended:
                if text.strip():
                    print(text.strip())
            elif marked:
                n += 1
                print(f"[{name[9:-4]} #{i}] {text.strip()}")
    if not a.intended:
        print(
            f"\n표시가 있는 문단 {n}개. ~~지움~~ <<더함>>(색 글자). 제목, 상자 머리의 흰 글자는 --black 기본값으로 뺐다."
        )


if __name__ == "__main__":
    main()
