// ==== find ====
    pub line_wrap_squeeze: bool,
}
// ==== replace ====
    pub line_wrap_squeeze: bool,
    /// 문단 모양 글꼴에 어울리는 줄 높이(attr1 비트 22)
    pub font_line_height: bool,
}
// ==== next ====
            line_wrap_squeeze: false,
// ==== replace ====
            line_wrap_squeeze: false,
            font_line_height: false,
// ==== next ====
        line_wrap_squeeze: ps.hwpx_line_wrap.as_deref() == Some("SQUEEZE"),
// ==== replace ====
        line_wrap_squeeze: ps.hwpx_line_wrap.as_deref() == Some("SQUEEZE"),
        font_line_height: (ps.attr1 >> 22) & 1 != 0,
// ==== next ====
pub struct ResolvedStyleSet {
// ==== replace ====
pub struct ResolvedStyleSet {
    /// HWPX 문서: 줄을 규칙 코어로 나눈다
    pub rule_lines: bool,
// ==== next ====
    ResolvedStyleSet {
        char_styles,
// ==== replace ====
    ResolvedStyleSet {
        rule_lines: doc_info.rule_lines,
        char_styles,
