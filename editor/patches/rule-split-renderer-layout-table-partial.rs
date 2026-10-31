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
            // 앞 조각에서 이어지지 않고 끝만 잘린 칸은 보이는 띠 안에서 정렬을 유지한다
            let cell_starts_cut = probe_windowed
                || cut_units.is_some_and(|(start_unit, _)| start_unit > 0)
                || line_ranges.as_ref().is_some_and(|ranges| ranges.iter().any(|&(s, _)| s != 0));
            // 잘린 자리의 문단에 표가 있으면 그 표도 나뉘어 띠를 채우므로 위부터 흐른다
            let cell_has_object = !probe_windowed && line_ranges.as_ref().is_some_and(|ranges| {
                ranges.iter().enumerate().any(|(i, &(_, e))| {
                    let total = composed_store.eager_slice().get(i).map_or(0, |c| c.lines.len());
                    e < total && cell.paragraphs.get(i).is_some_and(|q| q.controls.iter().any(|k| matches!(k, Control::Table(_))))
                })
            });
            let end_only_cut = self.profile.get().hwpx_container() && end_row_height_override.is_some() && !cell_starts_cut && !cell_has_object;
            let effective_align = if (is_in_split_row || is_rowbreak_straddle)
                && (cell_was_split || cell_content_cut_by_slice)
                && !end_only_cut
            {
