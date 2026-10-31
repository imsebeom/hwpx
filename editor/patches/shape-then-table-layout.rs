// ==== find ====
            let item_is_paragraph = matches!(
                item,
                PageItem::FullParagraph { .. } | PageItem::PartialParagraph { .. }
            );
            if item_is_paragraph {
                if let Some((bottom_y, anchor_first_vpos)) = pending_topbottom_post_jump.take() {
// ==== replace ====
            // [claude-hwpx shape-then-table] 도형 줄 뒤 간격은 다음 표 앞에서 더한다(d334)
            if self.profile.get().hwpx_container() && item_ordinal > 0 {
                if let (PageItem::Table { para_index, .. }, PageItem::Shape { para_index: shape_para, .. }) =
                    (item, &col_content.items[item_ordinal - 1])
                {
                    let shape_spacing = paragraphs.get(*shape_para).and_then(|p| p.line_segs.last()).map_or(0, |s| s.line_spacing);
                    // 쪽 맨 위에서 저장 위치까지 정확히 그 간격만 모자랄 때만
                    let stored_target = paragraphs.get(*para_index).and_then(|p| p.line_segs.first()).map(|s| col_area.y + hwpunit_to_px(s.vertical_pos, self.dpi));
                    let shape_at_top = paragraphs.get(*shape_para).and_then(|p| p.line_segs.first()).is_some_and(|s| s.vertical_pos == 0);
                    let spacing_px = hwpunit_to_px(shape_spacing, self.dpi);
                    if *para_index == *shape_para + 1
                        && shape_spacing > 0
                        && shape_at_top
                        && stored_target.is_some_and(|t| (t - y_offset - spacing_px).abs() <= 1.0)
                    {
                        y_offset += spacing_px;
                    }
                }
            }
            let item_is_paragraph = matches!(
                item,
                PageItem::FullParagraph { .. } | PageItem::PartialParagraph { .. }
            );
            if item_is_paragraph {
                if let Some((bottom_y, anchor_first_vpos)) = pending_topbottom_post_jump.take() {
