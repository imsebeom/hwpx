// ==== find ====
/// 규칙으로 잰 (쪽, 위 간격 뺀 위치 HWPUNIT). 저장하지 않는다
// ==== replace ====
// [claude-hwpx rule-split] 표 나누기를 규칙 코어로
/// 규칙으로 나눈 표: (컨트롤, 0부터 센 쪽, 바깥 위, 바깥 아래, 마지막 조각 높이, 조각들). 저장하지 않는다
    #[serde(skip)]
    pub rule_split: Vec<(usize, u32, i32, i32, i32, Vec<RuleFrag>)>,
    /// 규칙으로 잰 (쪽, 위 간격 뺀 위치 HWPUNIT). 저장하지 않는다
// ==== next ====
            rule_pos: None,
            text: new_text,
// ==== replace ====
            rule_pos: None,
            rule_split: Vec::new(),
            text: new_text,
// ==== next ====
/// 글자 모양 참조
// ==== replace ====
/// 규칙으로 나눈 표 조각 하나
#[derive(Debug, Clone, Default, PartialEq, serde::Serialize)]
pub struct RuleFrag {
    pub start_row: usize,
    pub end_row: usize,
    pub start_cut: Vec<usize>,
    pub end_cut: Vec<usize>,
    /// 이어지는 첫 행의 높이
    pub start_h: Option<i32>,
    /// 잘린 끝 행의 이 조각 높이
    pub end_h: Option<i32>,
}

/// 글자 모양 참조
