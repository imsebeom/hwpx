// ==== find ====
    pub endnote_paragraphs: Vec<crate::model::paragraph::Paragraph>,

// ==== replace ====
    pub endnote_paragraphs: Vec<crate::model::paragraph::Paragraph>,
    /// 규칙 경로: 미주 문단마다 (슬롯, 위치). 옛 경로는 비어 있다
    pub endnote_rule_pos: Vec<Option<(u32, i32)>>,

// ==== next ====
        /// 구분선 색상
        color: crate::model::ColorRef,
    },
}

// ==== replace ====
        /// 구분선 색상
        color: crate::model::ColorRef,
        /// 규칙 경로: 구분선 앞 내용 바닥(단 위 기준)
        rule_y: Option<i32>,
    },
}

// ==== next ====
                line_width,
                color,
            } => PageItem::EndnoteSeparator {

// ==== replace ====
                line_width,
                color,
                rule_y,
            } => PageItem::EndnoteSeparator {
                rule_y: *rule_y,

