// ==== find ====
            Some(Control::Table(t)) => t,
            _ => return y_start,
        };
        let repeat_fragment_outer_margin = repeats_native_empty_host_rowbreak_fragment_margin(
// ==== replace ====
            Some(Control::Table(t)) => t,
            _ => return y_start,
        };
        // [claude-hwpx rule-table] 나뉜 표는 규칙 조각대로 그린다
        if enclosing_cell_ctx.is_none() && !row_cursor_is_nested {
            if let Some(y) = self.rule_partial_enter(tree, col_node, outer_table, para, para_index, control_index, start_row, end_row, section_index, styles, outline_numbering_id, col_area, y_start, bin_data_content, host_margin_left, host_margin_right) {
                return y;
            }
        }
        if std::env::var("CLAUDE_RTAB").is_ok() {
            eprintln!("RTAB partial old");
        }
        let repeat_fragment_outer_margin = repeats_native_empty_host_rowbreak_fragment_margin(
