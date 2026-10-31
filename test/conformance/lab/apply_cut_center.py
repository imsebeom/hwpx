"""끝만 잘린 칸은 세로 정렬을 유지한다(HWPX). 보이는 띠 안에서 놓인 줄로 가운데 정렬한다.

사본이 아니라 한/글 PDF 60칸 대조: 오프셋 = (한계 안쪽 - 놓인 내용) / 2 (d114, d115, d156, d042).
"""

from pathlib import Path

EDITOR = Path.home() / ".claude/skills/hwpx/editor"
p = EDITOR / ".build/rhwp/src/renderer/layout/table_partial.rs"
pid = EDITOR / "patches/rule-split-renderer-layout-table-partial.rs"
FIND = """            let effective_align = if (is_in_split_row || is_rowbreak_straddle)
                && (cell_was_split || cell_content_cut_by_slice)
            {
"""
REPL = """            // 앞 조각에서 이어지지 않고 끝만 잘린 칸은 보이는 띠 안에서 정렬을 유지한다
            let cell_starts_cut = probe_windowed
                || cut_units.is_some_and(|(start_unit, _)| start_unit > 0)
                || line_ranges.as_ref().is_some_and(|ranges| ranges.iter().any(|&(s, _)| s != 0));
            // 잘린 자리의 문단에 표가 있으면 그 표도 나뉘어 띠를 채우므로 위부터 흐른다
            let cell_has_object = !probe_windowed && line_ranges.as_ref().is_some_and(|ranges| {
                ranges.iter().enumerate().any(|(i, &(_, e))| {
                    let total = composed_store.eager_slice().get(i).map_or(0, |c| c.lines.len());
                    e < total && cell.paragraphs.get(i).is_some_and(|q| q.controls.iter().any(|k| matches!(k, Control::Table(_))))
                })
            });
            let end_only_cut = self.profile.get().hwpx_container() && end_row_height_override.is_some() && !cell_starts_cut && !cell_has_object;
            let effective_align = if (is_in_split_row || is_rowbreak_straddle)
                && (cell_was_split || cell_content_cut_by_slice)
                && !end_only_cut
            {
"""
raw = p.read_bytes().decode("utf-8")
crlf = "\r\n" in raw
s = raw.replace("\r\n", "\n")
if REPL not in s:
    assert s.count(FIND) == 1
    s = s.replace(FIND, REPL)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf-8"))
t = pid.read_bytes().decode("utf-8").replace("\r\n", "\n")
if "end_only_cut" not in t:
    t = (
        t.rstrip("\n")
        + "\n// ==== next ====\n"
        + FIND.removesuffix("\n")
        + "\n// ==== replace ====\n"
        + REPL.removesuffix("\n")
        + "\n"
    )
    pid.write_bytes(t.encode("utf-8"))
print("ok")
