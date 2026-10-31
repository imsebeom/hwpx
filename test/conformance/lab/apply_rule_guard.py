"""규칙 코어 입력 검증(깨진 표는 규칙 값 없이 옛 경로로)과 편집 경로의 규칙 값 갱신.

- 행 수 0, 칸 행 번호가 행 수 이상인 표: 규칙 함수가 None 을 내 범위 밖 접근을 막는다
- 부분 쪽 나누기(begin_deferred_pagination, step_deferred_pagination)에서도 규칙 값을 새로 적는다
"""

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
if "fn table_ok" not in s:
    a = "/// 표 높이: 행을 위에서부터 확정한다."
    assert s.count(a) == 1
    s = s.replace(
        a,
        "/// 행 수가 있고 모든 칸이 그 안에서 시작하는 표만 규칙으로 잰다\nfn table_ok(t: &Table) -> bool {\n    let rows = t.row_count as usize;\n    rows > 0 && t.cells.iter().all(|c| (c.row as usize) < rows)\n}\n\n"
        + a,
    )
    for head in [
        "pub fn table_height(doc: &Document, t: &Table) -> Option<i32> {\n",
        "fn split_table(doc: &Document, t: &Table, first_room: i32, page_room: i32) -> Option<Vec<i32>> {\n",
        "pub fn row_heights(doc: &Document, t: &Table) -> Option<Vec<i32>> {\n",
    ]:
        assert s.count(head) == 1, head
        s = s.replace(
            head, head + "    if !table_ok(t) {\n        return None;\n    }\n"
        )
    core.write_bytes(s.encode("utf-8"))
shutil.copyfile(core, SRC / "renderer/rule_flow.rs")

patch(
    "document_core/queries/rendering.rs",
    [
        (
            "        self.pending_pagination_job = None;\n        // [claude-hwpx tac-host-sync-deferred]",
            '        self.pending_pagination_job = None;\n        if matches!(self.source_format, crate::parser::FileFormat::Hwpx) && std::env::var("CLAUDE_NO_RULE_ROWS").is_err() {\n            crate::renderer::rule_flow::fill_rule_rows(&mut self.document);\n        }\n        // [claude-hwpx tac-host-sync-deferred]',
        ),
        (
            "        self.pagination[section_index] = result;\n",
            "        self.pagination[section_index] = result;\n        self.fill_rule_pos();\n",
        ),
    ],
)
print("ok")
