// ==== find ====
    pub rule_rows: Option<Vec<i32>>,
// ==== replace ====
    pub rule_rows: Option<Vec<i32>>,
    /// 칸마다 규칙으로 잰 내용 바닥(HWPUNIT, 칸 순서). 저장하지 않는다
    #[serde(skip)]
    pub rule_bottoms: Option<Vec<i32>>,
