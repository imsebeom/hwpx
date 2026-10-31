"""표 행 높이를 규칙 코어 값으로 준다(HWPX). 측정과 그리기 모두 Table.rule_rows 를 먼저 본다.

끄기: 환경 변수 CLAUDE_NO_RULE_ROWS (비교 시험용)
"""

import shutil
from pathlib import Path

H = Path.home()
SRC = H / ".claude/skills/hwpx/editor/.build/rhwp/src"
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
if "pub fn fill_rule_rows" not in s:
    s += r"""
/// 행마다 높이(칸 간격 제외). 위에서부터 확정한다
pub fn row_heights(doc: &Document, t: &Table) -> Option<Vec<i32>> {
    let rows = t.row_count as usize;
    let cs = t.cell_spacing as i32;
    let u = if t.raw_table_record_attr & 0x08 != 0 { 1 } else { 100 };
    let mut ends: Vec<Vec<(usize, i32)>> = vec![Vec::new(); rows];
    for c in &t.cells {
        let r0 = c.row as usize;
        let r1 = (r0 + c.row_span.max(1) as usize - 1).min(rows.saturating_sub(1));
        let pad = cell_padding(t, c);
        let content = stack(doc, &c.paragraphs)?;
        ends[r1].push((r0, (c.height as i32).max(u.max(pad)).max(pad + content)));
    }
    let mut tops = vec![cs; rows + 1];
    for r in 0..rows {
        let mut nxt = tops[r] + u;
        for &(r0, need) in &ends[r] {
            nxt = nxt.max(tops[r0] + need + cs);
        }
        tops[r + 1] = nxt;
    }
    Some((0..rows).map(|r| tops[r + 1] - tops[r] - cs).collect())
}

fn collect_rows(doc: &Document, ps: &[Paragraph], out: &mut Vec<Option<Vec<i32>>>) {
    for p in ps {
        for c in &p.controls {
            if let Control::Table(t) = c {
                out.push(row_heights(doc, t));
                for cell in &t.cells {
                    collect_rows(doc, &cell.paragraphs, out);
                }
            }
        }
    }
}

fn assign_rows(ps: &mut [Paragraph], it: &mut std::vec::IntoIter<Option<Vec<i32>>>) {
    for p in ps {
        for c in &mut p.controls {
            if let Control::Table(t) = c {
                t.rule_rows = it.next().flatten();
                for cell in &mut t.cells {
                    assign_rows(&mut cell.paragraphs, it);
                }
            }
        }
    }
}

/// 본문 표(칸 안 표 포함)에 규칙 행 높이를 적어 둔다
pub fn fill_rule_rows(doc: &mut Document) {
    let mut vals = Vec::new();
    for sec in &doc.sections {
        collect_rows(doc, &sec.paragraphs, &mut vals);
    }
    let mut it = vals.into_iter();
    for sec in &mut doc.sections {
        assign_rows(&mut sec.paragraphs, &mut it);
    }
}
"""
    core.write_bytes(s.encode("utf-8"))
shutil.copyfile(core, SRC / "renderer/rule_flow.rs")

patch(
    "model/table.rs",
    [
        (
            "    /// 행별 셀 수 (HWP 스펙: UINT16[NRows])\n    pub row_sizes: Vec<HwpUnit16>,\n",
            "    /// 규칙으로 잰 행 높이(HWPUNIT). 저장하지 않는다\n    #[serde(skip)]\n    pub rule_rows: Option<Vec<i32>>,\n    /// 행별 셀 수 (HWP 스펙: UINT16[NRows])\n    pub row_sizes: Vec<HwpUnit16>,\n",
        )
    ],
)
patch(
    "diagnostics/ir_field_sweep.rs",
    [
        (
            "    let Table {\n        attr,\n        row_count,\n",
            "    let Table {\n        rule_rows: _,\n        attr,\n        row_count,\n",
        )
    ],
)
patch(
    "renderer/layout/table_layout.rs",
    [
        (
            "        suppress_unused_padding: bool,\n    ) -> Vec<f64> {\n        if let Some(mt) = measured_table {\n            // `TypesetEngine::format_table` uses this same narrow replacement f",
            "        suppress_unused_padding: bool,\n    ) -> Vec<f64> {\n        if let Some(r) = &table.rule_rows {\n            if r.len() == row_count {\n                return r.iter().map(|&h| hwpunit_to_px(h, self.dpi)).collect();\n            }\n        }\n        if let Some(mt) = measured_table {\n            // `TypesetEngine::format_table` uses this same narrow replacement f",
        )
    ],
)
patch(
    "renderer/height_measurer.rs",
    [
        (
            "        let mut cumulative_heights = vec![0.0f64; row_count + 1];\n",
            "        // 규칙 행 높이가 있으면 그것을 쓴다\n        let rule_px: Option<Vec<f64>> = table\n            .rule_rows\n            .as_ref()\n            .filter(|r| r.len() == row_count)\n            .map(|r| r.iter().map(|&h| hwpunit_to_px(h, self.dpi)).collect());\n        let table_height = rule_px\n            .as_ref()\n            .map_or(table_height, |r| r.iter().sum::<f64>() + hwpunit_to_px(table.cell_spacing as i32, self.dpi) * (row_count.saturating_sub(1)) as f64);\n        let row_heights = rule_px.unwrap_or(row_heights);\n        let mut cumulative_heights = vec![0.0f64; row_count + 1];\n",
        )
    ],
)
patch(
    "document_core/queries/rendering.rs",
    [
        (
            "    pub(crate) fn paginate(&mut self) {\n",
            '    pub(crate) fn paginate(&mut self) {\n        if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_ROWS").is_err() {\n            crate::renderer::rule_flow::fill_rule_rows(&mut self.document);\n        }\n',
        )
    ],
)
print("ok")
