// ==== find ====
// ==== all ====
        if !paginate_immediately {
            let target_first_page =
// ==== replace ====
        // [claude-hwpx rule-table] 미룬 편집 중에도 그리기는 이 표의 규칙 값을 쓴다
        if !paginate_immediately && matches!(self.source_format, crate::parser::FileFormat::Hwpx) {
            crate::renderer::rule_flow::refresh_table(&mut self.document, section_idx, parent_para_idx, control_idx);
        }
        if !paginate_immediately {
            let target_first_page =
