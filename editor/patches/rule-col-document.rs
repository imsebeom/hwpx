// ==== find ====
            let layout = PageLayoutInfo::from_page_def(page_def, &column_def, dpi);
            let col_width = layout
                .column_areas
                .first()
                .map(|a| a.width)
                .unwrap_or(layout.body_area.width);

            let mut body_line_seg_changed = false;
// ==== replace ====
            let layout = PageLayoutInfo::from_page_def(page_def, &column_def, dpi);
            let mut col_width = layout
                .column_areas
                .first()
                .map(|a| a.width)
                .unwrap_or(layout.body_area.width);

            let mut body_line_seg_changed = false;
// ==== next ====
                // [claude-hwpx tac-caption-line] 표 캡션 문단도 줄 배치가 없으면 먼저 조판한다.
// ==== replace ====
                // 단 정의가 바뀌면 그 묶음의 단 폭으로 줄을 나눈다
                if let Some(d) = para.controls.iter().find_map(|c| if let Control::ColumnDef(d) = c { Some(d) } else { None }) {
                    let l = PageLayoutInfo::from_page_def(page_def, d, dpi);
                    col_width = l.column_areas.first().map(|a| a.width).unwrap_or(l.body_area.width);
                }
                // [claude-hwpx tac-caption-line] 표 캡션 문단도 줄 배치가 없으면 먼저 조판한다.
