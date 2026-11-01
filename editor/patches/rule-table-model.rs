// ==== find ====
    pub rule_rows: Option<Vec<i32>>,
// ==== replace ====
    pub rule_rows: Option<Vec<i32>>,
    /// 칸마다 규칙으로 잰 (내용 바닥, 배치). 칸 순서. 저장하지 않는다
    #[serde(skip)]
    pub rule_cells: Option<Vec<(i32, Vec<crate::model::paragraph::RuleCellItem>)>>,
