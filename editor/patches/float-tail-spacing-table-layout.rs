// ==== find ====
            let computed_y = self.compute_table_y_position(
                table,
                table_height,
                y_start,
// ==== replace ====
            // [claude-hwpx float-tail-spacing] 글 줄만 앞쪽에 남고 통째로 넘어온 표도 오프셋을 버린다(d189)
            let claude_top_table;
            let claude_pos_table = if depth == 0
                && self.profile.get().hwpx_container()
                && self.pre_emitted_host_paras.borrow().contains(&table_meta.map_or(usize::MAX, |m| m.0))
                && para_y.is_some_and(|y| (y - col_area.y).abs() < 1.0)
            {
                let mut t = table.clone();
                t.common.vertical_offset = 0;
                claude_top_table = t;
                &claude_top_table
            } else {
                table
            };
            let computed_y = self.compute_table_y_position(
                claude_pos_table,
                table_height,
                if std::ptr::eq(claude_pos_table, table) { y_start } else { col_area.y },
