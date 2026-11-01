// ==== find ====
        let mut footnote_layout = layout.clone();
        if !page_content.footnotes.is_empty() {
            let fn_height = self.estimate_footnote_area_height(

// ==== replace ====
        let mut footnote_layout = layout.clone();
        // 규칙 경로 다단: 단마다 그 단 폭으로 각주 영역을 놓는다
        if !page_content.layout.rule_note_cols.is_empty() {
            let mut at = 0;
            for &(count, x, width) in &page_content.layout.rule_note_cols {
                let notes = &page_content.footnotes[at..at + count];
                at += count;
                let fn_height = self.estimate_footnote_area_height(notes, paragraphs, footnote_shape, styles, width);
                let mut l = layout.clone();
                l.update_footnote_area(fn_height);
                l.footnote_area.x = x;
                l.footnote_area.width = width;
                let fn_id = tree.next_id();
                let mut fn_node = RenderNode::new(fn_id, RenderNodeType::FootnoteArea, layout_rect_to_bbox(&l.footnote_area));
                self.layout_footnote_area(tree.frame_mut(), &mut fn_node, notes, paragraphs, styles, &l.footnote_area, footnote_shape);
                tree.root.children.push(fn_node);
            }
            return;
        }
        if !page_content.footnotes.is_empty() {
            let fn_height = self.estimate_footnote_area_height(

// ==== next ====
        let layout_info = PageLayoutInfo {
            rule_col: None,

// ==== replace ====
        let layout_info = PageLayoutInfo {
            rule_col: None,
            rule_note_cols: Vec::new(),

