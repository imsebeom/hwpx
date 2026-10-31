// ==== find ====
                } else {
                    if para_style.spacing_after > 0.0 {
                        y_offset += para_style.spacing_after;
                    }
                }
            }
            // #2439: typeset reserves this margin for every proven native-HWP RowBreak
// ==== replace ====
                } else {
                    // [claude-hwpx float-tail-spacing]
                    let claude_float = self.profile.get().hwpx_container()
                        && matches!(para.controls.get(control_index), Some(Control::Table(t)) if is_para_topbottom_float(&t.common));
                    if para_style.spacing_after > 0.0 && !claude_float {
                        y_offset += para_style.spacing_after;
                    }
                }
            }
            // #2439: typeset reserves this margin for every proven native-HWP RowBreak
// ==== next ====
            let item_is_paragraph = matches!(
                item,
                PageItem::FullParagraph { .. } | PageItem::PartialParagraph { .. }
            );
            if item_is_paragraph {
                if let Some((bottom_y, anchor_first_vpos)) = pending_topbottom_post_jump.take() {
// ==== replace ====
            // [claude-hwpx float-tail-spacing] 나뉜 위아래 배치 표 바로 뒤 문단의 위 간격은 표 아래에 묻힌다(d189 저장 위치)
            if self.profile.get().hwpx_container() && item_ordinal > 0 {
                if let (PageItem::FullParagraph { para_index } | PageItem::PartialParagraph { para_index, start_line: 0, .. }, PageItem::PartialTable { para_index: table_para, control_index, .. }) =
                    (item, &col_content.items[item_ordinal - 1])
                {
                    let is_float = paragraphs.get(*table_para).and_then(|p| p.controls.get(*control_index)).is_some_and(|c| matches!(c, Control::Table(t) if is_para_topbottom_float(&t.common)));
                    if is_float && *para_index == *table_para + 1 {
                        if let Some(sb) = paragraphs.get(*para_index).and_then(|p| styles.para_styles.get(p.para_shape_id as usize)).map(|ps| ps.spacing_before) {
                            y_offset -= sb.max(0.0);
                        }
                    }
                }
            }
            let item_is_paragraph = matches!(
                item,
                PageItem::FullParagraph { .. } | PageItem::PartialParagraph { .. }
            );
            if item_is_paragraph {
                if let Some((bottom_y, anchor_first_vpos)) = pending_topbottom_post_jump.take() {
