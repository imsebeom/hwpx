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
    /// 칸마다 규칙으로 잰 내용 바닥(HWPUNIT, 칸 순서). 저장하지 않는다
    #[serde(skip)]
    pub rule_bottoms: Option<Vec<i32>>,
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

/// 표 조각에 놓인 칸 하나
#[derive(Debug, Clone, Default, PartialEq, serde::Serialize)]
pub struct RuleFragCell {
    /// 표의 칸 순서
    pub cell: usize,
    pub y: i32,
    pub h: i32,
    /// 이 조각 내용의 시작과 끝 (문단, 줄)
    pub from: (usize, usize),
    pub to: (usize, usize),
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
                "                        rule_rows: None, rule_bottoms: None, rule_top: None,",
            ),
        ],
    ),
    "rule-table-html-import": (
        "src/document_core/html_table_import.rs",
        [
            (
                "                        rule_rows: None, rule_top: None,",
                "                        rule_rows: None, rule_bottoms: None, rule_top: None,",
            ),
        ],
    ),
    "rule-table-scaffold": (
        "src/scaffold/builder.rs",
        [
            (
                "                    rule_rows: None, rule_top: None,",
                "                    rule_rows: None, rule_bottoms: None, rule_top: None,",
            ),
        ],
    ),
    "rule-table-sweep": (
        "src/diagnostics/ir_field_sweep.rs",
        [
            (
                "        rule_rows: _,\n",
                "        rule_rows: _,\n        rule_bottoms: _,\n",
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
                "        // ── 4. 표 노드 생성 ──\n",
                """        // [claude-hwpx rule-table] 칸에 글 문단만 있는 표는 규칙 빌더로 그린다
        let rule_node = if depth == 0 && nested_split.is_none() {
            self.rule_table_node(tree, table, section_index, styles, outline_numbering_id, col_area, bin_data_content, table_meta, &row_col_x, table_x, table_y)
        } else {
            None
        };
        if depth == 0 && std::env::var("CLAUDE_RTAB").is_ok() {
            eprintln!("RTAB full {}", if rule_node.is_some() { "new" } else { "old" });
        }
        let table_height = rule_node.as_ref().map_or(table_height, |n| n.bbox.height);
        if let Some(node) = rule_node {
            col_node.children.push(node);
        } else {
        // ── 4. 표 노드 생성 ──
""",
            ),
            (
                "        col_node.children.push(table_node);\n\n        // ── 7. 캡션 렌더링 ──\n",
                "        col_node.children.push(table_node);\n        }\n\n        // ── 7. 캡션 렌더링 ──\n",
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
