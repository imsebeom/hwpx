// ==== find ====
                    if rewind_internal_hard_break_orphan {
                        Self::rewind_rowbreak_orphan_before_hard_break(
// ==== replace ====
                    // [claude-hwpx reset-no-rewind] 한/글은 저장 되감김 앞 줄까지 앞쪽에 담는다
                    if rewind_internal_hard_break_orphan && !self.profile.get().hwpx_container() {
                        Self::rewind_rowbreak_orphan_before_hard_break(
// ==== next ====
                        continue;
                    }
                    Self::rewind_rowbreak_orphan_before_hard_break(
                        table,
                        &units,
                        start,
                        avail_height,
                        false,
                        &mut j,
                        &mut h,
                    );
// ==== replace ====
                        continue;
                    }
                    if !self.profile.get().hwpx_container() {
                    Self::rewind_rowbreak_orphan_before_hard_break(
                        table,
                        &units,
                        start,
                        avail_height,
                        false,
                        &mut j,
                        &mut h,
                    );
                    }
// ==== next ====
                    Self::rewind_rowbreak_orphan_before_hard_break(
                        table,
                        &units,
                        start,
                        cell_budget,
                        true,
                        &mut j,
                        &mut h,
                    );
// ==== replace ====
                    if !self.profile.get().hwpx_container() {
                    Self::rewind_rowbreak_orphan_before_hard_break(
                        table,
                        &units,
                        start,
                        cell_budget,
                        true,
                        &mut j,
                        &mut h,
                    );
                    }
