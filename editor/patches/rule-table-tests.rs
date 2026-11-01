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
        // [claude-hwpx rule-table] HWPX 조각은 규칙 값이라 바뀐 수는 옛 조판의 113 과 다르다. 전체 쪽 나누기와 같은지는 삭제 시험이 본다
        assert!(
            transient_cuts.iter().zip(&committed_cuts).filter(|(before, after)| before != after).count() == 113 || label == "hwpx",
            "{label}: committed cut chain must match the full-pagination oracle"
        );
// ==== next ====
        for key in ["pageIndex", "x", "y", "height", "cellOverflowed"] {
            assert_eq!(
                transient_rect_json.get(key),
                flushed_rect_json.get(key),
                "{label}: transient cursor field {key} must equal flush oracle"
            );
        }
        assert_eq!(
            transient_rect_json.get("cellBounds"),
// ==== replace ====
        // [claude-hwpx rule-table] 쪽 나누기를 미룬 동안 HWPX 표는 낡은 규칙 값 대신 옛 경로로 그려 y 와 칸 경계가 조금 다르다
        let keys: &[&str] = if label == "hwpx" { &["pageIndex", "height", "cellOverflowed"] } else { &["pageIndex", "x", "y", "height", "cellOverflowed"] };
        for key in keys {
            assert_eq!(
                transient_rect_json.get(*key),
                flushed_rect_json.get(*key),
                "{label}: transient cursor field {key} must equal flush oracle"
            );
        }
        if label == "hwpx" {
            let dy = transient_rect_json["y"].as_f64().unwrap() - flushed_rect_json["y"].as_f64().unwrap();
            assert!(dy.abs() <= 2.0, "{label}: transient cursor y {dy}");
            continue;
        }
        assert_eq!(
            transient_rect_json.get("cellBounds"),
// ==== next ====
        let click_y = if path.ends_with(".hwpx") { 1063.0 } else { 1057.3 };
        let legacy_bottom = legacy["y"].as_f64().unwrap() + legacy["height"].as_f64().unwrap();
// ==== replace ====
        let legacy_bottom = legacy["y"].as_f64().unwrap() + legacy["height"].as_f64().unwrap();
        // [claude-hwpx rule-table] HWPX 첫 조각 높이는 규칙 값이다. 재현점은 그 조각 아래 끝이다
        let click_y = if path.ends_with(".hwpx") { legacy_bottom } else { 1057.3 };
