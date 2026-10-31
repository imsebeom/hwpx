import shutil
from pathlib import Path

H = Path.home()
L = (
    H
    / "Desktop/code/.automation_and_skill/hwpx 에디터기반 에이전트스킬/test/conformance/lab"
)
SRC = H / ".claude/skills/hwpx/editor/.build/rhwp/src"
shutil.copyfile(L / "rule_flow_new.rs", SRC / "renderer/rule_flow.rs")
p = SRC / "renderer/mod.rs"
raw = p.read_bytes().decode("utf-8")
a = "pub mod scheduler;"
assert raw.count(a) == 1
if "pub mod rule_flow;" not in raw:
    p.write_bytes(raw.replace(a, "pub mod rule_flow;\n" + a).encode("utf-8"))
p = SRC / "bin/claude-linestarts.rs"
raw = p.read_bytes().decode("utf-8")
nl = "\r\n" if "\r\n" in raw else "\n"
a = '        println!("{}\\tPAGES\\t{}", path, core.page_count());' + nl
assert raw.count(a) == 1
b = (
    a
    + '        if std::env::var("CLAUDE_RULEH").is_ok() {'
    + nl
    + "            for h in rhwp::renderer::rule_flow::all_table_heights(core.document()) {"
    + nl
    + '                println!("{}\\tRULEH\\t{}", path, h.map_or("-".to_string(), |v| v.to_string()));'
    + nl
    + "            }"
    + nl
    + "        }"
    + nl
)
if "CLAUDE_RULEH" not in raw:
    p.write_bytes(raw.replace(a, b).encode("utf-8"))
print("ok")
