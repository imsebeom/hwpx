"""개발용: HWPX 칸 안 저장 되감김을 공간이 남아도 조각 경계로 본다.

    python apply_reset_strict.py [--revert]

근거: d189 1쪽 표 1행 칸 줄 위치 0, 0, 1200. 한/글은 첫 줄 뒤에서 나누는데 엔진은 HWP5 표본 규칙(relaxed, tiny waste)으로
되감김을 흡수해 네 줄을 앞쪽 몫으로 세고, 다음 쪽에서 그만큼 건너뛰어 줄이 사라졌다.
"""

import sys
from pathlib import Path

SRC = Path.home() / ".claude" / "skills" / "hwpx" / "editor" / ".build" / "rhwp" / "src"
TAG = "[claude-hwpx reset-strict]"
EDITS = [
    (
        "renderer/layout/table_layout.rs",
        (
            "        let relaxed_hard_break = matches!(\n"
            "            table.page_break,\n"
            "            crate::model::table::TablePageBreak::RowBreak\n"
            "        ) && (table.col_count <= 2 || table.row_count > 5)\n"
            "            && !row_has_top_and_bottom_flow\n"
            "            && !native_hwp5_single_cell_topbottom_cross_para_reset;\n"
        ),
        (
            f"        // {TAG} HWPX 저장 되감김은 흡수하지 않는다(d189)\n"
            "        let relaxed_hard_break = !self.profile.get().hwpx_container()\n"
            "            && matches!(\n"
            "            table.page_break,\n"
            "            crate::model::table::TablePageBreak::RowBreak\n"
            "        ) && (table.col_count <= 2 || table.row_count > 5)\n"
            "            && !row_has_top_and_bottom_flow\n"
            "            && !native_hwp5_single_cell_topbottom_cross_para_reset;\n"
        ),
    ),
    (
        "renderer/layout/table_layout.rs",
        (
            "                let tiny_fragment_waste = j <= start + waste_thresh\n"
            "                    && !u.empty_spacer\n"
            "                    && h + u.height <= avail_height\n"
        ),
        (
            "                let tiny_fragment_waste = !self.profile.get().hwpx_container()\n"
            "                    && j <= start + waste_thresh\n"
            "                    && !u.empty_spacer\n"
            "                    && h + u.height <= avail_height\n"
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
