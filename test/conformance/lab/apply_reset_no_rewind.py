"""개발용: 칸 안 저장 줄 되감김 바로 앞 줄을 앞쪽에 남긴다(HWPX).

    python apply_reset_no_rewind.py [--revert]

근거: 한/글 저장본은 되감김 앞 줄까지 앞쪽에 담는다(d006 13행 칸 3열: 14400 뒤 0, 한/글 PDF 앞쪽 끝이 그 줄).
HWP5 표본에서 온 외톨이 되감기가 그 줄을 다음 쪽으로 보내 이어지는 쪽 전체가 16pt 밀렸다(34개 문서).
"""

import sys
from pathlib import Path

SRC = Path.home() / ".claude" / "skills" / "hwpx" / "editor" / ".build" / "rhwp" / "src"
TAG = "[claude-hwpx reset-no-rewind]"
F = "renderer/layout/table_layout.rs"

EDITS = [
    (
        F,
        "                    if rewind_internal_hard_break_orphan {\n"
        "                        Self::rewind_rowbreak_orphan_before_hard_break(\n",
        f"                    // {TAG} 한/글은 저장 되감김 앞 줄까지 앞쪽에 담는다\n"
        "                    if rewind_internal_hard_break_orphan && !self.profile.get().hwpx_container() {\n"
        "                        Self::rewind_rowbreak_orphan_before_hard_break(\n",
    ),
    (
        F,
        "                        continue;\n"
        "                    }\n"
        "                    Self::rewind_rowbreak_orphan_before_hard_break(\n"
        "                        table,\n"
        "                        &units,\n"
        "                        start,\n"
        "                        avail_height,\n"
        "                        false,\n"
        "                        &mut j,\n"
        "                        &mut h,\n"
        "                    );\n",
        "                        continue;\n"
        "                    }\n"
        "                    if !self.profile.get().hwpx_container() {\n"
        "                    Self::rewind_rowbreak_orphan_before_hard_break(\n"
        "                        table,\n"
        "                        &units,\n"
        "                        start,\n"
        "                        avail_height,\n"
        "                        false,\n"
        "                        &mut j,\n"
        "                        &mut h,\n"
        "                    );\n"
        "                    }\n",
    ),
    (
        F,
        "                    Self::rewind_rowbreak_orphan_before_hard_break(\n"
        "                        table,\n"
        "                        &units,\n"
        "                        start,\n"
        "                        cell_budget,\n"
        "                        true,\n"
        "                        &mut j,\n"
        "                        &mut h,\n"
        "                    );\n",
        "                    if !self.profile.get().hwpx_container() {\n"
        "                    Self::rewind_rowbreak_orphan_before_hard_break(\n"
        "                        table,\n"
        "                        &units,\n"
        "                        start,\n"
        "                        cell_budget,\n"
        "                        true,\n"
        "                        &mut j,\n"
        "                        &mut h,\n"
        "                    );\n"
        "                    }\n",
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
