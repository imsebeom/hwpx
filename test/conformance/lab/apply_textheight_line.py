"""개발용: HWPX 줄 높이를 vertsize 가 아니라 textheight 로 읽는다.

    python apply_textheight_line.py [--revert]

근거(사본 실험 make_flow_probe, d006): 한/글은 모든 vertsize 를 +1000 해도 PDF 가 그대로이고, textheight 를 +500 하면 41줄이 움직이고 7쪽이 된다.
한/글 저장본 줄 114,832개 중 둘이 다른 줄은 12개라, 낡은 값을 가진 문서에서만 결과가 달라진다. vertsize 0(접힌 블록)은 건드리지 않는다.
"""

import sys
from pathlib import Path

SRC = Path.home() / ".claude" / "skills" / "hwpx" / "editor" / ".build" / "rhwp" / "src"
TAG = "[claude-hwpx textheight-line]"
EDITS = [
    (
        "parser/hwpx/section.rs",
        (
            '            b"flags" => seg.tag = parse_u32(&attr),\n'
            "            _ => {}\n"
            "        }\n"
            "    }\n"
            "    seg\n"
            "}\n"
        ),
        (
            '            b"flags" => seg.tag = parse_u32(&attr),\n'
            "            _ => {}\n"
            "        }\n"
            "    }\n"
            f"    // {TAG} 한/글은 vertsize 로 쌓지 않는다(사본 실험)\n"
            "    if seg.line_height > 0 && seg.text_height > 0 {\n"
            "        seg.line_height = seg.text_height;\n"
            "    }\n"
            "    seg\n"
            "}\n"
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
