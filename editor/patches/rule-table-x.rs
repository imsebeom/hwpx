// ==== find ====
        paper_width: Option<f64>,
    ) -> f64 {
        if let Some(ix) = inline_x_override {
// ==== replace ====
        paper_width: Option<f64>,
    ) -> f64 {
        if depth == 0 && inline_x_override.is_none() && self.profile.get().hwpx_container() {
            let om_l = hwpunit_to_px(table.outer_margin_left as i32, self.dpi);
            let om_r = hwpunit_to_px(table.outer_margin_right as i32, self.dpi);
            let boxed = table_width + om_l + om_r;
            let off = hwpunit_to_px(table.common.horizontal_offset as i32, self.dpi);
            let (lo, hi, align, off) = if table.common.treat_as_char {
                let a = match host_alignment {
                    Alignment::Center | Alignment::Distribute => HorzAlign::Center,
                    Alignment::Right => HorzAlign::Right,
                    _ => HorzAlign::Left,
                };
                (col_area.x + host_margin_left, col_area.x + col_area.width - host_margin_right, a, 0.0)
            } else {
                let (lo, hi) = match table.common.horz_rel_to {
                    HorzRelTo::Paper => (0.0, paper_width.unwrap_or(col_area.x * 2.0 + col_area.width)),
                    HorzRelTo::Page => {
                        let body = self.current_body_area.get();
                        if body.2 > 0.0 { (body.0, body.0 + body.2) } else { (col_area.x, col_area.x + col_area.width) }
                    }
                    HorzRelTo::Para => (col_area.x + host_margin_left, col_area.x + col_area.width - host_margin_right),
                    _ => (col_area.x, col_area.x + col_area.width),
                };
                (lo, hi, table.common.horz_align, off)
            };
            let outer = match align {
                HorzAlign::Left | HorzAlign::Inside => lo + off,
                HorzAlign::Center => (lo - boxed + hi) / 2.0 + off,
                HorzAlign::Right | HorzAlign::Outside => hi - off - boxed,
            };
            return outer + om_l;
        }
        if let Some(ix) = inline_x_override {
// ==== next ====
        if physical_outer_box_paint_inset {
            table_x += hwpunit_to_px(table.outer_margin_left as i32, self.dpi);
        }
// ==== replace ====
        if physical_outer_box_paint_inset && !(depth == 0 && inline_x_override.is_none() && self.profile.get().hwpx_container()) {
            table_x += hwpunit_to_px(table.outer_margin_left as i32, self.dpi);
        }
