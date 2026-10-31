// ==== find ====
    pub(crate) fn paginate(&mut self) {
// ==== replace ====
    // [claude-hwpx rule-flow] 규칙 코어 값(renderer/rule_flow.rs)
/// 쪽수가 규칙과 같은 한 단 구역의 문단에 규칙 위치를 적는다
    fn fill_rule_pos(&mut self) {
        let on = matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_POS").is_err();
        for si in 0..self.document.sections.len() {
            let sim = if on { crate::renderer::rule_flow::simulate_section(&self.document, &self.document.sections[si]) } else { None };
            let base = self.pagination.get(si).and_then(|r| r.pages.first().map(|p| (p.page_index, r.pages.len() as u32, r.pages.iter().all(|p| p.column_contents.len() == 1))));
            let usable = match (&sim, base) {
                (Some((n, _, _)), Some((_, m, true))) => *n == m,
                _ => false,
            };
            let first = base.map_or(0, |b| b.0);
            let doc = &mut self.document;
            let spacing: Vec<i32> = doc.sections[si]
                .paragraphs
                .iter()
                .map(|p| doc.doc_info.para_shapes.get(p.para_shape_id as usize).map_or(0, |s| s.spacing_before / 2))
                .collect();
            for (i, p) in doc.sections[si].paragraphs.iter_mut().enumerate() {
                p.rule_pos = match (&sim, usable) {
                    (Some((_, v, _)), true) => v.get(i).map(|&(pg, y)| (first + pg - 1, y - spacing[i])),
                    _ => None,
                };
                for (ci, c) in p.controls.iter_mut().enumerate() {
                    if let crate::model::control::Control::Table(t) = c {
                        t.rule_top = match (&sim, usable) {
                            (Some((_, _, v)), true) => v.iter().find(|x| x.0 == i && x.1 == ci).map(|x| (first + x.2 - 1, x.3)),
                            _ => None,
                        };
                    }
                }
            }
        }
    }

    pub(crate) fn paginate(&mut self) {
        if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_ROWS").is_err() {
            crate::renderer::rule_flow::fill_rule_rows(&mut self.document);
        }
// ==== next ====
        self.paginate_pass(&empty_breaks);
// ==== replace ====
        self.paginate_pass(&empty_breaks);
        self.fill_rule_pos();
// ==== next ====
        self.pending_pagination_job = None;
        // [claude-hwpx tac-host-sync-deferred]
// ==== replace ====
        self.pending_pagination_job = None;
        if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_ROWS").is_err() {
            crate::renderer::rule_flow::fill_rule_rows(&mut self.document);
        }
        // [claude-hwpx tac-host-sync-deferred]
// ==== next ====
        self.pagination[section_index] = result;
// ==== replace ====
        self.pagination[section_index] = result;
        self.fill_rule_pos();
