// ==== find ====
                && (row_has_stored_same_vpos_split_signal(table, r)
                    || (st.profile.hwpx_container()
                        && table.cells.iter().filter(|c| c.row as usize == r).all(|c| {
// ==== replace ====
                // [claude-hwpx reset-unit-keep] 문단을 건너 되감긴 자리에서 멈춰도 같다(d045)
                && (row_has_stored_same_vpos_split_signal(table, r)
                    || (st.profile.hwpx_container() && res.hit_hard_break)
                    || (st.profile.hwpx_container()
                        && table.cells.iter().filter(|c| c.row as usize == r).all(|c| {
