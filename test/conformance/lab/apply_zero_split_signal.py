"""개발용: 칸 문단 첫 두 줄 저장 위치가 0, 0 인 것도 쪽 경계 나눔 흔적으로 본다.

    python apply_zero_split_signal.py [--revert]

근거: d072 19행 칸 줄 위치 0, 0, 1600 ... 한/글 PDF 는 첫 줄을 앞쪽에 둔다. 위치 > 0 만 보던 조건이라 21.3px 첫 조각을 거절해 뒤 쪽이 16pt 밀렸다.
"""

import sys
from pathlib import Path

SRC = Path.home() / ".claude" / "skills" / "hwpx" / "editor" / ".build" / "rhwp" / "src"
TAG = "[claude-hwpx zero-split-signal]"
EDITS = [
    (
        "renderer/typeset.rs",
        "                    }) && pair[0].vertical_pos > 0\n"
        "                        && pair[1].vertical_pos == pair[0].vertical_pos\n",
        f"                    // {TAG} 첫 줄 위치가 0 이어도 같다(d072)\n"
        "                    }) && pair[1].vertical_pos == pair[0].vertical_pos\n",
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
