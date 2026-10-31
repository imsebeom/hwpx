// ==== find ====
    pub(crate) fn paginate(&mut self) {
        if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_ROWS").is_err() {
            crate::renderer::rule_flow::fill_rule_rows(&mut self.document);
// ==== replace ====
    // [claude-hwpx rule-split] 표 나누기를 규칙 코어로
pub(crate) fn paginate(&mut self) {
        if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_ROWS").is_err() {
            crate::renderer::rule_flow::fill_rule_rows(&mut self.document);
            crate::renderer::rule_flow::fill_rule_split(&mut self.document);
// ==== next ====
        self.pending_pagination_job = None;
        if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_ROWS").is_err() {
            crate::renderer::rule_flow::fill_rule_rows(&mut self.document);
// ==== replace ====
        self.pending_pagination_job = None;
        if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_ROWS").is_err() {
            crate::renderer::rule_flow::fill_rule_rows(&mut self.document);
            crate::renderer::rule_flow::fill_rule_split(&mut self.document);
