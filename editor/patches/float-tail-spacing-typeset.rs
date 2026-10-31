// ==== find ====
                        + fragment_outer_bottom_overhead
                        + host_spacing_after_only
                        + terminal_nested_child_host_line_spacing;
// ==== replace ====
                        + fragment_outer_bottom_overhead
                        // [claude-hwpx float-tail-spacing] 나뉜 위아래 배치 표 뒤에는 문단 아래 간격이 없다(d089, d189)
                        + if st.profile.hwpx_container() && is_para_topbottom_float(&table.common) {
                            0.0
                        } else {
                            host_spacing_after_only
                        }
                        + terminal_nested_child_host_line_spacing;
// ==== next ====
                let v = table.common.vertical_offset as i32;
                if is_para_relative_table && v > 0 {
                    hwpunit_to_px(v, self.dpi)
// ==== replace ====
                let v = table.common.vertical_offset as i32;
                // [claude-hwpx float-tail-spacing] 글 줄을 앞쪽에 남기고 넘어온 표는 오프셋을 버린다
                if is_para_relative_table
                    && v > 0
                    && !(st.profile.hwpx_container() && st.pre_emitted_host_paras.contains(&para_idx))
                {
                    hwpunit_to_px(v, self.dpi)
