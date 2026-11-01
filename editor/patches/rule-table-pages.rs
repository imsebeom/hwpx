// ==== find ====
            let mut result = if use_paginator {
// ==== replace ====
            // [claude-hwpx rule-pages] HWPX 는 규칙 코어가 쪽을 만든다. 다단과 미주 구역만 옛 조판이다
            let rule_result = if matches!(self.source_format, crate::parser::FileFormat::Hwpx) {
                let layout = crate::renderer::page_layout::PageLayoutInfo::from_page_def(&section.section_def.page_def, &column_def, self.dpi);
                crate::renderer::rule_flow::rule_pages(&self.document, section, idx, &layout)
            } else {
                None
            };
            let mut result = if let Some(r) = rule_result {
                r
            } else if use_paginator {
// ==== next ====
if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_PAGES").is_err() {
                crate::renderer::rule_flow::rebucket_pages(&self.document, section, &mut result);
            }
// ==== replace ====

