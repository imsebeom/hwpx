"""개발용: 같은 문단 안 저장 되감김은 흡수하지 않는다(HWPX). 문단 경계 되감김은 그대로.

    python apply_absorb_page_half.py [--revert]

근거: d189 1쪽 표 1행은 쪽 끝 남은 67.8px 에서 첫 줄 21px 를 담았다. 남은 예산의 절반이 안 찼다고 되감김을 흡수해
한/글이 다음 쪽에 둔 줄을 앞쪽 몫으로 세었다. 흡수 규칙의 원래 뜻은 쪽 가운데 재시작이다.
"""

import sys
from pathlib import Path

SRC = Path.home() / ".claude" / "skills" / "hwpx" / "editor" / ".build" / "rhwp" / "src"
TAG = "[claude-hwpx absorb-page-half]"
EDITS = [
    (
        "renderer/layout/table_layout.rs",
        (
            "            && avail_height > 0.0\n"
            "            && (avail_height - consumed_height) > avail_height * 0.5\n"
        ),
        (
            "            && avail_height > 0.0\n"
            f"            // {TAG} 쪽 끝 작은 예산의 같은 문단 안 되감김은 흡수하지 않는다(d189, 쪽 가운데는 흡수해야 115쪽 표본이 맞다)\n"
            "            && (!self.profile.get().hwpx_container() || unit.vis_start == 0 || avail_height >= 300.0)\n"
            "            && (avail_height - consumed_height) > avail_height * 0.5\n"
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
