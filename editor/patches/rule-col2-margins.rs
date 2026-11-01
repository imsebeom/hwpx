// ==== find ====
        let delta_x = target_body.x - self.body_area.x;
        if delta_x.abs() < f64::EPSILON
            && (target_body.width - self.body_area.width).abs() < f64::EPSILON
        {
            return;
        }
// ==== replace ====
        let delta_x = target_body.x - self.body_area.x;
        // 위로 넘기기 제본은 쪽 번호에 따라 위아래가 바뀐다
        let delta_y = target_body.y - self.body_area.y;
        let delta_h = target_body.height - self.body_area.height;
        if delta_x.abs() < f64::EPSILON
            && delta_y.abs() < f64::EPSILON
            && delta_h.abs() < f64::EPSILON
            && (target_body.width - self.body_area.width).abs() < f64::EPSILON
        {
            return;
        }
        self.header_area.y = target_header.y;
        self.body_area.y = target_body.y;
        self.body_area.height = target_body.height;
        self.footer_area.y = target_footer.y;
// ==== next ====
        for column_area in &mut self.column_areas {
            column_area.x += delta_x;
        }
    }
// ==== replace ====
        for column_area in &mut self.column_areas {
            column_area.x += delta_x;
            column_area.y += delta_y;
            column_area.height += delta_h;
        }
    }
// ==== next ====
            // HWPX 등: 절대 HWPUNIT 값
            for i in 0..col_count {
                let w = hwpunit_to_px(column_def.widths[i] as i32, dpi);
                let gap = if i < column_def.gaps.len() {
                    hwpunit_to_px(column_def.gaps[i] as i32, dpi)
                } else {
                    0.0
                };
// ==== replace ====
            // HWPX: 폭과 간격은 본문 폭의 0x8000 분율이다(명세 C2, 사본 c06: 14000 이 W 48190 에서 20589)
            let unit = body_area.width / 32768.0;
            for i in 0..col_count {
                let w = (column_def.widths[i] as u16) as f64 * unit;
                let gap = if i < column_def.gaps.len() {
                    (column_def.gaps[i] as u16) as f64 * unit
                } else {
                    0.0
                };
