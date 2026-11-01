// ==== find ====
    /// 잘린 끝 행의 이 조각 높이
    pub end_h: Option<i32>,
}
// ==== replace ====
    /// 잘린 끝 행의 이 조각 높이
    pub end_h: Option<i32>,
    /// 조각 높이
    pub height: i32,
    /// 이 조각에 놓인 (행, 조각 위 끝 기준 위치)
    pub rows: Vec<(usize, i32)>,
    /// 앞에 다시 그리는 머리 행 수
    pub head_rows: usize,
    /// 이 조각에 놓인 칸
    pub cells: Vec<RuleFragCell>,
}

/// 표 조각에 놓인 칸 하나
#[derive(Debug, Clone, Default, PartialEq, serde::Serialize)]
pub struct RuleFragCell {
    /// 표의 칸 순서
    pub cell: usize,
    pub y: i32,
    pub h: i32,
    /// 이 조각 내용의 시작과 끝 (문단, 줄)
    pub from: (usize, usize),
    pub to: (usize, usize),
    /// 내용 바닥, 칸 안 여백 제외
    pub content: i32,
    /// 놓을 내용이 없다
    pub idle: bool,
    /// 앞 조각에서 이어졌다
    pub continued: bool,
    /// 다음 조각으로 이어진다
    pub next: bool,
}
