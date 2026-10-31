// ==== find ====
    current_page_number: std::cell::Cell<u32>,
// ==== replace ====
    // [claude-hwpx rule-flow] 규칙 코어 값(renderer/rule_flow.rs)
/// 지금 그리는 쪽 번호(규칙 위치 대조용)
    rule_page: std::cell::Cell<u32>,
    current_page_number: std::cell::Cell<u32>,
// ==== next ====
            current_page_number: std::cell::Cell::new(0),
// ==== replace ====
            rule_page: std::cell::Cell::new(u32::MAX),
            current_page_number: std::cell::Cell::new(0),
// ==== next ====
            let (mut new_y, was_tac) = self.layout_column_item(
// ==== replace ====
            self.rule_page.set(page_content.page_index);
            // 규칙 위치가 있으면 그 자리에 놓는다
            let rule_para = match item {
                PageItem::FullParagraph { para_index } => Some(*para_index),
                PageItem::PartialParagraph { para_index, start_line: 0, .. } => Some(*para_index),
                _ => None,
            };
            if let Some((pg, y)) = rule_para.and_then(|i| paragraphs.get(i)).and_then(|p| p.rule_pos) {
                if pg == page_content.page_index {
                    y_offset = col_area.y + hwpunit_to_px(y, self.dpi);
                }
            }
            let (mut new_y, was_tac) = self.layout_column_item(
