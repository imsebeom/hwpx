// ==== find ====
if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && crate::renderer::rule_flow::plain_section(section) {
// ==== replace ====
if matches!(self.source_format, crate::parser::FileFormat::Hwpx) {
// ==== next ====
// ==== all ====
endnote_paragraphs: Vec::new(),
// ==== replace ====
endnote_paragraphs: Vec::new(), endnote_rule_pos: Vec::new(),
// ==== next ====
r.pages.iter().all(|p| p.column_contents.len() == 1))));
// ==== replace ====
r.pages.iter().all(|p| p.column_contents.len() == 1 || p.column_contents.iter().all(|c| c.zone_layout.as_ref().is_some_and(|z| z.rule_col.is_some()))))));
// ==== next ====
            let first = base.map_or(0, |b| b.0);
            let doc = &mut self.document;

// ==== replace ====
            let first = base.map_or(0, |b| b.0);
            if let Some(r) = self.pagination.get_mut(si) {
                let pos = r.endnote_rule_pos.clone();
                for (q, v) in r.endnote_paragraphs.iter_mut().zip(pos) {
                    q.rule_pos = if usable { v.map(|(s, y)| (first + s - 1, y)) } else { None };
                }
            }
            let doc = &mut self.document;

// ==== next ====
            let col_width = layout.column_areas.first().map(|a| a.width).unwrap_or(layout.body_area.width);
            for p in &mut sec.paragraphs {
                let style = self.styles.para_styles.get(p.para_shape_id as usize);

// ==== replace ====
            let mut col_width = layout.column_areas.first().map(|a| a.width).unwrap_or(layout.body_area.width);
            for p in &mut sec.paragraphs {
                // 단 정의가 바뀌면 그 묶음의 단 폭으로 줄을 나눈다
                if let Some(d) = p.controls.iter().find_map(|c| if let crate::model::control::Control::ColumnDef(d) = c { Some(d) } else { None }) {
                    let l = crate::renderer::page_layout::PageLayoutInfo::from_page_def(&sec.section_def.page_def, d, dpi);
                    col_width = l.column_areas.first().map(|a| a.width).unwrap_or(l.body_area.width);
                }
                let style = self.styles.para_styles.get(p.para_shape_id as usize);

