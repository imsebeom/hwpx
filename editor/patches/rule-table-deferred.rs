// ==== find ====
        self.pagination[section_index] = result;
        self.fill_rule_pos();
// ==== replace ====
        // [claude-hwpx rule-table] 미룬 쪽 나누기도 전체 쪽 나누기와 같은 규칙 항목을 게시한다
        let mut result = result;
        if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_PAGES").is_err() {
            crate::renderer::rule_flow::rebucket_pages(&self.document, &self.document.sections[section_index], &mut result);
        }
        self.pagination[section_index] = result;
        self.fill_rule_pos();
