// ==== find ====
                line_width,
                color,
            } => {
                y_offset = self.layout_endnote_separator_item(

// ==== replace ====
                line_width,
                color,
                rule_y,
            } => {
                if let Some(v) = rule_y {
                    y_offset = ctx.col_area.y + hwpunit_to_px(*v, self.dpi);
                }
                y_offset = self.layout_endnote_separator_item(

// ==== next ====
            self.rule_page.set(page_content.page_index);

// ==== replace ====
            self.rule_page.set(page_content.page_index + zone_layout.rule_col.map_or(0, |c| c.0));

// ==== next ====
            let col_area = if current_zone_start_y > col_area_base.y {

// ==== replace ====
            let col_area = if let Some((_, base)) = zone_layout.rule_col {
                let y = hwpunit_to_px(base, self.dpi);
                LayoutRect { x: col_area_base.x, y: col_area_base.y + y, width: col_area_base.width, height: (col_area_base.height - y).max(0.0) }
            } else if current_zone_start_y > col_area_base.y {

// ==== next ====
        let layout_info = PageLayoutInfo {

// ==== replace ====
        let layout_info = PageLayoutInfo {
            rule_col: None,

// ==== next ====
                if pg == page_content.page_index {
                    y_offset = col_area.y + hwpunit_to_px(y, self.dpi);
// ==== replace ====
                if pg == self.rule_page.get() {
                    y_offset = col_area.y + hwpunit_to_px(y, self.dpi);
