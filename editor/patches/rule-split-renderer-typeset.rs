// ==== find ====
        let issue2424_pages_before = st.pages.len();

        self.typeset_block_table_inner(
// ==== replace ====
        // [claude-hwpx rule-split] 표 나누기를 규칙 코어로
let issue2424_pages_before = st.pages.len();

        // 규칙이 나눈 표는 그 조각대로 놓는다
        st.ensure_page();
        let rule_split = para.rule_split.iter().find(|x| x.0 == ctrl_idx).filter(|x| {
            st.col_count == 1
                && x.1 as usize == st.pages.len() - 1
                && !para.text.chars().any(|c| c >= ' ')
                && !table.cells.iter().any(|c| {
                    c.paragraphs.iter().any(|q| q.controls.iter().any(|k| matches!(k, crate::model::control::Control::Footnote(_))))
                })
        });
        if let Some((_, _, a, b, last, frags)) = rule_split {
            let px = |h: i32| crate::renderer::hwpunit_to_px(h, self.dpi);
            let n = frags.len();
            for (i, fr) in frags.iter().enumerate() {
                st.current_items.push(PageItem::PartialTable {
                    para_index: para_idx,
                    control_index: ctrl_idx,
                    start_row: fr.start_row,
                    end_row: fr.end_row,
                    is_continuation: i > 0,
                    start_cut: fr.start_cut.clone(),
                    end_cut: fr.end_cut.clone(),
                    is_block_split: false,
                    row_cursor_is_nested: false,
                    end_row_height_override: fr.end_h.map(px),
                    start_row_height_override: fr.start_h.map(px),
                });
                if i + 1 < n {
                    st.advance_column_or_new_page();
                }
            }
            st.current_height = px(a + last + b);
            return;
        }

        self.typeset_block_table_inner(
