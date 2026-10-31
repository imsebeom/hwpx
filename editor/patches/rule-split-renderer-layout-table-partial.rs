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
