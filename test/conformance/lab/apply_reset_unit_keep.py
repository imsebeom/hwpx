"""개발용: 칸 안 저장 되감김에서 멈춘 첫 조각은 25px 보다 낮아도 앞쪽에 남긴다(HWPX).

    python apply_reset_unit_keep.py [--revert]

근거: d045 6쪽 표 14행, 칸 문단 위치 0 뒤 0(문단이 바뀌며 되감김). 한/글은 한 줄(21.3px)을 앞쪽에 담는다.
같은 문단 안 되감김만 보던 조건이라 행 전체가 다음 쪽으로 넘어갔다.
"""

import sys
from pathlib import Path

SRC = Path.home() / ".claude" / "skills" / "hwpx" / "editor" / ".build" / "rhwp" / "src"
TAG = "[claude-hwpx reset-unit-keep]"
EDITS = [
    (
        "renderer/typeset.rs",
        "                && (row_has_stored_same_vpos_split_signal(table, r)\n"
        "                    || (st.profile.hwpx_container()\n"
        "                        && table.cells.iter().filter(|c| c.row as usize == r).all(|c| {\n",
        f"                // {TAG} 문단을 건너 되감긴 자리에서 멈춰도 같다(d045)\n"
        "                && (row_has_stored_same_vpos_split_signal(table, r)\n"
        "                    || (st.profile.hwpx_container() && res.hit_hard_break)\n"
        "                    || (st.profile.hwpx_container()\n"
        "                        && table.cells.iter().filter(|c| c.row as usize == r).all(|c| {\n",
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
