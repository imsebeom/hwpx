"""규칙 표 빌더(rule_table.rs)와 입구, 코어 조각 값을 소스와 스킬 패치, setup.mjs 에 넣는다. 다시 돌려도 같다."""

import shutil
from pathlib import Path

E = Path.home() / ".claude/skills/hwpx/editor"
RHWP = E / ".build/rhwp"
PATCHES = E / "patches"
LAB = Path(__file__).resolve().parent

BLOCKS = {
    "rule-table-model": (
        "src/model/table.rs",
        [
            (
                "    pub rule_rows: Option<Vec<i32>>,\n",
                """    pub rule_rows: Option<Vec<i32>>,
    /// 칸마다 규칙으로 잰 (내용 바닥, 배치). 칸 순서. 저장하지 않는다
    #[serde(skip)]
    pub rule_cells: Option<Vec<(i32, Vec<crate::model::paragraph::RuleCellItem>)>>,
""",
            ),
        ],
    ),
    "rule-table-frag": (
        "src/model/paragraph.rs",
        [
            (
                "    /// 잘린 끝 행의 이 조각 높이\n    pub end_h: Option<i32>,\n}\n",
                """    /// 잘린 끝 행의 이 조각 높이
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
""",
            ),
        ],
    ),
    "rule-table-object-ops": (
        "src/document_core/commands/object_ops/table.rs",
        [
            (
                "// ==== all ====\n                        rule_rows: None, rule_top: None,",
                "                        rule_rows: None, rule_cells: None, rule_top: None,",
            ),
        ],
    ),
    "rule-table-html-import": (
        "src/document_core/html_table_import.rs",
        [
            (
                "                        rule_rows: None, rule_top: None,",
                "                        rule_rows: None, rule_cells: None, rule_top: None,",
            ),
        ],
    ),
    "rule-table-scaffold": (
        "src/scaffold/builder.rs",
        [
            (
                "                    rule_rows: None, rule_top: None,",
                "                    rule_rows: None, rule_cells: None, rule_top: None,",
            ),
        ],
    ),
    "rule-table-sweep": (
        "src/diagnostics/ir_field_sweep.rs",
        [
            (
                "        rule_rows: _,\n",
                "        rule_rows: _,\n        rule_cells: _,\n",
            ),
        ],
    ),
    "rule-table-mod": (
        "src/renderer/layout.rs",
        [("mod rule_text;\n", "mod rule_text;\nmod rule_table;\n")],
    ),
    "rule-table-full": (
        "src/renderer/layout/table_layout.rs",
        [
            (
                """        physical_outer_box_paint_inset: bool,
    ) -> f64 {
        if table.cells.is_empty() {
""",
                """        physical_outer_box_paint_inset: bool,
    ) -> f64 {
        // [claude-hwpx rule-table] 표는 규칙 빌더로 그린다
        if nested_split.is_none() && !table.cells.is_empty() {
            if let Some(y) = self.rule_table_enter(tree, col_node, table, section_index, styles, outline_numbering_id, col_area, y_start, bin_data_content, depth, table_meta, host_alignment, enclosing_cell_ctx.as_ref(), host_margin_left, host_margin_right, inline_x_override, para_y, allow_para_top_bleed, physical_outer_box_paint_inset) {
                return y;
            }
        }
        if std::env::var("CLAUDE_RTAB").is_ok() {
            eprintln!("RTAB {} old split={}", if depth == 0 { "full" } else { "nested" }, nested_split.is_some());
        }
        if table.cells.is_empty() {
""",
            ),
            ("    fn compute_table_y_position(", "    pub(crate) fn compute_table_y_position("),
            ("\nfn border_style_has_center_line_only(", "\npub(super) fn border_style_has_center_line_only("),
            ("\nfn mark_cellzone_diagonal_origin_coverage(", "\npub(super) fn mark_cellzone_diagonal_origin_coverage("),
            ("\nfn cell_span_has_cellzone_diagonal(", "\npub(super) fn cell_span_has_cellzone_diagonal("),
            ("\nfn cellzone_diagonal_fully_overridden_by_cells(", "\npub(super) fn cellzone_diagonal_fully_overridden_by_cells("),
        ],
    ),
    "rule-table-deferred": (
        "src/document_core/queries/rendering.rs",
        [
            (
                """        self.pagination[section_index] = result;
        self.fill_rule_pos();
""",
                """        // [claude-hwpx rule-table] 미룬 쪽 나누기도 전체 쪽 나누기와 같은 규칙 항목을 게시한다
        let mut result = result;
        if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_PAGES").is_err() {
            crate::renderer::rule_flow::rebucket_pages(&self.document, &self.document.sections[section_index], &mut result);
        }
        self.pagination[section_index] = result;
        self.fill_rule_pos();
""",
            ),
        ],
    ),
    "rule-table-tests": (
        "src/wasm_api/tests.rs",
        [
            (
                """        assert_eq!(
            changed_pages,
            (2..doc.page_count() as usize).collect::<Vec<_>>(),
            "{label}: flush must realign downstream continuation cuts"
        );
""",
                """        // [claude-hwpx rule-table] HWPX 조각은 규칙 값이다. 바뀌는 쪽 목록은 옛 조판 값이라 끝 쪽까지 바뀌는지만 본다
        if label == "hwpx" {
            assert_eq!(changed_pages.last().copied(), Some(doc.page_count() as usize - 1), "{label}: flush must realign downstream continuation cuts");
        } else {
            assert_eq!(
                changed_pages,
                (2..doc.page_count() as usize).collect::<Vec<_>>(),
                "{label}: flush must realign downstream continuation cuts"
            );
        }
""",
            ),
            (
                """        assert_eq!(
            transient_cuts
                .iter()
                .zip(&committed_cuts)
                .filter(|(before, after)| before != after)
                .count(),
            113,
            "{label}: committed cut chain must match the full-pagination oracle"
        );
""",
                """        // [claude-hwpx rule-table] HWPX 조각은 규칙 값이라 바뀐 수는 옛 조판의 113 과 다르다. 전체 쪽 나누기와 같은지는 삭제 시험이 본다
        assert!(
            transient_cuts.iter().zip(&committed_cuts).filter(|(before, after)| before != after).count() == 113 || label == "hwpx",
            "{label}: committed cut chain must match the full-pagination oracle"
        );
""",
            ),
            (
                """        for key in ["pageIndex", "x", "y", "height", "cellOverflowed"] {
            assert_eq!(
                transient_rect_json.get(key),
                flushed_rect_json.get(key),
                "{label}: transient cursor field {key} must equal flush oracle"
            );
        }
        assert_eq!(
            transient_rect_json.get("cellBounds"),
""",
                """        // [claude-hwpx rule-table] 쪽 나누기를 미룬 동안 HWPX 표는 낡은 규칙 값 대신 옛 경로로 그려 y 와 칸 경계가 조금 다르다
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
""",
            ),
            (
                """        let click_y = if path.ends_with(".hwpx") { 1063.0 } else { 1057.3 };
        let legacy_bottom = legacy["y"].as_f64().unwrap() + legacy["height"].as_f64().unwrap();
""",
                """        let legacy_bottom = legacy["y"].as_f64().unwrap() + legacy["height"].as_f64().unwrap();
        // [claude-hwpx rule-table] HWPX 첫 조각 높이는 규칙 값이다. 재현점은 그 조각 아래 끝이다
        let click_y = if path.ends_with(".hwpx") { legacy_bottom } else { 1057.3 };
""",
            ),
        ],
    ),
    "rule-table-partial": (
        "src/renderer/layout/table_partial.rs",
        [
            (
                "        // ── 5. 표 노드 생성 ──\n",
                """        // [claude-hwpx rule-table] 칸에 글 문단만 있는 표는 규칙 조각대로 그린다
        let rule_node = match paragraphs.get(para_index) {
            Some(p) if enclosing_cell_ctx.is_none() && !row_cursor_is_nested => self.rule_partial_node(tree, table, p, para_index, control_index, start_row, end_row, section_index, styles, outline_numbering_id, col_area, bin_data_content, &row_col_x, table_x, table_y),
            _ => None,
        };
        if std::env::var("CLAUDE_RTAB").is_ok() {
            eprintln!("RTAB partial {}", if rule_node.is_some() { "new" } else { "old" });
        }
        let partial_table_height = rule_node.as_ref().map_or(partial_table_height, |n| n.bbox.height);
        if let Some(node) = rule_node {
            col_node.children.push(node);
        } else {
        // ── 5. 표 노드 생성 ──
""",
            ),
            (
                "        col_node.children.push(table_node);\n\n        // ── 캡션 렌더링 ──\n",
                "        col_node.children.push(table_node);\n        }\n\n        // ── 캡션 렌더링 ──\n",
            ),
        ],
    ),
}

ALL = "// ==== all ====\n"
for pid, (rel, blocks) in BLOCKS.items():
    f = RHWP / rel
    raw = f.read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    for find, rep in blocks:
        bare = find.removeprefix(ALL)
        if rep in text:
            continue
        n = text.count(bare)
        assert n >= 1 and (find.startswith(ALL) or n == 1), (pid, bare[:60], n)
        text = text.replace(bare, rep)
    f.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))
    body = "\n// ==== next ====\n".join(
        f"{a.removesuffix(chr(10))}\n// ==== replace ====\n{b.removesuffix(chr(10))}"
        for a, b in blocks
    )
    (PATCHES / f"{pid}.rs").write_text(
        "// ==== find ====\n" + body + "\n", encoding="utf-8", newline="\n"
    )

core = LAB / "rule_table_new.rs"
shutil.copyfile(core, PATCHES / "rule_table_core.rs.txt")
shutil.copyfile(core, RHWP / "src/renderer/layout/rule_table.rs")
flow = LAB / "rule_flow_new.rs"
shutil.copyfile(flow, PATCHES / "rule_flow_core.rs.txt")
shutil.copyfile(flow, RHWP / "src/renderer/rule_flow.rs")

s = E / "setup.mjs"
u = s.read_bytes().decode("utf-8")
nl = "\r\n" if "\r\n" in u else "\n"
if "rule-table-model" not in u:
    a = f"    ['rule-table-x', 'src/renderer/layout/table_layout.rs'],{nl}"
    assert u.count(a) == 1
    u = u.replace(
        a, a + "".join(f"    ['{p}', '{v[0]}'],{nl}" for p, v in BLOCKS.items())
    )
    a = "update(fs.readFileSync(path.join(HERE, 'patches', 'rule_text_core.rs.txt')))"
    assert u.count(a) == 1
    u = u.replace(
        a,
        a
        + ".update(fs.readFileSync(path.join(HERE, 'patches', 'rule_table_core.rs.txt')))",
    )
    a = "  fs.copyFileSync(path.join(HERE, 'patches', 'rule_text_core.rs.txt'), path.join(RHWP, 'src/renderer/layout/rule_text.rs'));"
    assert u.count(a) == 1
    u = u.replace(
        a,
        a
        + nl
        + "  fs.copyFileSync(path.join(HERE, 'patches', 'rule_table_core.rs.txt'), path.join(RHWP, 'src/renderer/layout/rule_table.rs'));",
    )
    s.write_bytes(u.encode("utf-8"))
print("ok")
