// ==== find ====
/// 규칙으로 잰 (쪽, 위 간격 뺀 위치 HWPUNIT). 저장하지 않는다
// ==== replace ====
// [claude-hwpx rule-lines] 저장 줄 없는 문단의 규칙 입력
/// 저장 줄 배치가 없을 때 규칙 코어가 쓰는 줄. 저장하지 않는다
    #[serde(skip)]
    pub rule_lines: Vec<LineSeg>,
    /// 규칙으로 잰 (쪽, 위 간격 뺀 위치 HWPUNIT). 저장하지 않는다
// ==== next ====
            rule_pos: None,
// ==== replace ====
            rule_pos: None,
            rule_lines: Vec::new(),
