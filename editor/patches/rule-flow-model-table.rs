// ==== find ====
    /// 행별 셀 수 (HWP 스펙: UINT16[NRows])
// ==== replace ====
    // [claude-hwpx rule-flow] 규칙 코어 값(renderer/rule_flow.rs)
/// 규칙으로 잰 (쪽, 위치 HWPUNIT). 저장하지 않는다
    #[serde(skip)]
    pub rule_top: Option<(u32, i32)>,
    /// 규칙으로 잰 행 높이(HWPUNIT). 저장하지 않는다
    #[serde(skip)]
    pub rule_rows: Option<Vec<i32>>,
    /// 행별 셀 수 (HWP 스펙: UINT16[NRows])
