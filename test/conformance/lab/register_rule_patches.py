"""규칙 코어 연결을 스킬 패치(editor/patches/rule-flow-*.rs)와 setup.mjs 목록으로 등록한다.

.build 소스에는 이미 들어가 있으므로 파일마다 첫 블록에 표지만 더한다. 한 번만 돌리면 되고 다시 돌려도 같다.
"""

import shutil
from pathlib import Path

H = Path.home()
EDITOR = H / ".claude/skills/hwpx/editor"
SRC = EDITOR / ".build/rhwp/src"
PATCHES = EDITOR / "patches"
LAB = Path(__file__).resolve().parent
MARK = "// [claude-hwpx rule-flow] 규칙 코어 값(renderer/rule_flow.rs)\n"


def read(rel):
    return (SRC / rel).read_bytes().decode("utf-8").replace("\r\n", "\n")


rend = read("document_core/queries/rendering.rs")
a = rend.index("    /// 쪽수가 규칙과 같은 한 단 구역의 문단에 규칙 위치를 적는다")
b = rend.index("    pub(crate) fn paginate(&mut self) {\n")
c = rend.index(
    "        self.pending_pagination_job = None;\n        // [claude-hwpx tac-host-sync-paginate]"
)
fill_fn = rend[a:b]
fill_rows = rend[b + len("    pub(crate) fn paginate(&mut self) {\n") : c]

lay = read("renderer/layout.rs")
a = lay.index("            self.rule_page.set(page_content.page_index);\n")
b = lay.index("            let (mut new_y, was_tac) = self.layout_column_item(\n")
item_block = lay[a:b]

tl = read("renderer/layout/table_layout.rs")
a = tl.index("        let table_y = match table.rule_top {")
b = tl.index(
    "        let inline_table_flow_y_shift = if inline_x_override.is_some() {\n"
)
top_block = tl[a:b]
a = tl.index("        if let Some(r) = &table.rule_rows {")
b = tl.index(
    "        if let Some(mt) = measured_table {\n            // `TypesetEngine::format_table` uses this same narrow"
)
rows_block = tl[a:b]

hm = read("renderer/height_measurer.rs")
a = hm.index("        // 규칙 행 높이가 있으면 그것을 쓴다\n")
b = hm.index("        let mut cumulative_heights = vec![0.0f64; row_count + 1];\n")
hm_block = hm[a:b]

T = "                        rule_rows: None, rule_top: None,\n"
EDITS = {
    "renderer/mod.rs": [("pub mod canvas;\n", "pub mod canvas;\npub mod rule_flow;\n")],
    "model/table.rs": [
        (
            "    /// 행별 셀 수 (HWP 스펙: UINT16[NRows])\n",
            "    /// 규칙으로 잰 (쪽, 위치 HWPUNIT). 저장하지 않는다\n    #[serde(skip)]\n    pub rule_top: Option<(u32, i32)>,\n    /// 규칙으로 잰 행 높이(HWPUNIT). 저장하지 않는다\n    #[serde(skip)]\n    pub rule_rows: Option<Vec<i32>>,\n    /// 행별 셀 수 (HWP 스펙: UINT16[NRows])\n",
        )
    ],
    "model/paragraph.rs": [
        (
            "    /// 줄 레이아웃 정보\n    pub line_segs: Vec<LineSeg>,\n",
            "    /// 규칙으로 잰 (쪽, 위 간격 뺀 위치 HWPUNIT). 저장하지 않는다\n    #[serde(skip)]\n    pub rule_pos: Option<(u32, i32)>,\n    /// 줄 레이아웃 정보\n    pub line_segs: Vec<LineSeg>,\n",
        ),
        (
            "        Paragraph {\n            text: new_text,\n",
            "        Paragraph {\n            rule_pos: None,\n            text: new_text,\n",
        ),
    ],
    "diagnostics/ir_field_sweep.rs": [
        (
            "    let Table {\n        attr,\n",
            "    let Table {\n        rule_rows: _,\n        rule_top: _,\n        attr,\n",
        ),
        (
            "    let Paragraph {\n        char_count,\n",
            "    let Paragraph {\n        rule_pos: _,\n        char_count,\n",
        ),
    ],
    "document_core/commands/object_ops/table.rs": [
        (
            "        let mut table = Table {\n            attr: 0x082A2210,",
            "        let mut table = Table {\n" + T + "            attr: 0x082A2210,",
        ),
        (
            "        let mut table = Table {\n            attr: 0x04000006,",
            "        let mut table = Table {\n" + T + "            attr: 0x04000006,",
        ),
    ],
    "document_core/html_table_import.rs": [
        (
            "        let mut table = Table {\n            attr: table_attr,",
            "        let mut table = Table {\n" + T + "            attr: table_attr,",
        )
    ],
    "scaffold/builder.rs": [
        (
            "    let mut table = Table {\n        attr: 0x082A_2210,",
            "    let mut table = Table {\n                    rule_rows: None, rule_top: None,\n        attr: 0x082A_2210,",
        )
    ],
    "document_core/queries/rendering.rs": [
        (
            "    pub(crate) fn paginate(&mut self) {\n",
            fill_fn + "    pub(crate) fn paginate(&mut self) {\n" + fill_rows,
        ),
        (
            "        self.paginate_pass(&empty_breaks);\n",
            "        self.paginate_pass(&empty_breaks);\n        self.fill_rule_pos();\n",
        ),
        (
            "        self.pending_pagination_job = None;\n        // [claude-hwpx tac-host-sync-deferred]",
            "        self.pending_pagination_job = None;\n"
            + fill_rows
            + "        // [claude-hwpx tac-host-sync-deferred]",
        ),
        (
            "        self.pagination[section_index] = result;\n",
            "        self.pagination[section_index] = result;\n        self.fill_rule_pos();\n",
        ),
    ],
    "renderer/layout.rs": [
        (
            "    current_page_number: std::cell::Cell<u32>,\n",
            "    /// 지금 그리는 쪽 번호(규칙 위치 대조용)\n    rule_page: std::cell::Cell<u32>,\n    current_page_number: std::cell::Cell<u32>,\n",
        ),
        (
            "            current_page_number: std::cell::Cell::new(0),\n",
            "            rule_page: std::cell::Cell::new(u32::MAX),\n            current_page_number: std::cell::Cell::new(0),\n",
        ),
        (
            "            let (mut new_y, was_tac) = self.layout_column_item(\n",
            item_block
            + "            let (mut new_y, was_tac) = self.layout_column_item(\n",
        ),
    ],
    "renderer/layout/table_layout.rs": [
        (
            "        if let Some(mt) = measured_table {\n            // `TypesetEngine::format_table` uses this same narrow",
            rows_block
            + "        if let Some(mt) = measured_table {\n            // `TypesetEngine::format_table` uses this same narrow",
        ),
        (
            "        let inline_table_flow_y_shift = if inline_x_override.is_some() {\n",
            top_block
            + "        let inline_table_flow_y_shift = if inline_x_override.is_some() {\n",
        ),
    ],
    "renderer/height_measurer.rs": [
        (
            "        let mut cumulative_heights = vec![0.0f64; row_count + 1];\n",
            hm_block
            + "        let mut cumulative_heights = vec![0.0f64; row_count + 1];\n",
        )
    ],
}

ids = []
for rel, blocks in EDITS.items():
    p = SRC / rel
    raw = p.read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    s = raw.replace("\r\n", "\n")
    if rel == "renderer/mod.rs":
        s = s.replace("pub mod rule_flow;\n", "", 1)
        if MARK.strip() not in s:
            s = s.replace(blocks[0][0], blocks[0][1], 1)
    first_find, first_repl = blocks[0]
    marked = (
        MARK + first_repl
        if not first_repl.startswith(("    ", "        "))
        else first_repl.replace(first_repl.lstrip(), MARK + first_repl.lstrip(), 1)
    )
    if marked not in s:
        assert s.count(first_repl) == 1, (rel, first_repl[:60])
        s = s.replace(first_repl, marked)
    for find, repl in blocks[1:]:
        assert repl in s, (rel, repl[:60])
    out = crlf and s.replace("\n", "\r\n") or s
    p.write_bytes(out.encode("utf-8"))
    parts = [(first_find, marked), *blocks[1:]]
    stem = rel.replace("/", "-").replace("_", "-").removesuffix(".rs")
    pid = f"rule-flow-{stem}"
    text = "\n// ==== next ====\n".join(
        f"{f.removesuffix(chr(10))}\n// ==== replace ====\n{r.removesuffix(chr(10))}"
        for f, r in parts
    )
    (PATCHES / f"{pid}.rs").write_text(
        "// ==== find ====\n" + text + "\n", encoding="utf-8", newline="\n"
    )
    ids.append((pid, f"src/{rel}"))

shutil.copyfile(LAB / "rule_flow_new.rs", PATCHES / "rule_flow_core.rs.txt")
setup = EDITOR / "setup.mjs"
t = setup.read_bytes().decode("utf-8")
nl = "\r\n" if "\r\n" in t else "\n"
if "rule-flow-renderer-mod" not in t:
    a = f"    ['neg-offset-om-table-partial', 'src/renderer/layout/table_partial.rs'],{nl}"
    assert t.count(a) == 1
    t = t.replace(a, a + "".join(f"    ['{i}', '{f}'],{nl}" for i, f in ids))
    a = f"if (hasRust && RUST_PATCHES.some((p) => !builtIds.includes(p.id))) {{{nl}"
    assert t.count(a) == 1
    t = t.replace(
        a,
        a
        + f"  fs.copyFileSync(path.join(HERE, 'patches', 'rule_flow_core.rs.txt'), path.join(RHWP, 'src/renderer/rule_flow.rs'));   // 규칙 코어{nl}",
    )
    setup.write_bytes(t.encode("utf-8"))
print(len(ids), "패치")
