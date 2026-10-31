"""개발용: 첫 문단에 colPr 이 없는 HWPX 구역은 적힌 쪽 여백 대신 기본 여백을 쓴다.

    python apply_no_colpr_margin.py [--revert]

근거(사본 실험 probe7): c66 원본은 여백 2834, 5669, 4251 인데 한/글 재저장은 4252, 8504, 5668 이고 전 쪽이 28.4pt 아래에 그려진다.
c66 에 colPr 을 넣으면 적힌 여백을 지킨다. d006 에 같은 여백을 주고 colPr 만 지우면 기본 여백으로 바뀌고 6쪽이 7쪽이 된다.
"""

import sys
from pathlib import Path

SRC = Path.home() / ".claude" / "skills" / "hwpx" / "editor" / ".build" / "rhwp" / "src"
TAG = "[claude-hwpx no-colpr-margin]"
EDITS = [
    (
        "parser/hwpx/section.rs",
        ("    link_orphan_field_ends(&mut section.paragraphs);\n\n    Ok(section)\n"),
        (
            "    link_orphan_field_ends(&mut section.paragraphs);\n"
            f"    // {TAG} 첫 문단에 단 정의가 없으면 한/글은 적힌 여백을 버리고 기본 여백을 쓴다(사본 실험 c66, d006)\n"
            "    let claude_no_col = section.paragraphs.first().is_some_and(|p| {\n"
            "        p.controls.iter().any(|c| matches!(c, Control::SectionDef(_)))\n"
            "            && !p.controls.iter().any(|c| matches!(c, Control::ColumnDef(_)))\n"
            "    });\n"
            "    if claude_no_col {\n"
            "        let claude_default = |pd: &mut crate::model::page::PageDef| {\n"
            "            pd.margin_left = 8504;\n"
            "            pd.margin_right = 8504;\n"
            "            pd.margin_top = 5668;\n"
            "            pd.margin_bottom = 4252;\n"
            "            pd.margin_header = 4252;\n"
            "            pd.margin_footer = 4252;\n"
            "        };\n"
            "        claude_default(&mut section.section_def.page_def);\n"
            "        for c in &mut section.paragraphs[0].controls {\n"
            "            if let Control::SectionDef(sd) = c {\n"
            "                claude_default(&mut sd.page_def);\n"
            "            }\n"
            "        }\n"
            "    }\n"
            "\n"
            "    Ok(section)\n"
        ),
    ),
]


def main():
    revert = "--revert" in sys.argv
    for rel, a, b in EDITS:
        p = SRC / rel
        raw = p.read_bytes().decode("utf-8")
        nl = "\r\n" if "\r\n" in raw else "\n"
        s = raw.replace("\r\n", "\n")
        x, y = (b, a) if revert else (a, b)
        assert s.count(x) == 1, x[:60]
        p.write_bytes(s.replace(x, y).replace("\n", nl).encode("utf-8"))
    print("되돌림" if revert else "적용")


if __name__ == "__main__":
    main()
