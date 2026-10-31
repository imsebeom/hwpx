"""개발용: 음수 세로 오프셋의 문단 기준 위아래 배치 표도 바깥 위 여백을 지킨다(HWPX).

    python apply_neg_offset_om.py [--revert]

근거: d310 1쪽 앵커 줄 위치 1600, 표 오프셋 -2013, 바깥 위 여백 283. 한/글 표 윗변은 본문 위 + 16pt + 2.83pt(오프셋은 0 으로 본다), 엔진은 여백을 잃어 -2.8pt.
"""

import sys
from pathlib import Path

SRC = Path.home() / ".claude" / "skills" / "hwpx" / "editor" / ".build" / "rhwp" / "src"
TAG = "[claude-hwpx neg-offset-om]"
EDITS = [
    (
        "renderer/layout/table_partial.rs",
        (
            "            && (vert_off_signed > 0 || (self.profile.get().hwpx_container() && vert_off_signed == 0))\n"
        ),
        (
            f"            // {TAG} 음수 오프셋도 0 으로 보고 바깥 위 여백을 둔다(d310)\n"
            "            && (vert_off_signed > 0 || (self.profile.get().hwpx_container() && vert_off_signed <= 0))\n"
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
