"""문단 맨 앞 글자처럼 취급 개체와 뒤 글이 한 줄에 안 들면 개체만 한 줄로 둔다.

저장본 표본: d164 칸 문단(그림 폭 35437, 줄 [0, 8, 21]). .build 소스, 스킬 패치(rule-lead-*), setup.mjs 를 함께 고친다. 다시 돌려도 같다.
"""

from pathlib import Path

H = Path.home()
EDITOR = H / ".claude/skills/hwpx/editor"
SRC = EDITOR / ".build/rhwp/src"
PATCHES = EDITOR / "patches"
MARK = "// [claude-hwpx rule-lead] 맨 앞 개체 줄\n"
FIND = """    let preserved = reflow_line_segs_inner(para, paragraph_box, styles, dpi, preserve_prefix_for_edit, split_stale_cell_reflow);
    claude_set_line_head_flags(para, styles);
"""
REPL = """    let preserved = reflow_line_segs_inner(para, paragraph_box.clone(), styles, dpi, preserve_prefix_for_edit, split_stale_cell_reflow);
    if preserve_prefix_for_edit.is_none() {
        claude_split_leading_object_line(para, paragraph_box, styles, dpi);
    }
    claude_set_line_head_flags(para, styles);
"""
FN_FIND = "fn reflow_line_segs_inner(\n"
FN_REPL = """/// 맨 앞 글자처럼 취급 개체와 뒤 글의 첫 낱말이 한 줄에 안 들면 개체만 한 줄로 두고 글을 다시 나눈다
fn claude_split_leading_object_line(para: &mut Paragraph, paragraph_box: ParagraphBox, styles: &ResolvedStyleSet, dpi: f64) {
    const SLOT: u32 = 8;
    // 빈칸만 있으면 줄 끝에 매달리므로 나누지 않는다
    if para.text.trim().is_empty() || para.controls.len() != 1 || para.control_text_positions() != [0] {
        return;
    }
    let Some((width, height)) = inline_control_size_hwp(&para.controls[0]) else { return };
    let Some(limit) = para.line_segs.first().map(|s| s.segment_width) else { return };
    let mut rest = para.clone();
    rest.controls.clear();
    rest.line_segs.clear();
    for o in &mut rest.char_offsets {
        *o = o.saturating_sub(SLOT);
    }
    for c in &mut rest.char_shapes {
        c.start_pos = c.start_pos.saturating_sub(SLOT);
    }
    rest.char_count = rest.char_count.saturating_sub(SLOT);
    let _ = reflow_line_segs_inner(&mut rest, paragraph_box, styles, dpi, None, false);
    let Some(first) = rest.line_segs.first().cloned() else { return };
    let text_chars: Vec<char> = rest.text.chars().collect();
    let end = rest.line_segs.get(1).and_then(|n| rest.char_offsets.iter().position(|&o| o >= n.text_start)).unwrap_or(text_chars.len());
    let s: String = text_chars[..end].iter().collect();
    let first_word = s.split_whitespace().next().unwrap_or("");
    let word_w = (measure_token_width(first_word, 0, &rest.char_offsets, &rest.char_shapes, styles, 0, &[]) * 75.0) as i32;
    if width + word_w <= limit {
        return;
    }
    let mut object_line = first.clone();
    object_line.text_start = 0;
    apply_inline_control_line_height(&mut object_line, height);
    let mut segs = vec![object_line];
    let mut vpos = segs[0].vertical_pos + segs[0].line_height + segs[0].line_spacing;
    for s in &rest.line_segs {
        let mut n = s.clone();
        n.text_start += SLOT;
        n.vertical_pos = vpos;
        vpos += n.line_height + n.line_spacing;
        segs.push(n);
    }
    para.replace_line_segs(segs);
}

fn reflow_line_segs_inner(
"""
p = SRC / "renderer/composer/line_breaking.rs"
raw = p.read_bytes().decode("utf-8")
crlf = "\r\n" in raw
t = raw.replace("\r\n", "\n")
blocks = [(FIND, MARK + REPL), (FN_FIND, FN_REPL)]
for f, r in blocks:
    if r not in t:
        assert t.count(f) == 1, f[:60]
        t = t.replace(f, r)
p.write_bytes((t.replace("\n", "\r\n") if crlf else t).encode("utf-8"))
pid = "rule-lead-line-breaking"
text = "\n// ==== next ====\n".join(
    f"{f.removesuffix(chr(10))}\n// ==== replace ====\n{r.removesuffix(chr(10))}"
    for f, r in blocks
)
(PATCHES / f"{pid}.rs").write_text(
    "// ==== find ====\n" + text + "\n", encoding="utf-8", newline="\n"
)
s = EDITOR / "setup.mjs"
u = s.read_bytes().decode("utf-8")
nl = "\r\n" if "\r\n" in u else "\n"
if pid not in u:
    a = f"    ['rule-saved-parser-hwpx-section', 'src/parser/hwpx/section.rs'],{nl}"
    assert u.count(a) == 1
    u = u.replace(
        a, a + f"    ['{pid}', 'src/renderer/composer/line_breaking.rs'],{nl}"
    )
    s.write_bytes(u.encode("utf-8"))
print("ok")
