// ==== find ====
    /// 잘린 끝 행의 이 조각 높이
    pub end_h: Option<i32>,
}
// ==== replace ====
    /// 잘린 끝 행의 이 조각 높이
    pub end_h: Option<i32>,
    /// 조각 높이
    pub height: i32,
    /// 이 표를 나눈 공간 (첫 조각, 뒤 조각)
    pub rooms: (i32, i32),
    /// 이 조각에 놓인 (행, 조각 위 끝 기준 위치)
    pub rows: Vec<(usize, i32)>,
    /// 앞에 다시 그리는 머리 행 수
    pub head_rows: usize,
    /// 이 조각에 놓인 칸
    pub cells: Vec<RuleFragCell>,
}

/// 칸 안 배치 한 항목. y 는 내용 위 끝 기준 HWPUNIT, 개체는 바깥 상자 위
#[derive(Debug, Clone, PartialEq, serde::Serialize)]
pub enum RuleCellItem {
    Line { para: usize, line: usize, y: i32 },
    Object { para: usize, control: usize, y: i32, rows: Option<(usize, usize)> },
}

/// 표 조각에 놓인 칸 하나
#[derive(Debug, Clone, Default, PartialEq, serde::Serialize)]
pub struct RuleFragCell {
    /// 표의 칸 순서
    pub cell: usize,
    pub y: i32,
    pub h: i32,
    /// 이 조각에 놓을 줄과 개체
    pub items: Vec<RuleCellItem>,
    /// 내용 바닥, 칸 안 여백 제외
    pub content: i32,
    /// 놓을 내용이 없다
    pub idle: bool,
    /// 앞 조각에서 이어졌다
    pub continued: bool,
    /// 다음 조각으로 이어진다
    pub next: bool,
}
