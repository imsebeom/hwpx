// ==== find ====
            (hwpunit_to_px(vert_off_signed, self.dpi) - pre_emitted_host_height).max(0.0)
                + claude_outer_top
// ==== replace ====
            // [claude-hwpx float-tail-spacing] 글 줄만 앞쪽에 남고 넘어온 표는 쪽 맨 위에 놓인다(오프셋 버림, d189)
            if self.profile.get().hwpx_container()
                && pre_emitted_host_height > 0.0
                && (y_start - col_area.y).abs() < 1.0
            {
                0.0
            } else {
                (hwpunit_to_px(vert_off_signed, self.dpi) - pre_emitted_host_height).max(0.0) + claude_outer_top
            }
