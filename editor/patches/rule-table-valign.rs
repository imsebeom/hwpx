// ==== find ====
    /// HWPX 문서: 줄을 규칙 코어로 나눈다
    pub rule_lines: bool,
}
// ==== replace ====
    /// HWPX 문서: 줄을 규칙 코어로 나눈다
    pub rule_lines: bool,
    /// 문단 세로 정렬(attr1 비트 20-21): 0 기준선, 1 위, 2 가운데, 3 아래
    pub vertical_alignment: u8,
}
// ==== next ====
            font_line_height: false,
            rule_lines: false,
// ==== replace ====
            font_line_height: false,
            rule_lines: false,
            vertical_alignment: 0,
// ==== next ====
        font_line_height: (ps.attr1 >> 22) & 1 != 0,
        rule_lines: false,
// ==== replace ====
        font_line_height: (ps.attr1 >> 22) & 1 != 0,
        rule_lines: false,
        vertical_alignment: ((ps.attr1 >> 20) & 3) as u8,
