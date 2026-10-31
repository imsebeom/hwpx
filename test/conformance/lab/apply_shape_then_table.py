"""개발용: 글자처럼 취급 도형 문단 바로 뒤 표를 도형 줄의 뒤 간격만큼 내린다.

    python apply_shape_then_table.py [--revert]

근거: d334 3쪽 도형 줄 위치 0 높이 3327 간격 780, 다음 표 문단 저장 위치 4107. 한/글 표 위 선은 쪽 위 + 41pt, 엔진은 33pt.
쪽마다 표 전체가 7.8pt 올라와 그 쪽 글줄이 모두 어긋났다. 한/글 저장 위치와 같은 곳으로 맞춘다.
"""

import sys
from pathlib import Path

SRC = Path.home() / ".claude" / "skills" / "hwpx" / "editor" / ".build" / "rhwp" / "src"
TAG = "[claude-hwpx shape-then-table]"
EDITS = [
    (
        "renderer/layout.rs",
        (
            "            let item_is_paragraph = matches!(\n"
            "                item,\n"
            "                PageItem::FullParagraph { .. } | PageItem::PartialParagraph { .. }\n"
            "            );\n"
            "            if item_is_paragraph {\n"
            "                if let Some((bottom_y, anchor_first_vpos)) = pending_topbottom_post_jump.take() {\n"
        ),
        (
            f"            // {TAG} 도형 줄 뒤 간격은 다음 표 앞에서 더한다(d334)\n"
            "            if self.profile.get().hwpx_container() && item_ordinal > 0 {\n"
            "                if let (PageItem::Table { para_index, .. }, PageItem::Shape { para_index: shape_para, .. }) =\n"
            "                    (item, &col_content.items[item_ordinal - 1])\n"
            "                {\n"
            "                    let shape_spacing = paragraphs.get(*shape_para).and_then(|p| p.line_segs.last()).map_or(0, |s| s.line_spacing);\n"
            "                    // 쪽 맨 위에서 저장 위치까지 정확히 그 간격만 모자랄 때만\n"
            "                    let stored_target = paragraphs.get(*para_index).and_then(|p| p.line_segs.first()).map(|s| col_area.y + hwpunit_to_px(s.vertical_pos, self.dpi));\n"
            "                    let shape_at_top = paragraphs.get(*shape_para).and_then(|p| p.line_segs.first()).is_some_and(|s| s.vertical_pos == 0);\n"
            "                    let spacing_px = hwpunit_to_px(shape_spacing, self.dpi);\n"
            "                    if *para_index == *shape_para + 1\n"
            "                        && shape_spacing > 0\n"
            "                        && shape_at_top\n"
            "                        && stored_target.is_some_and(|t| (t - y_offset - spacing_px).abs() <= 1.0)\n"
            "                    {\n"
            "                        y_offset += spacing_px;\n"
            "                    }\n"
            "                }\n"
            "            }\n"
            "            let item_is_paragraph = matches!(\n"
            "                item,\n"
            "                PageItem::FullParagraph { .. } | PageItem::PartialParagraph { .. }\n"
            "            );\n"
            "            if item_is_paragraph {\n"
            "                if let Some((bottom_y, anchor_first_vpos)) = pending_topbottom_post_jump.take() {\n"
        ),
    ),
]


def main():
    revert = "--revert" in sys.argv
    for rel, a, b in EDITS:
        p = SRC / rel
        raw = p.read_bytes().decode("utf-8")
        nl = "\r\n" if "\r\n" in raw else "\n"
        s = raw.replace("\r\n", "\n")
        x, y = (b, a) if revert else (a, b)
        assert s.count(x) == 1, x[:60]
        p.write_bytes(s.replace(x, y).replace("\n", nl).encode("utf-8"))
    print("되돌림" if revert else "적용")


if __name__ == "__main__":
    main()
