// ==== find ====
        // ── 5. 표 노드 생성 ──
// ==== replace ====
        // [claude-hwpx rule-table] 칸에 글 문단만 있는 표는 규칙 조각대로 그린다
        let rule_node = match paragraphs.get(para_index) {
            Some(p) if enclosing_cell_ctx.is_none() && !row_cursor_is_nested => self.rule_partial_node(tree, table, p, para_index, control_index, start_row, end_row, section_index, styles, outline_numbering_id, col_area, bin_data_content, &row_col_x, table_x, table_y),
            _ => None,
        };
        if std::env::var("CLAUDE_RTAB").is_ok() {
            eprintln!("RTAB partial {}", if rule_node.is_some() { "new" } else { "old" });
        }
        let partial_table_height = rule_node.as_ref().map_or(partial_table_height, |n| n.bbox.height);
        if let Some(node) = rule_node {
            col_node.children.push(node);
        } else {
        // ── 5. 표 노드 생성 ──
// ==== next ====
        col_node.children.push(table_node);

        // ── 캡션 렌더링 ──
// ==== replace ====
        col_node.children.push(table_node);
        }

        // ── 캡션 렌더링 ──
