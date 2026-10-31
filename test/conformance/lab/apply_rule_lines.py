"""저장 줄 배치가 없는 문단도 규칙 코어가 쓰도록 엔진 줄 나누기 결과를 규칙 전용 칸에 채운다.

저장값(line_segs)은 건드리지 않는다. 코어, .build 소스, 스킬 패치(rule-lines-*), setup.mjs 를 함께 고친다. 다시 돌려도 같다.
"""

import shutil
from pathlib import Path

H = Path.home()
EDITOR = H / ".claude/skills/hwpx/editor"
SRC = EDITOR / ".build/rhwp/src"
PATCHES = EDITOR / "patches"
LAB = Path(__file__).resolve().parent
MARK = "// [claude-hwpx rule-lines] 저장 줄 없는 문단의 규칙 입력\n"

core = LAB / "rule_flow_new.rs"
s = core.read_bytes().decode("utf-8").replace("\r\n", "\n")
a = """    let v: Vec<_> = p.line_segs.iter().filter(|s| s.tag & (1 << 17) != 0).collect();
    if v.is_empty() {
        p.line_segs.iter().collect()
    } else {
"""
b = """    let src = if p.line_segs.is_empty() { &p.rule_lines } else { &p.line_segs };
    let v: Vec<_> = src.iter().filter(|s| s.tag & (1 << 17) != 0).collect();
    if v.is_empty() {
        src.iter().collect()
    } else {
"""
if b not in s:
    assert s.count(a) == 1
    s = s.replace(a, b)
    core.write_bytes(s.encode("utf-8"))
shutil.copyfile(core, SRC / "renderer/rule_flow.rs")
shutil.copyfile(core, PATCHES / "rule_flow_core.rs.txt")

FN = """    /// 저장 줄 배치가 없는 문단에 엔진 줄 나누기 결과를 규칙 전용 칸으로 채운다
    fn fill_rule_lines(&mut self) {
        fn fill(p: &mut crate::model::paragraph::Paragraph, width: crate::renderer::layout_frame::ParagraphBox, styles: &crate::renderer::style_resolver::ResolvedStyleSet, dpi: f64) {
            if p.line_segs.is_empty() && p.rule_lines.is_empty() {
                let mut copy = p.clone();
                crate::renderer::composer::reflow_line_segs(&mut copy, width, styles, dpi);
                p.rule_lines = std::mem::take(&mut copy.line_segs);
            }
            for c in &mut p.controls {
                if let crate::model::control::Control::Table(t) = c {
                    table(t, styles, dpi);
                }
            }
        }
        fn table(t: &mut crate::model::table::Table, styles: &crate::renderer::style_resolver::ResolvedStyleSet, dpi: f64) {
            let owner_widths = t.paragraph_frame_owner_widths();
            let table_padding = t.padding;
            for (cell, owner) in t.cells.iter_mut().zip(owner_widths) {
                let pad = cell.paragraph_frame_padding(&table_padding);
                let inner = crate::renderer::composer::cell_inner_text_width(
                    crate::renderer::hwpunit_to_px(owner, dpi),
                    crate::renderer::hwpunit_to_px(pad.left as i32, dpi),
                    crate::renderer::hwpunit_to_px(pad.right as i32, dpi),
                    dpi,
                );
                for q in &mut cell.paragraphs {
                    fill(q, crate::renderer::layout_frame::ParagraphBox::content_width_px(inner, dpi), styles, dpi);
                }
            }
        }
        let dpi = self.dpi;
        for sec in &mut self.document.sections {
            let column_def = Self::find_initial_column_def(&sec.paragraphs);
            let layout = crate::renderer::page_layout::PageLayoutInfo::from_page_def(&sec.section_def.page_def, &column_def, dpi);
            let col_width = layout.column_areas.first().map(|a| a.width).unwrap_or(layout.body_area.width);
            for p in &mut sec.paragraphs {
                let style = self.styles.para_styles.get(p.para_shape_id as usize);
                let bx = crate::renderer::layout_frame::ParagraphBox::body_for_style(col_width, style, dpi);
                fill(p, bx, &self.styles, dpi);
            }
        }
    }

"""
GATE = '        if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_ROWS").is_err() {\n            crate::renderer::rule_flow::fill_rule_rows(&mut self.document);\n'
GATE2 = '        if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_ROWS").is_err() {\n            self.fill_rule_lines();\n            crate::renderer::rule_flow::fill_rule_rows(&mut self.document);\n'
EDITS = {
    "model/paragraph.rs": [
        (
            "/// 규칙으로 잰 (쪽, 위 간격 뺀 위치 HWPUNIT). 저장하지 않는다\n",
            "/// 저장 줄 배치가 없을 때 규칙 코어가 쓰는 줄. 저장하지 않는다\n    #[serde(skip)]\n    pub rule_lines: Vec<LineSeg>,\n    /// 규칙으로 잰 (쪽, 위 간격 뺀 위치 HWPUNIT). 저장하지 않는다\n",
        ),
        (
            "            rule_pos: None,\n",
            "            rule_pos: None,\n            rule_lines: Vec::new(),\n",
        ),
    ],
    "diagnostics/ir_field_sweep.rs": [
        ("        rule_split: _,\n", "        rule_split: _,\n        rule_lines: _,\n")
    ],
    "document_core/queries/rendering.rs": [
        (
            "/// 쪽수가 규칙과 같은 한 단 구역의 문단에 규칙 위치를 적는다\n",
            FN + "    /// 쪽수가 규칙과 같은 한 단 구역의 문단에 규칙 위치를 적는다\n",
        ),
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
            assert t.count(find) >= 1, (rel, find[:70])
            assert t.count(find) == 1, (rel, find[:70], t.count(find))
            t = t.replace(find, marked)
        parts.append((find, marked))
    if rel.endswith("rendering.rs"):
        # 쪽 나누기 두 입구에서 줄을 먼저 채운다. 패치 찾을 글이 겹치므로 입구 표지까지 붙여 한 곳씩 고친다
        for head in [
            "pub(crate) fn paginate(&mut self) {\n",
            "        self.pending_pagination_job = None;\n",
        ]:
            a = head + GATE
            b = head + GATE2
            if b not in t:
                assert t.count(a) == 1, head
                t = t.replace(a, b)
            parts.append((a, b))
    p.write_bytes((t.replace("\n", "\r\n") if crlf else t).encode("utf-8"))
    pid = "rule-lines-" + rel.replace("/", "-").replace("_", "-").removesuffix(".rs")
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
if "rule-lines-" not in t:
    a = f"    ['rule-split-renderer-layout-table-partial', 'src/renderer/layout/table_partial.rs'],{nl}"
    assert t.count(a) == 1
    t = t.replace(a, a + "".join(f"    ['{i}', '{f}'],{nl}" for i, f in ids))
    setup.write_bytes(t.encode("utf-8"))
print(len(ids), "패치")
