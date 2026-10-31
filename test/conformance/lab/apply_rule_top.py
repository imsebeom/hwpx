"""떠 있는 본문 표의 위치를 규칙 코어 값으로 그린다(HWPX). apply_rule_pos 뒤에 돌린다."""

import shutil
from pathlib import Path

SRC = Path.home() / ".claude/skills/hwpx/editor/.build/rhwp/src"
LAB = Path(__file__).resolve().parent


def patch(rel, pairs):
    p = SRC / rel
    raw = p.read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    s = raw.replace("\r\n", "\n")
    for a, b in pairs:
        if b in s:
            continue
        assert s.count(a) == 1, (rel, a)
        s = s.replace(a, b)
    if crlf:
        s = s.replace("\n", "\r\n")
    p.write_bytes(s.encode("utf-8"))


core = LAB / "rule_flow_new.rs"
s = core.read_bytes().decode("utf-8").replace("\r\n", "\n")
if "pub type RuleTop" not in s:
    for a, b in [
        (
            "/// 쌓는 중의 쪽 상태\n",
            "/// 표 위치: (문단, 컨트롤, 쪽, 위치)\npub type RuleTop = (usize, usize, u32, i32);\n\n/// 쌓는 중의 쪽 상태\n",
        ),
        (
            "pub fn simulate_section(doc: &Document, sec: &Section) -> Option<(u32, Vec<(u32, i32)>)> {\n",
            "pub fn simulate_section(doc: &Document, sec: &Section) -> Option<(u32, Vec<(u32, i32)>, Vec<RuleTop>)> {\n",
        ),
        (
            "    let mut out = Vec::with_capacity(sec.paragraphs.len());\n    let ps = &sec.paragraphs;\n    for (pi, p) in ps.iter().enumerate() {\n        let (prev, next) = para_spacing(doc, p);\n        let attr = doc.doc_info.para_shapes.get(p.para_shape_id as usize).map_or(0, |s| s.attr1);\n        if p.line_segs.is_empty() {\n            return None;\n        }\n        let page_break",
            "    let mut out = Vec::with_capacity(sec.paragraphs.len());\n    let mut tops: Vec<RuleTop> = Vec::new();\n    let ps = &sec.paragraphs;\n    for (pi, p) in ps.iter().enumerate() {\n        let (prev, next) = para_spacing(doc, p);\n        let attr = doc.doc_info.para_shapes.get(p.para_shape_id as usize).map_or(0, |s| s.attr1);\n        if p.line_segs.is_empty() {\n            return None;\n        }\n        let page_break",
        ),
        (
            "                    f.floats.push((org + off, org + off + a + h + b));\n                    continue;\n",
            "                    f.floats.push((org + off, org + off + a + h + b));\n                    if tbl.is_some() {\n                        tops.push((pi, ci, f.page, org + off + a));\n                    }\n                    continue;\n",
        ),
        (
            "                            let t2 = (bh - (a + h + b)).max(0);\n                            f.floats.push((t2, t2 + a + h + b));\n",
            "                            let t2 = (bh - (a + h + b)).max(0);\n                            f.floats.push((t2, t2 + a + h + b));\n                            tops.push((pi, ci, f.page, t2 + a));\n",
        ),
        (
            "                    None => f.floats.push((top, top + a + h + b)),\n                    Some(x) if x.len() == 1 => f.floats.push((top, top + a + x[0] + b)),\n                    Some(x) => {\n",
            "                    None => {\n                        f.floats.push((top, top + a + h + b));\n                        tops.push((pi, ci, f.page, top + a));\n                    }\n                    Some(x) if x.len() == 1 => {\n                        f.floats.push((top, top + a + x[0] + b));\n                        tops.push((pi, ci, f.page, top + a));\n                    }\n                    Some(x) => {\n                        if x[0] > 0 {\n                            tops.push((pi, ci, f.page, top + a));\n                        }\n",
        ),
        (
            "    Some((f.page, out))\n",
            "    Some((f.page, out, tops))\n",
        ),
    ]:
        assert s.count(a) == 1, a
        s = s.replace(a, b)
    core.write_bytes(s.encode("utf-8"))
shutil.copyfile(core, SRC / "renderer/rule_flow.rs")

patch(
    "bin/claude-linestarts.rs",
    [
        (
            "if let Some((pg, out)) = rhwp::renderer::rule_flow::simulate_section",
            "if let Some((pg, out, _)) = rhwp::renderer::rule_flow::simulate_section",
        )
    ],
)
patch(
    "model/table.rs",
    [
        (
            "    /// 규칙으로 잰 행 높이(HWPUNIT). 저장하지 않는다\n",
            "    /// 규칙으로 잰 (쪽, 위치 HWPUNIT). 저장하지 않는다\n    #[serde(skip)]\n    pub rule_top: Option<(u32, i32)>,\n    /// 규칙으로 잰 행 높이(HWPUNIT). 저장하지 않는다\n",
        )
    ],
)
patch(
    "diagnostics/ir_field_sweep.rs",
    [("        rule_rows: _,\n", "        rule_rows: _,\n        rule_top: _,\n")],
)
for rel in [
    "document_core/commands/object_ops/table.rs",
    "document_core/html_table_import.rs",
    "scaffold/builder.rs",
]:
    p = SRC / rel
    t = p.read_bytes().decode("utf-8")
    if "rule_top: None" not in t:
        t = t.replace("rule_rows: None,", "rule_rows: None, rule_top: None,")
        p.write_bytes(t.encode("utf-8"))
patch(
    "document_core/queries/rendering.rs",
    [
        (
            "            for (i, p) in doc.sections[si].paragraphs.iter_mut().enumerate() {\n                p.rule_pos = match (&sim, usable) {\n                    (Some((_, v)), true) => v.get(i).map(|&(pg, y)| (first + pg - 1, y - spacing[i])),\n                    _ => None,\n                };\n            }\n",
            "            for (i, p) in doc.sections[si].paragraphs.iter_mut().enumerate() {\n                p.rule_pos = match (&sim, usable) {\n                    (Some((_, v, _)), true) => v.get(i).map(|&(pg, y)| (first + pg - 1, y - spacing[i])),\n                    _ => None,\n                };\n                for (ci, c) in p.controls.iter_mut().enumerate() {\n                    if let crate::model::control::Control::Table(t) = c {\n                        t.rule_top = match (&sim, usable) {\n                            (Some((_, _, v)), true) => v.iter().find(|x| x.0 == i && x.1 == ci).map(|x| (first + x.2 - 1, x.3)),\n                            _ => None,\n                        };\n                    }\n                }\n            }\n",
        ),
        (
            "(Some((n, _)), Some((_, m, true))) => *n == m,",
            "(Some((n, _, _)), Some((_, m, true))) => *n == m,",
        ),
    ],
)
patch(
    "renderer/layout.rs",
    [
        (
            "    current_page_number: std::cell::Cell<u32>,\n",
            "    /// 지금 그리는 쪽 번호(규칙 위치 대조용)\n    rule_page: std::cell::Cell<u32>,\n    current_page_number: std::cell::Cell<u32>,\n",
        ),
        (
            "            current_page_number: std::cell::Cell::new(0),\n",
            "            rule_page: std::cell::Cell::new(u32::MAX),\n            current_page_number: std::cell::Cell::new(0),\n",
        ),
        (
            "            // 규칙 위치가 있으면 그 자리에 놓는다\n",
            "            self.rule_page.set(page_content.page_index);\n            // 규칙 위치가 있으면 그 자리에 놓는다\n",
        ),
    ],
)
patch(
    "renderer/layout/table_layout.rs",
    [
        (
            "        let inline_table_flow_y_shift = if inline_x_override.is_some() {\n",
            "        let table_y = match table.rule_top {\n            Some((pg, y)) if depth == 0 && !table.common.treat_as_char && pg == self.rule_page.get() => {\n                col_area.y + hwpunit_to_px(y, self.dpi)\n            }\n            _ => table_y,\n        };\n        let inline_table_flow_y_shift = if inline_x_override.is_some() {\n",
        )
    ],
)
print("ok")
