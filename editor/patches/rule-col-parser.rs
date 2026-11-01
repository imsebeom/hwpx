// ==== find ====
"BalancedNewspaper" => ColumnType::Distribute,
// ==== replace ====
"BalancedNewspaper" | "BALANCED_NEWSPAPER" => ColumnType::Distribute,
// ==== next ====
"Parallel" => ColumnType::Parallel,
// ==== replace ====
"Parallel" | "PARALLEL" => ColumnType::Parallel,
// ==== next ====
    para.hwpx_axis_shift = 8 * hwp5_only_leading_slots;
// ==== replace ====
    // 한/글 저장 textpos 는 구역 정의 자리까지 이미 센다(정답본 d324: 줄 시작 100 = 16 + 84). 올리지 않는다
    para.hwpx_axis_shift = 0;
    let _ = hwp5_only_leading_slots;
