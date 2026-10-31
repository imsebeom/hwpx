// ==== find ====
            if let Some(started) = issue2424_typeset_started {
                issue2424_typeset_elapsed += started.elapsed();
            }
// ==== replace ====
            // [claude-hwpx rule-pages] 쪽 결정을 규칙 코어로
if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_PAGES").is_err() {
                crate::renderer::rule_flow::rebucket_pages(&self.document, section, &mut result);
            }
            if let Some(started) = issue2424_typeset_started {
                issue2424_typeset_elapsed += started.elapsed();
            }
