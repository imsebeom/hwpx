// ==== find ====
                    .take(control_index + 1)
                    .filter(|c| matches!(c, Control::Table(t) if t.common.treat_as_char))
                    .count();
                // TAC 표 사이에 non-TAC 표가 있는지 확인
// ==== replace ====
                    .take(control_index + 1)
                    .filter(|c| matches!(c, Control::Table(t) if t.common.treat_as_char))
                    .count();
                // [claude-hwpx tac-seg-index] 줄 수와 표 수가 같으면 줄은 표 순번으로 찾는다(d322)
                let seg_idx = if self.profile.get().hwpx_container()
                    && tac_count_total > 1
                    && para.line_segs.len() == tac_count_total
                    && tac_idx_current > 0
                {
                    tac_idx_current - 1
                } else {
                    seg_idx
                };
                // TAC 표 사이에 non-TAC 표가 있는지 확인
// ==== next ====
                        if self.profile.get().hwpx_container()
                            && crate::renderer::para_has_no_stored_line_segs(para)
                        {
                            if let Some(Control::Table(cur)) = para.controls.get(control_index) {
                                y_offset += hwpunit_to_px(cur.outer_margin_bottom as i32, self.dpi);
// ==== replace ====
                        // [claude-hwpx tac-seg-index] 저장 줄이 표와 바깥 여백을 품으면 저장 줄 문서도 같다(d322 5.66pt)
                        let claude_line_covers = matches!(para.controls.get(control_index), Some(Control::Table(cur))
                            if (seg.line_height - (cur.common.height as i32 + cur.outer_margin_top as i32 + cur.outer_margin_bottom as i32)).abs() <= 75);
                        if self.profile.get().hwpx_container()
                            && (crate::renderer::para_has_no_stored_line_segs(para) || claude_line_covers)
                        {
                            if let Some(Control::Table(cur)) = para.controls.get(control_index) {
                                y_offset += hwpunit_to_px(cur.outer_margin_bottom as i32, self.dpi);
