// ==== find ====
        if let Some(mt) = measured_table {
            // `TypesetEngine::format_table` uses this same narrow
// ==== replace ====
        // [claude-hwpx rule-flow] 규칙 코어 값(renderer/rule_flow.rs)
if let Some(r) = &table.rule_rows {
            if r.len() == row_count {
                return r.iter().map(|&h| hwpunit_to_px(h, self.dpi)).collect();
            }
        }
        if let Some(mt) = measured_table {
            // `TypesetEngine::format_table` uses this same narrow
// ==== next ====
        let inline_table_flow_y_shift = if inline_x_override.is_some() {
// ==== replace ====
        let table_y = match table.rule_top {
            Some((pg, y)) if depth == 0 && !table.common.treat_as_char && pg == self.rule_page.get() => {
                col_area.y + hwpunit_to_px(y, self.dpi)
            }
            _ => table_y,
        };
        let inline_table_flow_y_shift = if inline_x_override.is_some() {
