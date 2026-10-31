// ==== find ====
        let relaxed_hard_break = matches!(
            table.page_break,
            crate::model::table::TablePageBreak::RowBreak
        ) && (table.col_count <= 2 || table.row_count > 5)
            && !row_has_top_and_bottom_flow
            && !native_hwp5_single_cell_topbottom_cross_para_reset;
// ==== replace ====
        // [claude-hwpx reset-strict] HWPX 저장 되감김은 흡수하지 않는다(d189)
        let relaxed_hard_break = !self.profile.get().hwpx_container()
            && matches!(
            table.page_break,
            crate::model::table::TablePageBreak::RowBreak
        ) && (table.col_count <= 2 || table.row_count > 5)
            && !row_has_top_and_bottom_flow
            && !native_hwp5_single_cell_topbottom_cross_para_reset;
// ==== next ====
                let tiny_fragment_waste = j <= start + waste_thresh
                    && !u.empty_spacer
                    && h + u.height <= avail_height
// ==== replace ====
                let tiny_fragment_waste = !self.profile.get().hwpx_container()
                    && j <= start + waste_thresh
                    && !u.empty_spacer
                    && h + u.height <= avail_height
