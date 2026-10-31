// ==== find ====
        let mut cumulative_heights = vec![0.0f64; row_count + 1];
// ==== replace ====
        // [claude-hwpx rule-flow] 규칙 코어 값(renderer/rule_flow.rs)
// 규칙 행 높이가 있으면 그것을 쓴다
        let rule_px: Option<Vec<f64>> = table
            .rule_rows
            .as_ref()
            .filter(|r| r.len() == row_count)
            .map(|r| r.iter().map(|&h| hwpunit_to_px(h, self.dpi)).collect());
        let table_height = rule_px
            .as_ref()
            .map_or(table_height, |r| r.iter().sum::<f64>() + hwpunit_to_px(table.cell_spacing as i32, self.dpi) * (row_count.saturating_sub(1)) as f64);
        let row_heights = rule_px.unwrap_or(row_heights);
        let mut cumulative_heights = vec![0.0f64; row_count + 1];
