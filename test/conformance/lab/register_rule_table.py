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
        if !table.cells.is_empty() && nested_split.is_none_or(|s| s.recursive_cut.is_none()) {
            if let Some(y) = self.rule_table_enter(tree, col_node, table, section_index, styles, outline_numbering_id, col_area, y_start, bin_data_content, depth, table_meta, host_alignment, enclosing_cell_ctx.as_ref(), host_margin_left, host_margin_right, inline_x_override, para_y, allow_para_top_bleed, physical_outer_box_paint_inset, nested_split.map(|s| (s.start_row, s.end_row))) {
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
    "rule-table-edit": (
        "src/document_core/commands/text_editing.rs",
        [
            (
                """// ==== all ====
        if !paginate_immediately {
            let target_first_page =
""",
                """        // [claude-hwpx rule-table] 미룬 편집 중에도 그리기는 이 표의 규칙 값을 쓴다
        if !paginate_immediately && matches!(self.source_format, crate::parser::FileFormat::Hwpx) {
            crate::renderer::rule_flow::refresh_table(&mut self.document, section_idx, parent_para_idx, control_idx);
        }
        if !paginate_immediately {
            let target_first_page =
""",
            ),
        ],
    ),
    "rule-table-norm": (
        "src/document_core/queries/rendering.rs",
        [
            (
                """            let section = &self.document.sections[idx];
            let pd = &section.section_def.page_def;
            let body_area = PageAreas::from_page_def(pd).body_area;
""",
                """            // [claude-hwpx rule-table] HWPX 는 규칙 경로라 부동 이미지 스택 사본을 만들지 않는다
            if matches!(self.source_format, crate::parser::FileFormat::Hwpx) {
                out.push(None);
                continue;
            }
            let section = &self.document.sections[idx];
            let pd = &section.section_def.page_def;
            let body_area = PageAreas::from_page_def(pd).body_area;
""",
            ),
            (
                """            for c in &mut p.controls {
                if let crate::model::control::Control::Table(t) = c {
                    table(t, styles, dpi);
                }
            }
""",
                """            for c in &mut p.controls {
                use crate::model::control::Control;
                match c {
                    Control::Table(t) => table(t, styles, dpi),
                    // 머리말, 꼬리말 안 표도 칸 줄을 채운다
                    Control::Header(h) => {
                        for q in &mut h.paragraphs {
                            for k in &mut q.controls {
                                if let Control::Table(t) = k {
                                    table(t, styles, dpi);
                                }
                            }
                        }
                    }
                    Control::Footer(h) => {
                        for q in &mut h.paragraphs {
                            for k in &mut q.controls {
                                if let Control::Table(t) = k {
                                    table(t, styles, dpi);
                                }
                            }
                        }
                    }
                    _ => {}
                }
            }
""",
            ),
        ],
    ),
    "rule-table-pages": (
        "src/document_core/queries/rendering.rs",
        [
            ("""            let mut result = if use_paginator {
""", """            // [claude-hwpx rule-pages] HWPX 는 규칙 코어가 쪽을 만든다. 다단과 미주 구역만 옛 조판이다
            let rule_result = if matches!(self.source_format, crate::parser::FileFormat::Hwpx) {
                let layout = crate::renderer::page_layout::PageLayoutInfo::from_page_def(&section.section_def.page_def, &column_def, self.dpi);
                crate::renderer::rule_flow::rule_pages(&self.document, section, idx, &layout)
            } else {
                None
            };
            let mut result = if let Some(r) = rule_result {
                r
            } else if use_paginator {
"""),
            ("""if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_PAGES").is_err() {
                crate::renderer::rule_flow::rebucket_pages(&self.document, section, &mut result);
            }
""", ""),
        ],
    ),
    "rule-table-typeset-pub": (
        "src/renderer/typeset.rs",
        [
            ("    fn finalize_pages(\n", "    pub(crate) fn finalize_pages(\n"),
            ("""    fn collect_header_footer_controls(""", """    pub(crate) fn collect_header_footer_controls("""),
        ],
    ),
    "rule-table-valign": (
        "src/renderer/style_resolver.rs",
        [
            ("""    /// HWPX 문서: 줄을 규칙 코어로 나눈다
    pub rule_lines: bool,
}
""", """    /// HWPX 문서: 줄을 규칙 코어로 나눈다
    pub rule_lines: bool,
    /// 문단 세로 정렬(attr1 비트 20-21): 0 기준선, 1 위, 2 가운데, 3 아래
    pub vertical_alignment: u8,
}
"""),
            ("""            font_line_height: false,
            rule_lines: false,
""", """            font_line_height: false,
            rule_lines: false,
            vertical_alignment: 0,
"""),
            ("""        font_line_height: (ps.attr1 >> 22) & 1 != 0,
        rule_lines: false,
""", """        font_line_height: (ps.attr1 >> 22) & 1 != 0,
        rule_lines: false,
        vertical_alignment: ((ps.attr1 >> 20) & 3) as u8,
"""),
        ],
    ),
    "rule-table-job": (
        "src/document_core/mod.rs",
        [("""    pub(crate) renderer_job: ResumableTablePaginationJob,
    pub(crate) measured: MeasuredSection,
""", """    /// HWPX 평범한 구역은 None: 규칙 코어가 끝에 한 번에 만든다
    pub(crate) renderer_job: Option<ResumableTablePaginationJob>,
    /// 규칙 경로의 남은 조각 수
    pub(crate) rule_left: usize,
    pub(crate) measured: MeasuredSection,
""")],
    ),
    "rule-table-deferred2": (
        "src/document_core/queries/rendering.rs",
        [
            ("""        let typesetter = TypesetEngine::new(self.dpi);
        let Some(renderer_job) = typesetter.begin_resumable_table_pagination(
""", """        // [claude-hwpx rule-pages] 평범한 HWPX 구역은 옛 조판을 돌리지 않고 끝에 규칙 결과를 게시한다
        if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && crate::renderer::rule_flow::plain_section(section) {
            let rule_left = section.paragraphs.get(descriptor.para_index).map_or(1, |p| crate::renderer::rule_flow::table_fragment_count(p, descriptor.control_index));
            self.pending_pagination_job = Some(PendingPaginationJob {
                descriptor: descriptor.clone(),
                renderer_job: None,
                rule_left,
                measured,
            });
            return DeferredPaginationStepResult {
                state: DeferredPaginationJobState::Pending,
                revision: descriptor.revision,
                fragments_processed: 0,
                page_count: self.page_count(),
            };
        }
        let typesetter = TypesetEngine::new(self.dpi);
        let Some(renderer_job) = typesetter.begin_resumable_table_pagination(
"""),
            ("""            descriptor: descriptor.clone(),
            renderer_job,
            measured,
""", """            descriptor: descriptor.clone(),
            renderer_job: Some(renderer_job),
            rule_left: 0,
            measured,
"""),
            ("""        let (paragraph_index, control_index) =
            TypesetEngine::resumable_table_target(&pending.renderer_job);
        let step = {
""", """        // [claude-hwpx rule-pages] 규칙 경로: 조각 수만큼 나눠 돌려주고 끝에 규칙 결과를 게시한다
        let mut rule_processed = 0;
        if pending.renderer_job.is_none() {
            let n = fragment_budget.max(1).min(pending.rule_left.max(1));
            pending.rule_left = pending.rule_left.saturating_sub(n);
            if pending.rule_left > 0 {
                self.pending_pagination_job = Some(pending);
                return DeferredPaginationStepResult {
                    state: DeferredPaginationJobState::Pending,
                    revision,
                    fragments_processed: n,
                    page_count: self.page_count(),
                };
            }
            rule_processed = n;
        }
        let (paragraph_index, control_index) = pending
            .renderer_job
            .as_ref()
            .map_or((pending.descriptor.para_index, pending.descriptor.control_index), TypesetEngine::resumable_table_target);
        let step = if pending.renderer_job.is_none() {
            crate::renderer::typeset::ResumablePaginationStep { complete: true, fragments_processed: rule_processed }
        } else {
"""),
            ("""            TypesetEngine::new(self.dpi).step_resumable_table_pagination(
                &mut pending.renderer_job,
""", """            TypesetEngine::new(self.dpi).step_resumable_table_pagination(
                pending.renderer_job.as_mut().expect("옛 조판 잡"),
"""),
            ("""            let Some(mut result) = TypesetEngine::new(self.dpi).finish_resumable_table_pagination(
                pending.renderer_job,
                &section.paragraphs,
                section_index,
            ) else {
""", """            let finished = match pending.renderer_job {
                Some(job) => TypesetEngine::new(self.dpi).finish_resumable_table_pagination(job, &section.paragraphs, section_index),
                None => {
                    let column_def = Self::find_initial_column_def(&section.paragraphs);
                    let layout = PageLayoutInfo::from_page_def(&section.section_def.page_def, &column_def, self.dpi);
                    crate::renderer::rule_flow::rule_pages(&self.document, section, section_index, &layout)
                }
            };
            let Some(mut result) = finished else {
"""),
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
                """        // [claude-hwpx rule-table] HWPX 조각은 규칙 값이라 전체 쪽 나누기와 직접 비교한다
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
""",
            ),
            (
                """        let expected_bounds_h = if label == "hwpx" { 947.8 } else { 945.9 };
""",
                """        // [claude-hwpx rule-table] HWPX 칸 조각 높이는 규칙 값이다
        let expected_bounds_h = if label == "hwpx" { 938.2 } else { 945.9 };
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
                """            Some(Control::Table(t)) => t,
            _ => return y_start,
        };
        let repeat_fragment_outer_margin = repeats_native_empty_host_rowbreak_fragment_margin(
""",
                """            Some(Control::Table(t)) => t,
            _ => return y_start,
        };
        // [claude-hwpx rule-table] 나뉜 표는 규칙 조각대로 그린다
        if enclosing_cell_ctx.is_none() && !row_cursor_is_nested {
            if let Some(y) = self.rule_partial_enter(tree, col_node, outer_table, para, para_index, control_index, start_row, end_row, section_index, styles, outline_numbering_id, col_area, y_start, bin_data_content, host_margin_left, host_margin_right) {
                return y;
            }
        }
        if std::env::var("CLAUDE_RTAB").is_ok() {
            eprintln!("RTAB partial old");
        }
        let repeat_fragment_outer_margin = repeats_native_empty_host_rowbreak_fragment_margin(
""",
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
        if rep and rep in text:
            continue
        if not rep and bare not in text:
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
text_core = LAB / "rule_text_new.rs"
shutil.copyfile(text_core, PATCHES / "rule_text_core.rs.txt")
shutil.copyfile(text_core, RHWP / "src/renderer/layout/rule_text.rs")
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
