"""규칙 코어의 단, 미주 연결 패치를 만들어 setup 목록에 넣는다. 한 번만 돌린다."""

import shutil
from pathlib import Path

LAB = Path(__file__).resolve().parent
ED = Path.home() / ".claude/skills/hwpx/editor"
PATCHES = ED / "patches"
WORK = ED / ".build/rhwp/src/renderer/rule_flow.rs"

RD = "src/document_core/queries/rendering.rs"
P = {
    ("rule-col-typeset", "src/renderer/typeset.rs"): [
        (
            "fn prepend_endnote_marker_text(para",
            "pub(crate) fn prepend_endnote_marker_text(para",
        ),
        (
            "                        color: shape.separator_color,\n                    });\n                    st.current_endnote_flow = true;",
            "                        color: shape.separator_color,\n                        rule_y: None,\n                    });\n                    st.current_endnote_flow = true;",
        ),
        (
            "            endnote_paragraphs: state.endnote_paragraphs,\n",
            "            endnote_paragraphs: state.endnote_paragraphs,\n            endnote_rule_pos: Vec::new(),\n",
        ),
        (
            "            endnote_paragraphs: st.endnote_paragraphs,\n",
            "            endnote_paragraphs: st.endnote_paragraphs,\n            endnote_rule_pos: Vec::new(),\n",
        ),
    ],
    ("rule-col-pagination", "src/renderer/pagination.rs"): [
        (
            "    pub endnote_paragraphs: Vec<crate::model::paragraph::Paragraph>,\n",
            "    pub endnote_paragraphs: Vec<crate::model::paragraph::Paragraph>,\n    /// 규칙 경로: 미주 문단마다 (슬롯, 위치). 옛 경로는 비어 있다\n    pub endnote_rule_pos: Vec<Option<(u32, i32)>>,\n",
        ),
        (
            "        /// 구분선 색상\n        color: crate::model::ColorRef,\n    },\n}\n",
            "        /// 구분선 색상\n        color: crate::model::ColorRef,\n        /// 규칙 경로: 구분선 앞 내용 바닥(단 위 기준)\n        rule_y: Option<i32>,\n    },\n}\n",
        ),
        (
            "                line_width,\n                color,\n            } => PageItem::EndnoteSeparator {\n",
            "                line_width,\n                color,\n                rule_y,\n            } => PageItem::EndnoteSeparator {\n                rule_y: *rule_y,\n",
        ),
    ],
    ("rule-col-engine", "src/renderer/pagination/engine.rs"): [
        (
            "            endnote_paragraphs: Vec::new(),\n",
            "            endnote_paragraphs: Vec::new(),\n            endnote_rule_pos: Vec::new(),\n",
        ),
    ],
    ("rule-col-layout", "src/renderer/layout.rs"): [
        (
            "                line_width,\n                color,\n            } => {\n                y_offset = self.layout_endnote_separator_item(\n",
            "                line_width,\n                color,\n                rule_y,\n            } => {\n                if let Some(v) = rule_y {\n                    y_offset = ctx.col_area.y + hwpunit_to_px(*v, self.dpi);\n                }\n                y_offset = self.layout_endnote_separator_item(\n",
        ),
        (
            "            self.rule_page.set(page_content.page_index);\n",
            "            self.rule_page.set(page_content.page_index + zone_layout.rule_col.map_or(0, |c| c.0));\n",
        ),
        (
            "            let col_area = if current_zone_start_y > col_area_base.y {\n",
            "            let col_area = if let Some((_, base)) = zone_layout.rule_col {\n                let y = hwpunit_to_px(base, self.dpi);\n                LayoutRect { x: col_area_base.x, y: col_area_base.y + y, width: col_area_base.width, height: (col_area_base.height - y).max(0.0) }\n            } else if current_zone_start_y > col_area_base.y {\n",
        ),
        (
            "        let layout_info = PageLayoutInfo {\n",
            "        let layout_info = PageLayoutInfo {\n            rule_col: None,\n",
        ),
        (
            "                if pg == page_content.page_index {\n                    y_offset = col_area.y + hwpunit_to_px(y, self.dpi);",
            "                if pg == self.rule_page.get() {\n                    y_offset = col_area.y + hwpunit_to_px(y, self.dpi);",
        ),
    ],
    ("rule-col-page-number", "src/renderer/page_number.rs"): [
        (
            "        PageLayoutInfo {\n",
            "        PageLayoutInfo {\n            rule_col: None,\n",
        )
    ],
    ("rule-col-page-layout", "src/renderer/page_layout.rs"): [
        (
            "pub struct PageLayoutInfo {\n",
            "pub struct PageLayoutInfo {\n    /// 규칙 경로 단: (슬롯 - 쪽, 묶음 위치)\n    pub rule_col: Option<(u32, i32)>,\n",
        ),
        (
            "        Self {\n            page_width,\n            page_height,\n",
            "        Self {\n            rule_col: None,\n            page_width,\n            page_height,\n",
        ),
    ],
    ("rule-col-parser", "src/parser/hwpx/section.rs"): [
        (
            '"BalancedNewspaper" => ColumnType::Distribute,',
            '"BalancedNewspaper" | "BALANCED_NEWSPAPER" => ColumnType::Distribute,',
        ),
        (
            '"Parallel" => ColumnType::Parallel,',
            '"Parallel" | "PARALLEL" => ColumnType::Parallel,',
        ),
        (
            "    para.hwpx_axis_shift = 8 * hwp5_only_leading_slots;",
            "    // 한/글 저장 textpos 는 구역 정의 자리까지 이미 센다(정답본 d324: 줄 시작 100 = 16 + 84). 올리지 않는다\n    para.hwpx_axis_shift = 0;\n    let _ = hwp5_only_leading_slots;",
        ),
    ],
    ("rule-col-rendering", RD): [
        (
            "if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && crate::renderer::rule_flow::plain_section(section) {",
            "if matches!(self.source_format, crate::parser::FileFormat::Hwpx) {",
        ),
        (
            "// ==== all ====\nendnote_paragraphs: Vec::new(),",
            "endnote_paragraphs: Vec::new(), endnote_rule_pos: Vec::new(),",
        ),
        (
            "r.pages.iter().all(|p| p.column_contents.len() == 1))));",
            "r.pages.iter().all(|p| p.column_contents.len() == 1 || p.column_contents.iter().all(|c| c.zone_layout.as_ref().is_some_and(|z| z.rule_col.is_some()))))));",
        ),
        (
            "            let first = base.map_or(0, |b| b.0);\n            let doc = &mut self.document;\n",
            "            let first = base.map_or(0, |b| b.0);\n            if let Some(r) = self.pagination.get_mut(si) {\n                let pos = r.endnote_rule_pos.clone();\n                for (q, v) in r.endnote_paragraphs.iter_mut().zip(pos) {\n                    q.rule_pos = if usable { v.map(|(s, y)| (first + s - 1, y)) } else { None };\n                }\n            }\n            let doc = &mut self.document;\n",
        ),
        (
            "            let col_width = layout.column_areas.first().map(|a| a.width).unwrap_or(layout.body_area.width);\n            for p in &mut sec.paragraphs {\n                let style = self.styles.para_styles.get(p.para_shape_id as usize);\n",
            "            let mut col_width = layout.column_areas.first().map(|a| a.width).unwrap_or(layout.body_area.width);\n            for p in &mut sec.paragraphs {\n                // 단 정의가 바뀌면 그 묶음의 단 폭으로 줄을 나눈다\n                if let Some(d) = p.controls.iter().find_map(|c| if let crate::model::control::Control::ColumnDef(d) = c { Some(d) } else { None }) {\n                    let l = crate::renderer::page_layout::PageLayoutInfo::from_page_def(&sec.section_def.page_def, d, dpi);\n                    col_width = l.column_areas.first().map(|a| a.width).unwrap_or(l.body_area.width);\n                }\n                let style = self.styles.para_styles.get(p.para_shape_id as usize);\n",
        ),
    ],
    ("rule-col-document", "src/document_core/commands/document.rs"): [
        (
            "            let layout = PageLayoutInfo::from_page_def(page_def, &column_def, dpi);\n            let col_width = layout\n                .column_areas\n                .first()\n                .map(|a| a.width)\n                .unwrap_or(layout.body_area.width);\n\n            let mut body_line_seg_changed = false;",
            "            let layout = PageLayoutInfo::from_page_def(page_def, &column_def, dpi);\n            let mut col_width = layout\n                .column_areas\n                .first()\n                .map(|a| a.width)\n                .unwrap_or(layout.body_area.width);\n\n            let mut body_line_seg_changed = false;",
        ),
        (
            "                // [claude-hwpx tac-caption-line] 표 캡션 문단도 줄 배치가 없으면 먼저 조판한다.",
            "                // 단 정의가 바뀌면 그 묶음의 단 폭으로 줄을 나눈다\n                if let Some(d) = para.controls.iter().find_map(|c| if let Control::ColumnDef(d) = c { Some(d) } else { None }) {\n                    let l = PageLayoutInfo::from_page_def(page_def, d, dpi);\n                    col_width = l.column_areas.first().map(|a| a.width).unwrap_or(l.body_area.width);\n                }\n                // [claude-hwpx tac-caption-line] 표 캡션 문단도 줄 배치가 없으면 먼저 조판한다.",
        ),
    ],
}

for (pid, _), blocks in P.items():
    text = "\n// ==== next ====\n".join(
        f"{a}\n// ==== replace ====\n{b}" for a, b in blocks
    )
    (PATCHES / f"{pid}.rs").write_text(
        "// ==== find ====\n" + text + "\n", encoding="utf-8", newline="\n"
    )

s = (ED / "setup.mjs").read_text(encoding="utf-8", newline="")
anchor = "    ['rule-form-web-canvas', 'src/renderer/web_canvas.rs'],\n"
crlf = "\r\n" in s
if crlf:
    anchor = anchor.replace("\n", "\r\n")
assert s.count(anchor) == 1
add = "".join(f"    ['{i}', '{f}'],\n" for i, f in P)
if "rule-col-typeset" not in s:
    s = s.replace(anchor, anchor + (add.replace("\n", "\r\n") if crlf else add))
    (ED / "setup.mjs").write_text(s, encoding="utf-8", newline="")

shutil.copyfile(WORK, PATCHES / "rule_flow_core.rs.txt")
shutil.copyfile(WORK, LAB / "rule_flow_new.rs")
print(len(P))
