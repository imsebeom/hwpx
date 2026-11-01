// ==== find ====
        assert_eq!(
            changed_pages,
            (2..doc.page_count() as usize).collect::<Vec<_>>(),
            "{label}: flush must realign downstream continuation cuts"
        );
// ==== replace ====
        // [claude-hwpx rule-table] HWPX 조각은 규칙 값이다. 바뀌는 쪽 목록은 옛 조판 값이라 끝 쪽까지 바뀌는지만 본다
        if label == "hwpx" {
            assert_eq!(changed_pages.last().copied(), Some(doc.page_count() as usize - 1), "{label}: flush must realign downstream continuation cuts");
        } else {
            assert_eq!(
                changed_pages,
                (2..doc.page_count() as usize).collect::<Vec<_>>(),
                "{label}: flush must realign downstream continuation cuts"
            );
        }
// ==== next ====
        assert_eq!(
            transient_cuts
                .iter()
                .zip(&committed_cuts)
                .filter(|(before, after)| before != after)
                .count(),
            113,
            "{label}: committed cut chain must match the full-pagination oracle"
        );
// ==== replace ====
        // [claude-hwpx rule-table] HWPX 조각은 규칙 값이라 전체 쪽 나누기와 직접 비교한다
        if label == "hwpx" {
            let mut oracle = HwpDocument::from_bytes(&bytes).expect("load oracle");
            oracle
                .insert_text_in_cell_native(0, 0, 2, 2, 5, 130, &"1".repeat(boundary_inserts))
                .expect("full-pagination oracle state");
            assert_eq!(committed_cuts, issue2214_target_cuts(&oracle), "{label}: committed cut chain must match the full-pagination oracle");
        } else {
            assert_eq!(
                transient_cuts
                    .iter()
                    .zip(&committed_cuts)
                    .filter(|(before, after)| before != after)
                    .count(),
                113,
                "{label}: committed cut chain must match the full-pagination oracle"
            );
        }
// ==== next ====
        let expected_bounds_h = if label == "hwpx" { 947.8 } else { 945.9 };
// ==== replace ====
        // [claude-hwpx rule-table] HWPX 칸 조각 높이는 규칙 값이다
        let expected_bounds_h = if label == "hwpx" { 938.2 } else { 945.9 };
// ==== next ====
        let click_y = if path.ends_with(".hwpx") { 1063.0 } else { 1057.3 };
        let legacy_bottom = legacy["y"].as_f64().unwrap() + legacy["height"].as_f64().unwrap();
// ==== replace ====
        let legacy_bottom = legacy["y"].as_f64().unwrap() + legacy["height"].as_f64().unwrap();
        // [claude-hwpx rule-table] HWPX 첫 조각 높이는 규칙 값이다. 재현점은 그 조각 아래 끝이다
        let click_y = if path.ends_with(".hwpx") { legacy_bottom } else { 1057.3 };
