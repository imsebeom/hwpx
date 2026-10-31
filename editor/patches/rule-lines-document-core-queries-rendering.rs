// ==== find ====
/// 쪽수가 규칙과 같은 한 단 구역의 문단에 규칙 위치를 적는다
// ==== replace ====
    // [claude-hwpx rule-lines] 저장 줄 없는 문단의 규칙 입력
/// 저장 줄 배치가 없는 문단에 엔진 줄 나누기 결과를 규칙 전용 칸으로 채운다
    fn fill_rule_lines(&mut self) {
        fn fill(p: &mut crate::model::paragraph::Paragraph, width: crate::renderer::layout_frame::ParagraphBox, styles: &crate::renderer::style_resolver::ResolvedStyleSet, dpi: f64) {
            if p.line_segs.is_empty() && p.rule_lines.is_empty() {
                let mut copy = p.clone();
                crate::renderer::composer::reflow_line_segs(&mut copy, width, styles, dpi);
                p.rule_lines = std::mem::take(&mut copy.line_segs);
            }
            for c in &mut p.controls {
                if let crate::model::control::Control::Table(t) = c {
                    table(t, styles, dpi);
                }
            }
        }
        fn table(t: &mut crate::model::table::Table, styles: &crate::renderer::style_resolver::ResolvedStyleSet, dpi: f64) {
            let owner_widths = t.paragraph_frame_owner_widths();
            let table_padding = t.padding;
            for (cell, owner) in t.cells.iter_mut().zip(owner_widths) {
                let pad = cell.paragraph_frame_padding(&table_padding);
                let inner = crate::renderer::composer::cell_inner_text_width(
                    crate::renderer::hwpunit_to_px(owner, dpi),
                    crate::renderer::hwpunit_to_px(pad.left as i32, dpi),
                    crate::renderer::hwpunit_to_px(pad.right as i32, dpi),
                    dpi,
                );
                for q in &mut cell.paragraphs {
                    fill(q, crate::renderer::layout_frame::ParagraphBox::content_width_px(inner, dpi), styles, dpi);
                }
            }
        }
        let dpi = self.dpi;
        for sec in &mut self.document.sections {
            let column_def = Self::find_initial_column_def(&sec.paragraphs);
            let layout = crate::renderer::page_layout::PageLayoutInfo::from_page_def(&sec.section_def.page_def, &column_def, dpi);
            let col_width = layout.column_areas.first().map(|a| a.width).unwrap_or(layout.body_area.width);
            for p in &mut sec.paragraphs {
                let style = self.styles.para_styles.get(p.para_shape_id as usize);
                let bx = crate::renderer::layout_frame::ParagraphBox::body_for_style(col_width, style, dpi);
                fill(p, bx, &self.styles, dpi);
            }
        }
    }

    /// 쪽수가 규칙과 같은 한 단 구역의 문단에 규칙 위치를 적는다
// ==== next ====
pub(crate) fn paginate(&mut self) {
        if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_ROWS").is_err() {
            crate::renderer::rule_flow::fill_rule_rows(&mut self.document);
// ==== replace ====
pub(crate) fn paginate(&mut self) {
        if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_ROWS").is_err() {
            self.fill_rule_lines();
            crate::renderer::rule_flow::fill_rule_rows(&mut self.document);
// ==== next ====
        self.pending_pagination_job = None;
        if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_ROWS").is_err() {
            crate::renderer::rule_flow::fill_rule_rows(&mut self.document);
// ==== replace ====
        self.pending_pagination_job = None;
        if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_ROWS").is_err() {
            self.fill_rule_lines();
            crate::renderer::rule_flow::fill_rule_rows(&mut self.document);
