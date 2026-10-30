// ==== find ====
            let min_content = if first_row_splittable {
                mt.min_first_line_height_for_row(0, 0.0) + mt.max_padding_for_row(0)
// ==== replace ====
            let min_content = if first_row_splittable && st.profile.hwpx_container() && table.cells.iter().filter(|c| c.row == 0 && c.row_span == 1).all(|c| c.paragraphs.first().is_some_and(|p| !p.line_segs.is_empty())) {
                // [claude-hwpx first-cut-fit] 첫 줄 뒤 간격은 묻지 않고 약 100 HU 를 남긴다(사본 실험 경계 2643~2668)
                let first_line = table
                    .cells
                    .iter()
                    .filter(|c| c.row == 0 && c.row_span == 1)
                    .filter_map(|c| c.paragraphs.first().and_then(|p| p.line_segs.first()))
                    .map(|s| hwpunit_to_px(s.line_height, self.dpi))
                    .fold(f64::MAX, f64::min);
                first_line + mt.max_padding_for_row(0) + hwpunit_to_px(table.outer_margin_top as i32 + 100, self.dpi)
            } else if first_row_splittable {
                mt.min_first_line_height_for_row(0, 0.0) + mt.max_padding_for_row(0)
// ==== next ====
        if !table.common.treat_as_char
            && table.row_count == 1
            && matches!(
                table.page_break,
                crate::model::table::TablePageBreak::RowBreak
            )
            && !para_has_stored_line_seg
            && !para_has_visible_text(para)
            && single_cell_uses_table_padding_center
// ==== replace ====
        if !table.common.treat_as_char
            && !st.profile.hwpx_container()
            && table.row_count == 1
            && matches!(
                table.page_break,
                crate::model::table::TablePageBreak::RowBreak
            )
            && !para_has_stored_line_seg
            && !para_has_visible_text(para)
            && single_cell_uses_table_padding_center
