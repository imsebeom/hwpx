"""규칙 조판기 교체 잔량을 낸다: 패치 수, 표지 수, HWPX 분기 수, 옛 경로 코드 줄 수, 새 코어 줄 수."""

import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
E = Path.home() / ".claude/skills/hwpx/editor"
SRC = E / ".build/rhwp/src/renderer"
OLD = [
    "typeset.rs",
    "pagination.rs",
    "layout.rs",
    "composer/line_breaking.rs",
    "layout/paragraph_layout.rs",
    "layout/table_layout.rs",
    "layout/table_partial.rs",
    "layout/shape_layout.rs",
    "height_measurer.rs",
]
NEW = ["rule_flow.rs", "composer/rule_break.rs", "layout/rule_text.rs", "layout/rule_table.rs", "rule_place.rs", "rule_tree.rs"]


def count(names):
    return sum(
        len((SRC / n).read_text(encoding="utf-8").splitlines())
        for n in names
        if (SRC / n).exists()
    )


text = "".join((SRC / n).read_text(encoding="utf-8") for n in OLD if (SRC / n).exists())
print("패치", sum(1 for p in (E / "patches").iterdir() if p.suffix == ".rs"))
print("표지 [claude-hwpx", len(re.findall(r"\[claude-hwpx ", text)))
print(
    "HWPX 분기",
    len(
        re.findall(
            r"hwpx_container\(\)|FileFormat::Hwpx|use_xml_import_semantics", text
        )
    ),
)
print("옛 경로 줄", count(OLD))
print("새 코어 줄", count(NEW))
