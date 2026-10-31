// ==== find ====
    link_orphan_field_ends(&mut section.paragraphs);

    Ok(section)
// ==== replace ====
    link_orphan_field_ends(&mut section.paragraphs);
    // [claude-hwpx no-colpr-margin] 첫 문단에 단 정의가 없으면 한/글은 적힌 여백을 버리고 기본 여백을 쓴다(사본 실험 c66, d006)
    let claude_no_col = section.paragraphs.first().is_some_and(|p| {
        p.controls.iter().any(|c| matches!(c, Control::SectionDef(_)))
            && !p.controls.iter().any(|c| matches!(c, Control::ColumnDef(_)))
    });
    if claude_no_col {
        let claude_default = |pd: &mut crate::model::page::PageDef| {
            pd.margin_left = 8504;
            pd.margin_right = 8504;
            pd.margin_top = 5668;
            pd.margin_bottom = 4252;
            pd.margin_header = 4252;
            pd.margin_footer = 4252;
        };
        claude_default(&mut section.section_def.page_def);
        for c in &mut section.paragraphs[0].controls {
            if let Control::SectionDef(sd) = c {
                claude_default(&mut sd.page_def);
            }
        }
    }

    Ok(section)
