"""개발용: 쪽을 넘어 나뉜 위아래 배치 표가 끝난 뒤에는 그 문단의 아래 간격을 더하지 않는다(HWPX).

    python apply_float_tail_spacing.py [--revert]

근거: d089 4쪽 표 바닥 393.9pt, 다음 문단 저장 위치도 그 자리(문단 아래 500 없음). 엔진은 5pt 아래로 내려 그 쪽 표들이 모두 밀렸다.
d189 2쪽도 같고(1200), 그 때문에 다음 제목이 쪽에 안 들어간다고 보았다. 조판과 그리기 양쪽을 고친다.
"""

import sys
from pathlib import Path

SRC = Path.home() / ".claude" / "skills" / "hwpx" / "editor" / ".build" / "rhwp" / "src"
TAG = "[claude-hwpx float-tail-spacing]"
EDITS = [
    (
        "renderer/typeset.rs",
        (
            "                        + fragment_outer_bottom_overhead\n"
            "                        + host_spacing_after_only\n"
            "                        + terminal_nested_child_host_line_spacing;\n"
        ),
        (
            "                        + fragment_outer_bottom_overhead\n"
            f"                        // {TAG} 나뉜 위아래 배치 표 뒤에는 문단 아래 간격이 없다(d089, d189)\n"
            "                        + if st.profile.hwpx_container() && is_para_topbottom_float(&table.common) {\n"
            "                            0.0\n"
            "                        } else {\n"
            "                            host_spacing_after_only\n"
            "                        }\n"
            "                        + terminal_nested_child_host_line_spacing;\n"
        ),
    ),
    (
        "renderer/layout.rs",
        (
            "                } else {\n"
            "                    if para_style.spacing_after > 0.0 {\n"
            "                        y_offset += para_style.spacing_after;\n"
            "                    }\n"
            "                }\n"
            "            }\n"
            "            // #2439: typeset reserves this margin for every proven native-HWP RowBreak\n"
        ),
        (
            "                } else {\n"
            f"                    // {TAG}\n"
            "                    let claude_float = self.profile.get().hwpx_container()\n"
            "                        && matches!(para.controls.get(control_index), Some(Control::Table(t)) if is_para_topbottom_float(&t.common));\n"
            "                    if para_style.spacing_after > 0.0 && !claude_float {\n"
            "                        y_offset += para_style.spacing_after;\n"
            "                    }\n"
            "                }\n"
            "            }\n"
            "            // #2439: typeset reserves this margin for every proven native-HWP RowBreak\n"
        ),
    ),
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
            "            // [claude-hwpx float-tail-spacing] 나뉜 위아래 배치 표 바로 뒤 문단의 위 간격은 표 아래에 묻힌다(d189 저장 위치)\n"
            "            if self.profile.get().hwpx_container() && item_ordinal > 0 {\n"
            "                if let (PageItem::FullParagraph { para_index } | PageItem::PartialParagraph { para_index, start_line: 0, .. }, PageItem::PartialTable { para_index: table_para, control_index, .. }) =\n"
            "                    (item, &col_content.items[item_ordinal - 1])\n"
            "                {\n"
            "                    let is_float = paragraphs.get(*table_para).and_then(|p| p.controls.get(*control_index)).is_some_and(|c| matches!(c, Control::Table(t) if is_para_topbottom_float(&t.common)));\n"
            "                    if is_float && *para_index == *table_para + 1 {\n"
            "                        if let Some(sb) = paragraphs.get(*para_index).and_then(|p| styles.para_styles.get(p.para_shape_id as usize)).map(|ps| ps.spacing_before) {\n"
            "                            y_offset -= sb.max(0.0);\n"
            "                        }\n"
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
    (
        "renderer/layout/table_partial.rs",
        (
            "            (hwpunit_to_px(vert_off_signed, self.dpi) - pre_emitted_host_height).max(0.0)\n"
            "                + claude_outer_top\n"
        ),
        (
            "            // [claude-hwpx float-tail-spacing] 글 줄만 앞쪽에 남고 넘어온 표는 쪽 맨 위에 놓인다(오프셋 버림, d189)\n"
            "            if self.profile.get().hwpx_container()\n"
            "                && pre_emitted_host_height > 0.0\n"
            "                && (y_start - col_area.y).abs() < 1.0\n"
            "            {\n"
            "                0.0\n"
            "            } else {\n"
            "                (hwpunit_to_px(vert_off_signed, self.dpi) - pre_emitted_host_height).max(0.0) + claude_outer_top\n"
            "            }\n"
        ),
    ),
    (
        "renderer/layout/table_layout.rs",
        (
            "            let computed_y = self.compute_table_y_position(\n"
            "                table,\n"
            "                table_height,\n"
            "                y_start,\n"
        ),
        (
            "            // [claude-hwpx float-tail-spacing] 글 줄만 앞쪽에 남고 통째로 넘어온 표도 오프셋을 버린다(d189)\n"
            "            let claude_top_table;\n"
            "            let claude_pos_table = if depth == 0\n"
            "                && self.profile.get().hwpx_container()\n"
            "                && self.pre_emitted_host_paras.borrow().contains(&table_meta.map_or(usize::MAX, |m| m.0))\n"
            "                && para_y.is_some_and(|y| (y - col_area.y).abs() < 1.0)\n"
            "            {\n"
            "                let mut t = table.clone();\n"
            "                t.common.vertical_offset = 0;\n"
            "                claude_top_table = t;\n"
            "                &claude_top_table\n"
            "            } else {\n"
            "                table\n"
            "            };\n"
            "            let computed_y = self.compute_table_y_position(\n"
            "                claude_pos_table,\n"
            "                table_height,\n"
            "                if std::ptr::eq(claude_pos_table, table) { y_start } else { col_area.y },\n"
        ),
    ),
    (
        "renderer/typeset.rs",
        (
            "                let v = table.common.vertical_offset as i32;\n"
            "                if is_para_relative_table && v > 0 {\n"
            "                    hwpunit_to_px(v, self.dpi)\n"
        ),
        (
            "                let v = table.common.vertical_offset as i32;\n"
            "                // [claude-hwpx float-tail-spacing] 글 줄을 앞쪽에 남기고 넘어온 표는 오프셋을 버린다\n"
            "                if is_para_relative_table\n"
            "                    && v > 0\n"
            "                    && !(st.profile.hwpx_container() && st.pre_emitted_host_paras.contains(&para_idx))\n"
            "                {\n"
            "                    hwpunit_to_px(v, self.dpi)\n"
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
