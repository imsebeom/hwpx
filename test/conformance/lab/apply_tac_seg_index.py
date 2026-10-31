"""개발용: 한 문단의 글자처럼 취급 표 사이 간격을 표 순번에 맞는 저장 줄로 잰다(HWPX).

    python apply_tac_seg_index.py [--revert]

근거: d322 3쪽 문단 저장 줄 0(높이 22817), 23417(간격 600). 다른 컨트롤이 앞에 있으면 컨트롤 번호와 줄 번호가 어긋나 둘째 표가 5.6pt 올라왔다.
줄 수와 표 수가 같을 때만 표 순번을 쓴다.
"""

import sys
from pathlib import Path

SRC = Path.home() / ".claude" / "skills" / "hwpx" / "editor" / ".build" / "rhwp" / "src"
TAG = "[claude-hwpx tac-seg-index]"
EDITS = [
    (
        "renderer/layout.rs",
        (
            "                    .take(control_index + 1)\n"
            "                    .filter(|c| matches!(c, Control::Table(t) if t.common.treat_as_char))\n"
            "                    .count();\n"
            "                // TAC 표 사이에 non-TAC 표가 있는지 확인\n"
        ),
        (
            "                    .take(control_index + 1)\n"
            "                    .filter(|c| matches!(c, Control::Table(t) if t.common.treat_as_char))\n"
            "                    .count();\n"
            f"                // {TAG} 줄 수와 표 수가 같으면 줄은 표 순번으로 찾는다(d322)\n"
            "                let seg_idx = if self.profile.get().hwpx_container()\n"
            "                    && tac_count_total > 1\n"
            "                    && para.line_segs.len() == tac_count_total\n"
            "                    && tac_idx_current > 0\n"
            "                {\n"
            "                    tac_idx_current - 1\n"
            "                } else {\n"
            "                    seg_idx\n"
            "                };\n"
            "                // TAC 표 사이에 non-TAC 표가 있는지 확인\n"
        ),
    ),
    (
        "renderer/layout.rs",
        (
            "                        if self.profile.get().hwpx_container()\n"
            "                            && crate::renderer::para_has_no_stored_line_segs(para)\n"
            "                        {\n"
            "                            if let Some(Control::Table(cur)) = para.controls.get(control_index) {\n"
            "                                y_offset += hwpunit_to_px(cur.outer_margin_bottom as i32, self.dpi);\n"
        ),
        (
            "                        // [claude-hwpx tac-seg-index] 저장 줄이 표와 바깥 여백을 품으면 저장 줄 문서도 같다(d322 5.66pt)\n"
            "                        let claude_line_covers = matches!(para.controls.get(control_index), Some(Control::Table(cur))\n"
            "                            if (seg.line_height - (cur.common.height as i32 + cur.outer_margin_top as i32 + cur.outer_margin_bottom as i32)).abs() <= 75);\n"
            "                        if self.profile.get().hwpx_container()\n"
            "                            && (crate::renderer::para_has_no_stored_line_segs(para) || claude_line_covers)\n"
            "                        {\n"
            "                            if let Some(Control::Table(cur)) = para.controls.get(control_index) {\n"
            "                                y_offset += hwpunit_to_px(cur.outer_margin_bottom as i32, self.dpi);\n"
        ),
    ),
    (
        "renderer/layout/paragraph_layout.rs",
        (
            "        let Some(ls) = para.line_segs.first() else {\n"
            "            return false;\n"
            "        };\n"
            "        if ls.tag & crate::model::paragraph::LineSeg::TAG_IMPLEMENTATION_PROPERTY != 0 {\n"
            "            return false;\n"
            "        }\n"
            "        (i64::from(ls.line_height) - (om_top_hu + declared + om_bottom_hu)).abs() <= 8\n"
        ),
        (
            "        // [claude-hwpx tac-seg-index] 표마다 자기 줄이 있으니 어느 줄이든 맞으면 된다(d322, d058: 둘째 표 높이가 첫째와 다르다)\n"
            "        para.line_segs.iter().any(|ls| {\n"
            "            ls.tag & crate::model::paragraph::LineSeg::TAG_IMPLEMENTATION_PROPERTY == 0\n"
            "                && (i64::from(ls.line_height) - (om_top_hu + declared + om_bottom_hu)).abs() <= 8\n"
            "        })\n"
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
