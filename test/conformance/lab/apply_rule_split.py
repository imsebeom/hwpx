"""표 나누기 결정을 규칙 코어로 넘긴다(HWPX, 한 단, 글 없는 앵커, 칸에 각주 없는 표).

코어(rule_flow_new.rs), .build 소스, 스킬 패치(rule-split-*), setup.mjs 를 함께 고친다. 다시 돌려도 같다.
"""

import shutil
from pathlib import Path

H = Path.home()
EDITOR = H / ".claude/skills/hwpx/editor"
SRC = EDITOR / ".build/rhwp/src"
PATCHES = EDITOR / "patches"
LAB = Path(__file__).resolve().parent
MARK = "// [claude-hwpx rule-split] 표 나누기를 규칙 코어로\n"

core = LAB / "rule_flow_new.rs"
s = core.read_bytes().decode("utf-8").replace("\r\n", "\n")


def rep(a, b):
    global s
    assert s.count(a) == 1, a
    s = s.replace(a, b)


if "fn split_table_frags" not in s:
    rep(
        "/// 표를 나눠 조각 높이 목록을 낸다. 첫 원소 0 이면 첫 조각을 놓지 못한 것이다\nfn split_table(doc: &Document, t: &Table, first_room: i32, page_room: i32) -> Option<Vec<i32>> {\n",
        "/// 표를 나눠 조각 높이 목록을 낸다. 첫 원소 0 이면 첫 조각을 놓지 못한 것이다\nfn split_table(doc: &Document, t: &Table, first_room: i32, page_room: i32) -> Option<Vec<i32>> {\n    split_table_frags(doc, t, first_room, page_room).map(|x| x.0)\n}\n\n/// 조각 높이와 조각마다의 행, 칸 줄 범위\nfn split_table_frags(doc: &Document, t: &Table, first_room: i32, page_room: i32) -> Option<(Vec<i32>, Vec<RuleFrag>)> {\n",
    )
    rep(
        "type CellLine = (i32, i32, i32);\n",
        "type CellLine = (i32, i32, i32);\n\npub use crate::model::paragraph::RuleFrag;\n",
    )
    rep(
        "struct RowCell {\n    pad: i32,\n",
        "struct RowCell {\n    col: u16,\n    pad: i32,\n",
    )
    rep(
        "cells[r0].push(RowCell { pad, decl, rs, lines: cell_lines(doc, c), header: c.is_header });\n",
        "cells[r0].push(RowCell { col: c.col, pad, decl, rs, lines: cell_lines(doc, c), header: c.is_header });\n",
    )
    rep(
        "    // 표 전체가 들어가면 나누지 않는다\n    if tops[rows] <= first_room + 1 {\n        return Some(vec![tops[rows]]);\n    }\n",
        "    for row in &mut cells {\n        row.sort_by_key(|c| c.col);\n    }\n    // 표 전체가 들어가면 나누지 않는다\n    if tops[rows] <= first_room + 1 {\n        return Some((vec![tops[rows]], Vec::new()));\n    }\n",
    )
    rep(
        "    let mut frags = Vec::new();\n    let (mut r, mut continued, mut room, mut first, mut guard) = (0usize, false, first_room, true, 0);\n",
        "    let mut frags = Vec::new();\n    let mut descs: Vec<RuleFrag> = Vec::new();\n    let mut consumed: Vec<Vec<usize>> = cells.iter().map(|row| vec![0; row.iter().filter(|c| c.rs == 1).count()]).collect();\n    let mut next_start_cut: Vec<usize> = Vec::new();\n    let (mut r, mut continued, mut room, mut first, mut guard) = (0usize, false, first_room, true, 0);\n",
    )
    rep(
        "        let start = r;\n        let mut cut = false;\n",
        "        let start = r;\n        let mut cut = false;\n        let start_cut = std::mem::take(&mut next_start_cut);\n        let mut start_h: Option<i32> = None;\n        let mut end_h: Option<i32> = None;\n        let mut end_cut: Vec<usize> = Vec::new();\n        let mut end_row: Option<usize> = None;\n",
    )
    rep(
        "                h + cs\n            } else {\n",
        "                if r == start {\n                    start_h = Some(h);\n                }\n                h + cs\n            } else {\n",
    )
    rep(
        "            let (mut placed, mut any) = (0, false);\n            for &i in &own {\n",
        "            let (mut placed, mut any) = (0, false);\n            for (oi, &i) in own.iter().enumerate() {\n",
    )
    rep(
        "                ls.drain(0..n);\n",
        "                ls.drain(0..n);\n                consumed[r][oi] += n;\n",
    )
    rep(
        "                continued = true;\n                cut = true;\n",
        "                continued = true;\n                cut = true;\n                end_h = Some(h);\n                end_cut = consumed[r].clone();\n                end_row = Some(r + 1);\n                next_start_cut = end_cut.clone();\n",
    )
    rep(
        "                if done && rest < 1283 {\n                    r += 1;\n                    continued = false;\n                }\n",
        "                if done && rest < 1283 {\n                    r += 1;\n                    continued = false;\n                    next_start_cut.clear();\n                }\n",
    )
    rep(
        "        frags.push(y);\n        first = false;\n        room = page_room;\n    }\n    Some(frags)\n}\n",
        "        descs.push(RuleFrag { start_row: start, end_row: end_row.unwrap_or(r), start_cut, end_cut, start_h, end_h });\n        frags.push(y);\n        first = false;\n        room = page_room;\n    }\n    Some((frags, descs))\n}\n",
    )
    # 구역을 쌓아 나뉠 표의 조각을 문단에 적는다
    rep(
        "/// 표 위치: (문단, 컨트롤, 쪽, 위치)\npub type RuleTop = (usize, usize, u32, i32);\n",
        "/// 표 위치: (문단, 컨트롤, 쪽, 위치)\npub type RuleTop = (usize, usize, u32, i32);\n\nthread_local! {\n    /// 쌓는 동안 나뉜 표의 조각을 모은다: (문단, 컨트롤, 0부터 센 쪽, 바깥 위, 바깥 아래, 마지막 조각 높이, 조각들)\n    static SPLITS: std::cell::RefCell<Vec<(usize, usize, u32, i32, i32, i32, Vec<RuleFrag>)>> = const { std::cell::RefCell::new(Vec::new()) };\n}\n",
    )
    rep(
        "                    Some(x) => {\n                        if x[0] > 0 {\n                            tops.push((pi, ci, f.page, top + a));\n                        }\n",
        "                    Some(x) => {\n                        if x[0] > 0 {\n                            tops.push((pi, ci, f.page, top + a));\n                            if let Some((_, d)) = split_table_frags(doc, t, bh - 1 - top - a - b, bh - 1 - a - b) {\n                                SPLITS.with(|v| v.borrow_mut().push((pi, ci, f.page - 1, a, b, x[x.len() - 1], d)));\n                            }\n                        }\n",
    )
    s += r"""
/// 나뉠 표의 조각을 문단에 적는다. 쪽 나누기 전에 부른다
pub fn fill_rule_split(doc: &mut Document) {
    for si in 0..doc.sections.len() {
        SPLITS.with(|v| v.borrow_mut().clear());
        let done = simulate_section(doc, &doc.sections[si]).is_some();
        let got = SPLITS.with(|v| std::mem::take(&mut *v.borrow_mut()));
        for p in &mut doc.sections[si].paragraphs {
            p.rule_split.clear();
        }
        if done {
            for (pi, ci, page, a, b, last, frags) in got {
                doc.sections[si].paragraphs[pi].rule_split.push((ci, page, a, b, last, frags));
            }
        }
    }
}
"""
    core.write_bytes(s.encode("utf-8"))
shutil.copyfile(core, SRC / "renderer/rule_flow.rs")
shutil.copyfile(core, PATCHES / "rule_flow_core.rs.txt")

FILL = (
    "    pub(crate) fn paginate(&mut self) {\n"
    '        if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_ROWS").is_err() {\n'
    "            crate::renderer::rule_flow::fill_rule_rows(&mut self.document);\n"
)
EDITS = {
    "model/paragraph.rs": [
        (
            "/// 규칙으로 잰 (쪽, 위 간격 뺀 위치 HWPUNIT). 저장하지 않는다\n",
            "/// 규칙으로 나눈 표: (컨트롤, 0부터 센 쪽, 바깥 위, 바깥 아래, 마지막 조각 높이, 조각들). 저장하지 않는다\n    #[serde(skip)]\n    pub rule_split: Vec<(usize, u32, i32, i32, i32, Vec<RuleFrag>)>,\n    /// 규칙으로 잰 (쪽, 위 간격 뺀 위치 HWPUNIT). 저장하지 않는다\n",
        ),
        (
            "            rule_pos: None,\n            text: new_text,\n",
            "            rule_pos: None,\n            rule_split: Vec::new(),\n            text: new_text,\n",
        ),
        (
            "/// 글자 모양 참조",
            "/// 규칙으로 나눈 표 조각 하나\n#[derive(Debug, Clone, Default, PartialEq, serde::Serialize)]\npub struct RuleFrag {\n    pub start_row: usize,\n    pub end_row: usize,\n    pub start_cut: Vec<usize>,\n    pub end_cut: Vec<usize>,\n    /// 이어지는 첫 행의 높이\n    pub start_h: Option<i32>,\n    /// 잘린 끝 행의 이 조각 높이\n    pub end_h: Option<i32>,\n}\n\n/// 글자 모양 참조",
        ),
    ],
    "diagnostics/ir_field_sweep.rs": [
        ("        rule_pos: _,\n", "        rule_pos: _,\n        rule_split: _,\n")
    ],
    "document_core/queries/rendering.rs": [
        (
            FILL,
            FILL
            + "            crate::renderer::rule_flow::fill_rule_split(&mut self.document);\n",
        ),
        (
            "        self.pending_pagination_job = None;\n"
            '        if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_ROWS").is_err() {\n'
            "            crate::renderer::rule_flow::fill_rule_rows(&mut self.document);\n",
            "        self.pending_pagination_job = None;\n"
            '        if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_ROWS").is_err() {\n'
            "            crate::renderer::rule_flow::fill_rule_rows(&mut self.document);\n"
            "            crate::renderer::rule_flow::fill_rule_split(&mut self.document);\n",
        ),
    ],
    "renderer/typeset.rs": [
        (
            "        let issue2424_pages_before = st.pages.len();\n\n        self.typeset_block_table_inner(\n",
            """        let issue2424_pages_before = st.pages.len();

        // 규칙이 나눈 표는 그 조각대로 놓는다
        st.ensure_page();
        let rule_split = para.rule_split.iter().find(|x| x.0 == ctrl_idx).filter(|x| {
            st.col_count == 1
                && x.1 as usize == st.pages.len() - 1
                && !para.text.chars().any(|c| c >= ' ')
                && !table.cells.iter().any(|c| {
                    c.paragraphs.iter().any(|q| q.controls.iter().any(|k| matches!(k, crate::model::control::Control::Footnote(_))))
                })
        });
        if let Some((_, _, a, b, last, frags)) = rule_split {
            let px = |h: i32| crate::renderer::hwpunit_to_px(h, self.dpi);
            let n = frags.len();
            for (i, fr) in frags.iter().enumerate() {
                st.current_items.push(PageItem::PartialTable {
                    para_index: para_idx,
                    control_index: ctrl_idx,
                    start_row: fr.start_row,
                    end_row: fr.end_row,
                    is_continuation: i > 0,
                    start_cut: fr.start_cut.clone(),
                    end_cut: fr.end_cut.clone(),
                    is_block_split: false,
                    row_cursor_is_nested: false,
                    end_row_height_override: fr.end_h.map(px),
                    start_row_height_override: fr.start_h.map(px),
                });
                if i + 1 < n {
                    st.advance_column_or_new_page();
                }
            }
            st.current_height = px(a + last + b);
            return;
        }

        self.typeset_block_table_inner(
""",
        )
    ],
    "renderer/layout/table_partial.rs": [
        (
            "        // ── 5. 표 노드 생성 ──\n",
            """        let table_y = match table.rule_top {
            Some((pg, y)) if !is_continuation && start_row == 0 && pg == self.rule_page.get() => {
                col_area.y + hwpunit_to_px(y, self.dpi)
            }
            _ => table_y,
        };

        // ── 5. 표 노드 생성 ──
""",
        )
    ],
}
ids = []
for rel, blocks in EDITS.items():
    p = SRC / rel
    raw = p.read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    t = raw.replace("\r\n", "\n")
    parts = []
    for i, (find, repl) in enumerate(blocks):
        marked = repl
        if i == 0:
            body = repl.lstrip()
            marked = (
                repl[: len(repl) - len(body)] + MARK + repl[len(repl) - len(body) :]
            )
        if marked not in t:
            assert t.count(find) == 1, (rel, find[:70], t.count(find))
            t = t.replace(find, marked)
        parts.append((find, marked))
    p.write_bytes((t.replace("\n", "\r\n") if crlf else t).encode("utf-8"))
    pid = "rule-split-" + rel.replace("/", "-").replace("_", "-").removesuffix(".rs")
    text = "\n// ==== next ====\n".join(
        f"{f.removesuffix(chr(10))}\n// ==== replace ====\n{r.removesuffix(chr(10))}"
        for f, r in parts
    )
    (PATCHES / f"{pid}.rs").write_text(
        "// ==== find ====\n" + text + "\n", encoding="utf-8", newline="\n"
    )
    ids.append((pid, f"src/{rel}"))

setup = EDITOR / "setup.mjs"
t = setup.read_bytes().decode("utf-8")
nl = "\r\n" if "\r\n" in t else "\n"
if "rule-split-" not in t:
    a = f"    ['rule-flow-renderer-height-measurer', 'src/renderer/height_measurer.rs'],{nl}"
    assert t.count(a) == 1
    t = t.replace(a, a + "".join(f"    ['{i}', '{f}'],{nl}" for i, f in ids))
    setup.write_bytes(t.encode("utf-8"))
print(len(ids), "패치")
