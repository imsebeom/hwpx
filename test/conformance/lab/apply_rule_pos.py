"""본문 문단 첫 줄 위치를 규칙 코어 값으로 그린다(HWPX, 한 단, 쪽수가 같은 구역).

끄기: 환경 변수 CLAUDE_NO_RULE_POS (비교 시험용)
"""

from pathlib import Path

SRC = Path.home() / ".claude/skills/hwpx/editor/.build/rhwp/src"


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


patch(
    "model/paragraph.rs",
    [
        (
            "    /// 줄 레이아웃 정보\n    pub line_segs: Vec<LineSeg>,\n",
            "    /// 규칙으로 잰 (쪽, 위 간격 뺀 위치 HWPUNIT). 저장하지 않는다\n    #[serde(skip)]\n    pub rule_pos: Option<(u32, i32)>,\n    /// 줄 레이아웃 정보\n    pub line_segs: Vec<LineSeg>,\n",
        )
    ],
)
patch(
    "document_core/queries/rendering.rs",
    [
        (
            "        self.paginate_pass(&empty_breaks);\n        // [#2424] full path가 최신 dirty state를 반영했으므로 deferred target을 소비",
            "        self.paginate_pass(&empty_breaks);\n        self.fill_rule_pos();\n        // [#2424] full path가 최신 dirty state를 반영했으므로 deferred target을 소비",
        ),
        (
            "    pub(crate) fn paginate(&mut self) {\n",
            """    /// 쪽수가 규칙과 같은 한 단 구역의 문단에 규칙 위치를 적는다
    fn fill_rule_pos(&mut self) {
        let on = matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_POS").is_err();
        for si in 0..self.document.sections.len() {
            let sim = if on { crate::renderer::rule_flow::simulate_section(&self.document, &self.document.sections[si]) } else { None };
            let base = self.pagination.get(si).and_then(|r| r.pages.first().map(|p| (p.page_index, r.pages.len() as u32, r.pages.iter().all(|p| p.column_contents.len() == 1))));
            let usable = match (&sim, base) {
                (Some((n, _)), Some((_, m, true))) => *n == m,
                _ => false,
            };
            let first = base.map_or(0, |b| b.0);
            let doc = &mut self.document;
            let spacing: Vec<i32> = doc.sections[si]
                .paragraphs
                .iter()
                .map(|p| doc.doc_info.para_shapes.get(p.para_shape_id as usize).map_or(0, |s| s.spacing_before / 2))
                .collect();
            for (i, p) in doc.sections[si].paragraphs.iter_mut().enumerate() {
                p.rule_pos = match (&sim, usable) {
                    (Some((_, v)), true) => v.get(i).map(|&(pg, y)| (first + pg - 1, y - spacing[i])),
                    _ => None,
                };
            }
        }
    }

    pub(crate) fn paginate(&mut self) {
""",
        ),
    ],
)
patch(
    "renderer/layout.rs",
    [
        (
            "            let (mut new_y, was_tac) = self.layout_column_item(\n",
            """            // 규칙 위치가 있으면 그 자리에 놓는다
            let rule_para = match item {
                PageItem::FullParagraph { para_index } => Some(*para_index),
                PageItem::PartialParagraph { para_index, start_line: 0, .. } => Some(*para_index),
                _ => None,
            };
            if let Some((pg, y)) = rule_para.and_then(|i| paragraphs.get(i)).and_then(|p| p.rule_pos) {
                if pg == page_content.page_index {
                    y_offset = col_area.y + hwpunit_to_px(y, self.dpi);
                }
            }
            let (mut new_y, was_tac) = self.layout_column_item(
""",
        )
    ],
)
print("ok")
