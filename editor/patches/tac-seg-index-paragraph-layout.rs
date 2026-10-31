// ==== find ====
        let Some(ls) = para.line_segs.first() else {
            return false;
        };
        if ls.tag & crate::model::paragraph::LineSeg::TAG_IMPLEMENTATION_PROPERTY != 0 {
            return false;
        }
        (i64::from(ls.line_height) - (om_top_hu + declared + om_bottom_hu)).abs() <= 8
// ==== replace ====
        // [claude-hwpx tac-seg-index] 표마다 자기 줄이 있으니 어느 줄이든 맞으면 된다(d322, d058: 둘째 표 높이가 첫째와 다르다)
        para.line_segs.iter().any(|ls| {
            ls.tag & crate::model::paragraph::LineSeg::TAG_IMPLEMENTATION_PROPERTY == 0
                && (i64::from(ls.line_height) - (om_top_hu + declared + om_bottom_hu)).abs() <= 8
        })
