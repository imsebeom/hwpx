// ==== find ====
    fn fill_rule_lines(&mut self) {
// ==== replace ====
    /// 줄 나눔 규칙 코어 진단(개발용)
    pub fn claude_rule_break_diag(&self) -> Vec<String> {
        let mut out = Vec::new();
        for (i, s) in self.document.sections.iter().enumerate() {
            crate::renderer::composer::rule_break_diag(&s.paragraphs, &self.styles, &i.to_string(), &mut out);
        }
        out
    }

    fn fill_rule_lines(&mut self) {
// ==== next ====
            if p.line_segs.is_empty() && p.rule_lines.is_empty() {
// ==== replace ====
            let synth = p.text.is_empty() && p.controls.len() > 1 && !p.line_segs_saved && !p.line_segs.is_empty();
            if synth && styles.rule_lines() && p.rule_lines.is_empty() {
                let mut copy = p.clone();
                copy.line_segs.clear();
                crate::renderer::composer::reflow_line_segs(&mut copy, width.clone(), styles, dpi);
                p.replace_line_segs(std::mem::take(&mut copy.line_segs));
            }
            if p.line_segs.is_empty() && p.rule_lines.is_empty() {
// ==== next ====
                p.rule_lines = std::mem::take(&mut copy.line_segs);
// ==== replace ====
                p.rule_lines = copy.line_segs.clone();
                if styles.rule_lines() {
                    p.replace_line_segs(std::mem::take(&mut copy.line_segs));
                }
