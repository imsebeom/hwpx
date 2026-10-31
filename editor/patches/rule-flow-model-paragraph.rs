// ==== find ====
    /// 줄 레이아웃 정보
    pub line_segs: Vec<LineSeg>,
// ==== replace ====
    // [claude-hwpx rule-flow] 규칙 코어 값(renderer/rule_flow.rs)
/// 규칙으로 잰 (쪽, 위 간격 뺀 위치 HWPUNIT). 저장하지 않는다
    #[serde(skip)]
    pub rule_pos: Option<(u32, i32)>,
    /// 줄 레이아웃 정보
    pub line_segs: Vec<LineSeg>,
// ==== next ====
        Paragraph {
            text: new_text,
// ==== replace ====
        Paragraph {
            rule_pos: None,
            text: new_text,
