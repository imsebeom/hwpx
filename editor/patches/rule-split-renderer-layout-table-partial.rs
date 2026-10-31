// ==== find ====
        // ── 5. 표 노드 생성 ──
// ==== replace ====
        // [claude-hwpx rule-split] 표 나누기를 규칙 코어로
let table_y = match table.rule_top {
            Some((pg, y)) if !is_continuation && start_row == 0 && pg == self.rule_page.get() => {
                col_area.y + hwpunit_to_px(y, self.dpi)
            }
            _ => table_y,
        };

        // ── 5. 표 노드 생성 ──
// ==== next ====
            let effective_align = if (is_in_split_row || is_rowbreak_straddle)
                && (cell_was_split || cell_content_cut_by_slice)
            {
// ==== replace ====
            // 나뉜 칸도 조각마다 (그 조각 안쪽 높이 - 그 조각 내용) 으로 정렬한다
            let keep_align_in_fragment = self.profile.get().hwpx_container() && !probe_windowed && is_in_split_row;
            let effective_align = if (is_in_split_row || is_rowbreak_straddle)
                && (cell_was_split || cell_content_cut_by_slice)
                && !keep_align_in_fragment
            {
// ==== next ====
            let centered_content_height =
                if effective_align == VerticalAlign::Center && owns_end_tail {
// ==== replace ====
            let centered_content_height =
                if effective_align == VerticalAlign::Center && keep_align_in_fragment && cut_units.is_some() {
                    // 그 조각 내용: 칸 안 표와 개체도 단위 높이로 든다
                    let (su, eu) = cut_units.unwrap_or((0, 0));
                    self.cell_units(cell, table, styles).iter().skip(su).take(eu.saturating_sub(su)).map(|u| u.height).sum()
                } else if effective_align == VerticalAlign::Center && owns_end_tail {
