"""개발용: HWPX CELL 표 첫 칸 줄이 들어가는지 볼 때 그 줄의 뒤 줄 간격을 넣지 않는다.

    python apply_first_cut_fit.py [--revert]

근거(사본 실험 make_flow_probe, 25 단위 21개): 칸 글 줄 1700, 줄 간격 1020, 칸 여백 141+141, 바깥 여백 283+283 인
표는 남은 높이 2643 에서 넘어가고 2668 에서 첫 줄을 앞쪽에 둔다(2649 = 1700+282+566+약 100). 세로 정렬은 상관없다(가운데, 맨 위 같음).
엔진은 줄 간격까지 더해 약 3000 을 요구했고, 빈 문단의 가운데 정렬 1×1 표는 따로 통째로 넘겼다.
"""

import sys
from pathlib import Path

SRC = Path.home() / ".claude" / "skills" / "hwpx" / "editor" / ".build" / "rhwp" / "src"
TAG = "[claude-hwpx first-cut-fit]"
EDITS = [
    (
        "renderer/typeset.rs",
        "            let min_content = if first_row_splittable {\n"
        "                mt.min_first_line_height_for_row(0, 0.0) + mt.max_padding_for_row(0)\n",
        f"            let min_content = if first_row_splittable && st.profile.hwpx_container() && table.cells.iter().filter(|c| c.row == 0 && c.row_span == 1).all(|c| c.paragraphs.first().is_some_and(|p| !p.line_segs.is_empty())) {{\n"
        f"                // {TAG} 첫 줄 뒤 간격은 묻지 않고 약 100 HU 를 남긴다(사본 실험 경계 2643~2668)\n"
        "                let first_line = table\n"
        "                    .cells\n"
        "                    .iter()\n"
        "                    .filter(|c| c.row == 0 && c.row_span == 1)\n"
        "                    .filter_map(|c| c.paragraphs.first().and_then(|p| p.line_segs.first()))\n"
        "                    .map(|s| hwpunit_to_px(s.line_height, self.dpi))\n"
        "                    .fold(f64::MAX, f64::min);\n"
        "                first_line + mt.max_padding_for_row(0) + hwpunit_to_px(table.outer_margin_top as i32 + 100, self.dpi)\n"
        "            } else if first_row_splittable {\n"
        "                mt.min_first_line_height_for_row(0, 0.0) + mt.max_padding_for_row(0)\n",
    ),
    (
        "renderer/typeset.rs",
        "        if !table.common.treat_as_char\n"
        "            && table.row_count == 1\n"
        "            && matches!(\n"
        "                table.page_break,\n"
        "                crate::model::table::TablePageBreak::RowBreak\n"
        "            )\n"
        "            && !para_has_stored_line_seg\n"
        "            && !para_has_visible_text(para)\n"
        "            && single_cell_uses_table_padding_center\n",
        "        if !table.common.treat_as_char\n"
        "            && !st.profile.hwpx_container()\n"
        "            && table.row_count == 1\n"
        "            && matches!(\n"
        "                table.page_break,\n"
        "                crate::model::table::TablePageBreak::RowBreak\n"
        "            )\n"
        "            && !para_has_stored_line_seg\n"
        "            && !para_has_visible_text(para)\n"
        "            && single_cell_uses_table_padding_center\n",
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
