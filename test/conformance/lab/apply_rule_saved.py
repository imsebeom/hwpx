"""저장 줄과 엔진이 만든 줄을 구분한다. 줄 치수 식은 엔진이 만든 줄에만 쓴다.

파서가 문단에 표지(line_segs_saved)를 단다. 코어, .build 소스, 스킬 패치(rule-saved-*), setup.mjs 를 함께 고친다. 다시 돌려도 같다.
"""

import shutil
from pathlib import Path

H = Path.home()
EDITOR = H / ".claude/skills/hwpx/editor"
SRC = EDITOR / ".build/rhwp/src"
PATCHES = EDITOR / "patches"
LAB = Path(__file__).resolve().parent
MARK = "// [claude-hwpx rule-saved] 저장 줄 표지\n"

core = LAB / "rule_flow_new.rs"
s = core.read_bytes().decode("utf-8").replace("\r\n", "\n")


def rep(a, b):
    global s
    assert s.count(a) == 1, a
    s = s.replace(a, b)


if "line_segs_saved" not in s:
    rep(
        """    let v = lines(p);
    let size = line_char_size(doc, p, i);
    match doc.doc_info.para_shapes.get(p.para_shape_id as usize) {
        Some(ps) if size > 0 && matches!(ps.line_spacing_type, LineSpacingType::Percent) => {
""",
        """    let v = lines(p);
    if p.line_segs_saved {
        return v[i].line_spacing;
    }
    let size = line_char_size(doc, p, i);
    match doc.doc_info.para_shapes.get(p.para_shape_id as usize) {
        Some(ps) if size > 0 && matches!(ps.line_spacing_type, LineSpacingType::Percent) => {
""",
    )
    rep(
        """    let v = lines(p);
    let has_object = control_lines(p)""",
        """    let v = lines(p);
    // 저장 줄은 그 값을 쓴다. 식은 엔진이 만든 줄에만 쓴다
    if p.line_segs_saved {
        return Some(v[i].text_height);
    }
    let has_object = control_lines(p)""",
    )
    core.write_bytes(s.encode("utf-8"))
shutil.copyfile(core, SRC / "renderer/rule_flow.rs")
shutil.copyfile(core, PATCHES / "rule_flow_core.rs.txt")

EDITS = {
    "model/paragraph.rs": [
        (
            "/// 저장 줄 배치가 없을 때 규칙 코어가 쓰는 줄. 저장하지 않는다\n",
            "/// line_segs 가 파일에 저장된 줄인지(엔진이 만든 줄이 아닌지). 저장하지 않는다\n    #[serde(skip)]\n    pub line_segs_saved: bool,\n    /// 저장 줄 배치가 없을 때 규칙 코어가 쓰는 줄. 저장하지 않는다\n",
        ),
        (
            "            rule_lines: Vec::new(),\n",
            "            rule_lines: Vec::new(),\n            line_segs_saved: false,\n",
        ),
    ],
    "diagnostics/ir_field_sweep.rs": [
        (
            "        rule_lines: _,\n",
            "        rule_lines: _,\n        line_segs_saved: _,\n",
        )
    ],
    "parser/hwpx/section.rs": [
        (
            "    para.char_shapes = char_shape_changes\n        .into_iter()\n        .map(|(pos, id)| CharShapeRef {\n",
            "    para.line_segs_saved = !para.line_segs.is_empty();\n    para.char_shapes = char_shape_changes\n        .into_iter()\n        .map(|(pos, id)| CharShapeRef {\n",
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
    pid = "rule-saved-" + rel.replace("/", "-").replace("_", "-").removesuffix(".rs")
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
if "rule-saved-" not in t:
    a = f"    ['rule-pages-renderer-typeset', 'src/renderer/typeset.rs'],{nl}"
    assert t.count(a) == 1
    t = t.replace(a, a + "".join(f"    ['{i}', '{f}'],{nl}" for i, f in ids))
    setup.write_bytes(t.encode("utf-8"))
print(len(ids), "패치")
