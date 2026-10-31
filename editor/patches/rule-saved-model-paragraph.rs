// ==== find ====
/// 저장 줄 배치가 없을 때 규칙 코어가 쓰는 줄. 저장하지 않는다
// ==== replace ====
// [claude-hwpx rule-saved] 저장 줄 표지
/// line_segs 가 파일에 저장된 줄인지(엔진이 만든 줄이 아닌지). 저장하지 않는다
    #[serde(skip)]
    pub line_segs_saved: bool,
    /// 저장 줄 배치가 없을 때 규칙 코어가 쓰는 줄. 저장하지 않는다
// ==== next ====
            rule_lines: Vec::new(),
// ==== replace ====
            rule_lines: Vec::new(),
            line_segs_saved: false,
