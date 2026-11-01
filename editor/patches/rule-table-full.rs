// ==== find ====
        // ── 4. 표 노드 생성 ──
// ==== replace ====
        // [claude-hwpx rule-table] 칸에 글 문단만 있는 표는 규칙 빌더로 그린다
        let rule_node = if depth == 0 && nested_split.is_none() {
            self.rule_table_node(tree, table, section_index, styles, outline_numbering_id, col_area, bin_data_content, table_meta, &row_col_x, table_x, table_y)
        } else {
            None
        };
        if depth == 0 && std::env::var("CLAUDE_RTAB").is_ok() {
            eprintln!("RTAB full {}", if rule_node.is_some() { "new" } else { "old" });
        }
        let table_height = rule_node.as_ref().map_or(table_height, |n| n.bbox.height);
        if let Some(node) = rule_node {
            col_node.children.push(node);
        } else {
        // ── 4. 표 노드 생성 ──
// ==== next ====
        col_node.children.push(table_node);

        // ── 7. 캡션 렌더링 ──
// ==== replace ====
        col_node.children.push(table_node);
        }

        // ── 7. 캡션 렌더링 ──
