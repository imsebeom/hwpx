// ==== find ====
    pub line_wrap_squeeze: bool,
}
// ==== replace ====
    pub line_wrap_squeeze: bool,
    /// 문단 모양 글꼴에 어울리는 줄 높이(attr1 비트 22)
    pub font_line_height: bool,
    /// HWPX 문서: 줄을 규칙 코어로 나눈다
    pub rule_lines: bool,
}

impl ResolvedStyleSet {
    /// 줄을 규칙 코어로 나누는 문서인가
    pub fn rule_lines(&self) -> bool {
        self.para_styles.first().is_some_and(|p| p.rule_lines)
    }
}
// ==== next ====
            line_wrap_squeeze: false,
// ==== replace ====
            line_wrap_squeeze: false,
            font_line_height: false,
            rule_lines: false,
// ==== next ====
        line_wrap_squeeze: ps.hwpx_line_wrap.as_deref() == Some("SQUEEZE"),
// ==== replace ====
        line_wrap_squeeze: ps.hwpx_line_wrap.as_deref() == Some("SQUEEZE"),
        font_line_height: (ps.attr1 >> 22) & 1 != 0,
        rule_lines: false,
// ==== next ====
    ResolvedStyleSet {
        char_styles,
// ==== replace ====
    let mut para_styles = para_styles;
    for p in &mut para_styles {
        p.rule_lines = doc_info.rule_lines;
    }

    ResolvedStyleSet {
        char_styles,
